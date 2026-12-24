"""audio_io against a fake sounddevice: no PortAudio, no sound.

The fake copies behaviour seen in the real library (0.5.6): a name search covers
inputs AND outputs unless kind="output" is given, and `wait` returns None when clean.
"""

import numpy as np
import pytest

from orbitide import audio_io
from orbitide.audio_io import DeviceError, OutputDevice


class FakePortAudioError(Exception):
    pass


class FakeSoundDevice:
    PortAudioError = FakePortAudioError

    def __init__(self):
        # A Bluetooth device with a mic is listed twice under one name.
        self.devices = [
            self._device(0, "BT Speaker", outs=0, ins=1, rate=16_000.0),
            self._device(1, "BT Speaker", outs=2, ins=0, rate=44_100.0),
            self._device(2, "Orbitide Pair", outs=4, ins=0, rate=48_000.0),
            self._device(3, "Built-in Mic", outs=0, ins=1, rate=48_000.0),
        ]
        self.played = []
        self.checked = []
        self.status = None
        self.check_error = self.play_error = self.wait_error = None

    @staticmethod
    def _device(index, name, outs, ins, rate):
        return {
            "index": index, "name": name, "hostapi": 0,
            "max_output_channels": outs, "max_input_channels": ins,
            "default_samplerate": rate,
        }

    def query_hostapis(self, index=None):
        apis = [{"name": "Core Audio"}]
        return apis if index is None else apis[index]

    def query_devices(self, device=None, kind=None):
        if device is None:
            return self.devices
        if isinstance(device, int):
            if device >= len(self.devices):
                raise FakePortAudioError(f"Error querying device {device}")
            found = self.devices[device]
            if kind == "output" and found["max_output_channels"] < 1:
                raise ValueError(f"Not an output device: {found['name']!r}")
            return found
        matches = [
            d for d in self.devices
            if device.lower() in d["name"].lower()
            and (kind != "output" or d["max_output_channels"] > 0)
        ]
        if not matches:
            raise ValueError(f"No device matching {device!r}")
        if len(matches) > 1:
            raise ValueError(f"Multiple devices found for {device!r}")
        return matches[0]

    def check_output_settings(self, **kwargs):
        self.checked.append(kwargs)
        if self.check_error:
            raise self.check_error

    def play(self, buffer, **kwargs):
        if self.play_error:
            raise self.play_error
        self.played.append((buffer, kwargs))

    def wait(self):
        if self.wait_error:
            raise self.wait_error
        return self.status


@pytest.fixture
def sd(monkeypatch):
    fake = FakeSoundDevice()
    monkeypatch.setattr(audio_io, "_sd", lambda: fake)
    return fake


PAIR = OutputDevice(2, "Orbitide Pair", "Core Audio", 4, 48_000.0)


def test_list_devices_adds_index_and_host_api_name(sd):
    listed = audio_io.list_devices()
    assert [d["index"] for d in listed] == [0, 1, 2, 3]
    assert {d["hostapi_name"] for d in listed} == {"Core Audio"}


@pytest.mark.parametrize("selector", ["2", " 2 ", "Orbitide Pair", "orbitide"])
def test_resolves_by_index_or_part_of_name(sd, selector):
    assert audio_io.resolve_output_device(selector) == PAIR


def test_name_shared_with_a_microphone_resolves_to_the_output(sd):
    dev = audio_io.resolve_output_device("BT Speaker")
    assert (dev.index, dev.max_output_channels) == (1, 2)


def test_name_shared_by_two_outputs_is_refused(sd):
    sd.devices.append(sd._device(4, "BT Speaker", outs=2, ins=0, rate=44_100.0))
    with pytest.raises(DeviceError, match="Multiple"):
        audio_io.resolve_output_device("BT Speaker")


@pytest.mark.parametrize("selector", ["99", "no such speaker"])
def test_unknown_device_points_to_the_devices_command(sd, selector):
    with pytest.raises(DeviceError, match="orbitide devices"):
        audio_io.resolve_output_device(selector)


@pytest.mark.parametrize("selector", ["3", "Built-in Mic"])
def test_input_only_device_is_refused(sd, selector):
    with pytest.raises(DeviceError):
        audio_io.resolve_output_device(selector)


def test_check_output_asks_about_the_exact_configuration(sd):
    audio_io.check_output(PAIR, 4, 48_000)
    assert sd.checked == [{"device": 2, "channels": 4, "samplerate": 48_000}]


def test_check_output_reports_a_rejected_configuration(sd):
    sd.check_error = FakePortAudioError("Invalid sample rate")
    with pytest.raises(DeviceError, match="rejected 4 ch @ 12345 Hz.*Invalid sample rate"):
        audio_io.check_output(PAIR, 4, 12_345)


def test_play_sends_the_buffer_unchanged_to_the_chosen_device(sd):
    buf = np.ones((10, 4), dtype=np.float32)
    assert audio_io.play_blocking(PAIR, buf, 48_000) is None
    (sent, kwargs), = sd.played
    assert sent is buf
    assert (kwargs["device"], kwargs["samplerate"]) == (2, 48_000)


def test_play_returns_the_buffer_problem_text(sd):
    sd.status = "output underflow"
    assert audio_io.play_blocking(PAIR, np.zeros((1, 4)), 48_000) == "output underflow"


@pytest.mark.parametrize("where", ["play_error", "wait_error"])
def test_device_failure_during_playback_becomes_a_device_error(sd, where):
    # For example, a speaker disconnects after the configuration check.
    setattr(sd, where, FakePortAudioError("Device unavailable"))
    with pytest.raises(DeviceError, match="Orbitide Pair.*Device unavailable"):
        audio_io.play_blocking(PAIR, np.zeros((1, 4)), 48_000)
