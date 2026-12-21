"""Thin wrapper over python-sounddevice (PortAudio -> Core Audio on macOS).

This is the ONLY module that imports sounddevice, so analysis/pattern code and
tests stay hardware-free. sounddevice is imported lazily so `--help` and the
test suite work even where PortAudio is missing.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


class DeviceError(RuntimeError):
    pass


def _sd():
    try:
        import sounddevice as sd
    except OSError as e:  # PortAudio library not found
        raise DeviceError(f"could not load PortAudio via sounddevice: {e}") from e
    return sd


@dataclass(frozen=True)
class OutputDevice:
    index: int
    name: str
    hostapi: str
    max_output_channels: int
    default_samplerate: float


def list_devices() -> list[dict]:
    sd = _sd()
    hostapis = sd.query_hostapis()
    out = []
    for i, d in enumerate(sd.query_devices()):
        out.append({**d, "index": i, "hostapi_name": hostapis[d["hostapi"]]["name"]})
    return out


def resolve_output_device(selector: str) -> OutputDevice:
    """Resolve an index ('3') or unique name substring ('Orbitide Pair') to an output device."""
    sd = _sd()
    key: int | str = int(selector) if selector.strip().isdigit() else selector
    try:
        info = sd.query_devices(key)
    except (ValueError, sd.PortAudioError) as e:
        raise DeviceError(f"device {selector!r}: {e}. Run `orbitide devices` to see choices.") from e
    if info["max_output_channels"] < 1:
        raise DeviceError(f"device {selector!r} ({info['name']}) has no output channels")
    return OutputDevice(
        index=info["index"],
        name=info["name"],
        hostapi=sd.query_hostapis(info["hostapi"])["name"],
        max_output_channels=info["max_output_channels"],
        default_samplerate=info["default_samplerate"],
    )


def check_output(device: OutputDevice, channels: int, samplerate: int) -> None:
    """Ask PortAudio/Core Audio whether this exact configuration can be opened."""
    sd = _sd()
    try:
        sd.check_output_settings(device=device.index, channels=channels, samplerate=samplerate)
    except Exception as e:  # PortAudioError or ValueError, message is what matters
        raise DeviceError(
            f"device {device.name!r} rejected {channels} ch @ {samplerate} Hz: {e}"
        ) from e


def play_blocking(device: OutputDevice, buffer: np.ndarray, samplerate: int) -> str | None:
    """Play a (frames, channels) buffer through one output stream; return any xrun status."""
    sd = _sd()
    sd.play(buffer, samplerate=samplerate, device=device.index, blocking=False)
    status = sd.wait()
    return str(status) if status else None
