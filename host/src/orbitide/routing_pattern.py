"""Build the routing-test buffer: each speaker alone, then all together.

Pure NumPy, no audio hardware. The CLI plays the returned buffer; tests inspect it.

Pattern for speakers A, B (default):

    [A beeps]  gap  [B beeps]  gap  [A+B beeps together]

Each speaker gets its own pitch (A low, B higher, ...), so by ear you can tell
not only *which box* is sounding but also whether the right *signal* reached it.
Unmapped device channels stay exactly zero for the whole buffer.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .channel_map import ChannelMap

# Musical-ish, clearly distinct pitches: A3, E4, A4, C#5 ... (one per speaker label order)
DEFAULT_PITCHES_HZ = (220.0, 330.0, 440.0, 554.37, 659.25, 880.0, 1108.73, 1318.51)

MAX_AMPLITUDE = 0.5  # hard cap (~ -6 dBFS) so a typo can't blast a speaker


@dataclass(frozen=True)
class Segment:
    name: str  # e.g. "A only", "all"
    active: tuple[str, ...]  # speaker labels sounding in this segment
    start: int  # first frame (inclusive)
    stop: int  # last frame (exclusive)


@dataclass(frozen=True)
class RoutingPattern:
    buffer: np.ndarray  # shape (frames, device_channels), float32
    samplerate: int
    segments: list[Segment]
    pitches_hz: dict[str, float]


def _beep(n: int, freq: float, samplerate: int, amplitude: float, fade: int) -> np.ndarray:
    t = np.arange(n) / samplerate
    tone = amplitude * np.sin(2 * np.pi * freq * t)
    # Raised-cosine fades avoid the clicks you'd hear from an abrupt start/stop.
    fade = min(fade, n // 2)
    if fade > 0:
        ramp = 0.5 * (1 - np.cos(np.linspace(0, np.pi, fade)))
        tone[:fade] *= ramp
        tone[-fade:] *= ramp[::-1]
    return tone


def validate_settings(cmap: ChannelMap, samplerate: int, amplitude: float, beeps: int) -> None:
    """Refuse settings that would make the test meaningless or unsafe."""
    if not 0 < amplitude <= MAX_AMPLITUDE:
        raise ValueError(f"amplitude must be in (0, {MAX_AMPLITUDE}], got {amplitude}")
    if beeps < 1:
        raise ValueError(f"beeps must be at least 1, got {beeps}")
    if len(cmap.labels) > len(DEFAULT_PITCHES_HZ):
        raise ValueError(f"at most {len(DEFAULT_PITCHES_HZ)} speakers supported")
    # A tone needs more than two samples per cycle (the Nyquist limit). With fewer,
    # it plays as a different, lower pitch, so the ear test would mislead.
    highest = max(DEFAULT_PITCHES_HZ[: len(cmap.labels)])
    if samplerate <= 2 * highest:
        raise ValueError(
            f"sample rate must be above {2 * highest:.0f} Hz to play these tones, got {samplerate}"
        )


def build_routing_pattern(
    cmap: ChannelMap,
    device_channels: int,
    samplerate: int,
    amplitude: float = 0.1,  # -20 dBFS: modest default level
    beeps: int = 3,
    beep_s: float = 0.25,
    beep_gap_s: float = 0.15,
    segment_gap_s: float = 1.0,
) -> RoutingPattern:
    """Return the full multichannel buffer plus segment timing metadata."""
    validate_settings(cmap, samplerate, amplitude, beeps)
    cmap.validate_against(device_channels)

    pitches = {label: DEFAULT_PITCHES_HZ[i] for i, label in enumerate(cmap.labels)}
    plan: list[tuple[str, tuple[str, ...]]] = [(f"{lb} only", (lb,)) for lb in cmap.labels]
    plan.append(("all", tuple(cmap.labels)))

    beep_n = round(beep_s * samplerate)
    beep_gap_n = round(beep_gap_s * samplerate)
    seg_gap_n = round(segment_gap_s * samplerate)
    seg_n = beeps * beep_n + (beeps - 1) * beep_gap_n
    fade = round(0.005 * samplerate)

    total = seg_gap_n + len(plan) * (seg_n + seg_gap_n)  # lead-in silence, then segments
    buf = np.zeros((total, device_channels), dtype=np.float32)

    segments: list[Segment] = []
    pos = seg_gap_n
    for name, active in plan:
        for label in active:
            beep = _beep(beep_n, pitches[label], samplerate, amplitude, fade)
            for k in range(beeps):
                s = pos + k * (beep_n + beep_gap_n)
                for col in cmap.columns_for(label):
                    buf[s : s + beep_n, col] = beep
        segments.append(Segment(name, active, pos, pos + seg_n))
        pos += seg_n + seg_gap_n

    return RoutingPattern(buf, samplerate, segments, pitches)
