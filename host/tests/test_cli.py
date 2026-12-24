"""CLI behaviour with a fake audio layer: exit codes, warnings, and what gets played.

Exit codes: 0 = played cleanly or dry run, 1 = played but faulty, 2 = could not run.
"""

import pytest

from orbitide import audio_io
from orbitide.audio_io import DeviceError, OutputDevice
from orbitide.cli import main

BASE = ["routing-test", "--device", "Orbitide Pair"]
PAIR = [*BASE, "--speaker", "A=1,2", "--speaker", "B=3,4"]


class FakeAudio:
    def __init__(self):
        self.device = OutputDevice(2, "Orbitide Pair", "Core Audio", 4, 48_000.0)
        self.checked = []
        self.played = []
        self.status = None
        self.resolve_error = self.check_error = self.play_error = None

    def resolve_output_device(self, selector):
        if self.resolve_error:
            raise self.resolve_error
        return self.device

    def check_output(self, device, channels, samplerate):
        self.checked.append((device, channels, samplerate))
        if self.check_error:
            raise self.check_error

    def play_blocking(self, device, buffer, samplerate):
        if self.play_error:
            raise self.play_error
        self.played.append((device, buffer, samplerate))
        return self.status

    def list_devices(self):
        def row(index, name, outs, ins):
            return {
                "index": index, "name": name, "hostapi_name": "Core Audio",
                "max_output_channels": outs, "max_input_channels": ins,
                "default_samplerate": 48_000.0,
            }
        return [row(0, "Some Mic", 0, 1), row(1, "Some Speaker", 2, 0)]


@pytest.fixture
def audio(monkeypatch):
    fake = FakeAudio()
    for name in ("resolve_output_device", "check_output", "play_blocking", "list_devices"):
        monkeypatch.setattr(audio_io, name, getattr(fake, name))
    return fake


# ---------- normal runs ----------

def test_clean_run_plays_once_and_succeeds(audio, capsys):
    assert main(PAIR) == 0
    (device, buffer, samplerate), = audio.played
    assert device is audio.device
    assert buffer.shape[1] == 4
    assert samplerate == 48_000
    assert audio.checked == [(audio.device, 4, 48_000)]
    assert "warning" not in capsys.readouterr().err


def test_dry_run_validates_but_never_plays(audio, capsys):
    assert main([*PAIR, "--dry-run"]) == 0
    assert audio.checked and not audio.played
    assert "not playing" in capsys.readouterr().out


# ---------- impossible input: stop, exit 2, no sound ----------

@pytest.mark.parametrize(
    "argv, message",
    [
        ([*PAIR, "--beeps", "0"], "beeps"),
        ([*PAIR, "--beeps", "-1"], "beeps"),
        ([*PAIR, "--samplerate", "0"], "sample rate"),
        ([*PAIR, "--samplerate", "-48000"], "sample rate"),
        ([*PAIR, "--amplitude", "0.9"], "amplitude"),
        ([*PAIR, "--amplitude", "nan"], "amplitude"),
        ([*BASE, "--speaker", "A=1,2", "--speaker", "B=4,5"], "only has 4 output"),
        ([*BASE, "--speaker", "A=1,2", "--speaker", "B=2,3"], "mapped to both"),
        ([*BASE, "--speaker", "A=1,2"], "at least 2"),
    ],
)
@pytest.mark.parametrize("extra", [[], ["--dry-run"]])
def test_impossible_input_stops_before_the_device_is_opened(audio, capsys, argv, message, extra):
    assert main([*argv, *extra]) == 2
    assert message in capsys.readouterr().err
    assert not audio.checked and not audio.played


def test_unknown_device_stops(audio, capsys):
    audio.resolve_error = DeviceError("device 'x': not found")
    assert main(PAIR) == 2
    assert "not found" in capsys.readouterr().err
    assert not audio.played


def test_rejected_configuration_stops(audio, capsys):
    audio.check_error = DeviceError("rejected 4 ch")
    assert main(PAIR) == 2
    assert "rejected 4 ch" in capsys.readouterr().err
    assert not audio.played


# ---------- odd input: warn and continue ----------

def test_non_default_samplerate_warns_and_is_used(audio, capsys):
    assert main([*PAIR, "--samplerate", "44100"]) == 0
    err = capsys.readouterr().err
    assert "warning" in err and "44100" in err and "48000" in err
    assert audio.played[0][2] == 44_100


def test_explicit_default_samplerate_does_not_warn(audio, capsys):
    assert main([*PAIR, "--samplerate", "48000"]) == 0
    assert "warning" not in capsys.readouterr().err


def test_one_channel_speaker_warns_by_name_and_plays(audio, capsys):
    assert main([*BASE, "--speaker", "A=1,2", "--speaker", "B=3"]) == 0
    warnings = [ln for ln in capsys.readouterr().err.splitlines() if "warning" in ln]
    assert len(warnings) == 1 and "'B'" in warnings[0]
    assert len(audio.played) == 1


# ---------- faulty playback must never look like a pass ----------

def test_buffer_problem_fails_the_run(audio, capsys):
    audio.status = "output underflow"
    assert main(PAIR) == 1
    captured = capsys.readouterr()
    assert "output underflow" in captured.err
    assert "done" not in captured.out


def test_device_failure_during_playback_is_an_error(audio, capsys):
    audio.play_error = DeviceError("speaker disconnected")
    assert main(PAIR) == 2
    captured = capsys.readouterr()
    assert "speaker disconnected" in captured.err
    assert "done" not in captured.out


# ---------- devices ----------

def test_devices_lists_everything_by_default(audio, capsys):
    assert main(["devices"]) == 0
    out = capsys.readouterr().out
    assert "Some Mic" in out and "Some Speaker" in out


def test_devices_can_hide_inputs(audio, capsys):
    assert main(["devices", "--outputs-only"]) == 0
    out = capsys.readouterr().out
    assert "Some Mic" not in out and "Some Speaker" in out
