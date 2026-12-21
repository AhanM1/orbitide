"""Logical speaker -> physical output channel mapping.

Channel numbering convention (used everywhere in the CLI and in saved JSON):

    Channels are numbered FROM 1, exactly as Audio MIDI Setup shows them
    ("Configure Speakers..." on an Aggregate Device lists 1, 2, 3, 4 ...).

Internally, NumPy buffer columns are 0-based, so channel N lives in column N-1.
That conversion happens in exactly one place: `ChannelMap.columns_for`.

A Bluetooth speaker usually exposes two channels (its own L and R). Mapping a
speaker to "1,2" sends the same mono signal to both, so the whole speaker plays.
"""

from __future__ import annotations

from dataclasses import dataclass


class ChannelMapError(ValueError):
    """Raised for malformed, out-of-range, or overlapping channel mappings."""


@dataclass(frozen=True)
class ChannelMap:
    """Ordered mapping of speaker label -> tuple of 1-based device channels."""

    speakers: dict[str, tuple[int, ...]]

    @property
    def labels(self) -> list[str]:
        return list(self.speakers)

    def columns_for(self, label: str) -> list[int]:
        """0-based buffer columns for a speaker (the only 1->0 conversion)."""
        return [ch - 1 for ch in self.speakers[label]]

    def validate_against(self, device_channels: int) -> None:
        """Check every mapped channel exists on a device with this many outputs."""
        for label, chans in self.speakers.items():
            bad = [c for c in chans if c > device_channels]
            if bad:
                raise ChannelMapError(
                    f"speaker {label!r} uses channel(s) {bad}, but the device only has "
                    f"{device_channels} output channel(s) (valid: 1..{device_channels}). "
                    "Channels are numbered from 1, as in Audio MIDI Setup."
                )

    def describe(self) -> str:
        return ", ".join(
            f"{label} -> ch {','.join(map(str, chans))}" for label, chans in self.speakers.items()
        )


def parse_speaker_spec(spec: str) -> tuple[str, tuple[int, ...]]:
    """Parse one `LABEL=CH[,CH...]` spec, e.g. 'A=1,2'."""
    if "=" not in spec:
        raise ChannelMapError(f"bad speaker spec {spec!r}: expected LABEL=CH[,CH...], e.g. A=1,2")
    label, _, chan_text = spec.partition("=")
    label = label.strip()
    if not label:
        raise ChannelMapError(f"bad speaker spec {spec!r}: empty label")
    if not chan_text.strip():
        raise ChannelMapError(f"bad speaker spec {spec!r}: no channels given")
    chans: list[int] = []
    for part in chan_text.split(","):
        part = part.strip()
        try:
            ch = int(part)
        except ValueError:
            raise ChannelMapError(f"speaker {label!r}: {part!r} is not an integer channel") from None
        if ch < 1:
            raise ChannelMapError(
                f"speaker {label!r}: channel {ch} is invalid; channels are numbered from 1 "
                "(as in Audio MIDI Setup), not 0"
            )
        if ch in chans:
            raise ChannelMapError(f"speaker {label!r}: channel {ch} listed twice")
        chans.append(ch)
    return label, tuple(chans)


def build_channel_map(specs: list[str], min_speakers: int = 2) -> ChannelMap:
    """Parse and cross-validate all specs: unique labels, no shared channels."""
    speakers: dict[str, tuple[int, ...]] = {}
    owner: dict[int, str] = {}
    for spec in specs:
        label, chans = parse_speaker_spec(spec)
        if label in speakers:
            raise ChannelMapError(f"speaker label {label!r} given more than once")
        for ch in chans:
            if ch in owner:
                raise ChannelMapError(
                    f"channel {ch} is mapped to both {owner[ch]!r} and {label!r}; "
                    "each channel may belong to only one speaker"
                )
            owner[ch] = label
        speakers[label] = chans
    if len(speakers) < min_speakers:
        raise ChannelMapError(
            f"need at least {min_speakers} speakers for a routing test, got {len(speakers)}"
        )
    return ChannelMap(speakers)
