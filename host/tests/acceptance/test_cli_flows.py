"""The `orbitide` command from its arguments down to the audio library.

Only the sounddevice library is fake, so cli.py and audio_io.py run together for real.
"""

import numpy as np
import pytest

from orbitide import audio_io
from orbitide.cli import main


class FakeSoundDevice:
    """The parts of sounddevice the host uses, recording audio instead of playing it.

    Anything else, such as opening a stream directly, raises AttributeError.
    """

    class PortAudioError(Exception):
        pass

    def __init__(self):
        self.devices = [
            self._device(0, "Built-in Mic", outs=0, ins=1),
            self._device(1, "Built-in Speakers", outs=2, ins=0),
            self._device(2, "Orbitide Pair", outs=6, ins=0),
        ]
        self.supported_rates = {44_100, 48_000}
        self.played = []
        self.status = self.play_error = self.wait_error = None

    @staticmethod
    def _device(index, name, outs, ins):
        return {
            "index": index, "name": name, "hostapi": 0, "default_samplerate": 48_000.0,
            "max_output_channels": outs, "max_input_channels": ins,
        }

    def query_hostapis(self, index=None):
        apis = ({"name": "Core Audio"},)
        return apis if index is None else apis[index]

    def query_devices(self, device=None, kind=None):
        if device is None and kind is None:
            return self.devices
        assert kind == "output", "a speaker lookup must ask for outputs only"
        for d in self.devices:
            if d["max_output_channels"] and (d["index"] == device or str(device) in d["name"]):
                return d
        raise ValueError(f"No output device matching {device!r}")

    def check_output_settings(self, *, device, channels, samplerate):
        if channels > self.devices[device]["max_output_channels"]:
            raise self.PortAudioError("Invalid number of channels")
        if samplerate not in self.supported_rates:
            raise self.PortAudioError("Invalid sample rate")

    def play(self, data, samplerate=None, *, device=None, blocking=False):
        if self.play_error:
            raise self.play_error
        self.played.append({"data": np.array(data), "samplerate": samplerate, "device": device})

    def wait(self):
        if self.wait_error:
            raise self.wait_error
        return self.status


@pytest.fixture
def sd(monkeypatch):
    fake = FakeSoundDevice()
    monkeypatch.setattr(audio_io, "_sd", lambda: fake)
    return fake


@pytest.fixture
def run(sd, capsys):
    """Run a command and return (exit code, stdout, stderr), as a shell would see them."""

    def _run(*argv):
        try:
            code = main(list(argv))
        except SystemExit as e:  # argparse exits by itself on malformed arguments
            code = e.code
        return (code, *capsys.readouterr())

    return _run


def beeps_heard(played):
    """The channels (from 1) sounding in each beep, in time order.

    Splits the audio into 50 ms windows; one or more silent windows end a beep.
    """
    window = played["samplerate"] // 20
    data = played["data"]
    beeps, previous = [], set()
    for start in range(0, len(data), window):
        loud = np.abs(data[start : start + window]).max(axis=0) > 0
        sounding = {int(column) + 1 for column in np.flatnonzero(loud)}
        if sounding and sounding != previous:
            beeps.append(sounding)
        previous = sounding
    return beeps


# Channels 3 and 4 of the six-channel device belong to no speaker.
PAIR = ["routing-test", "--device", "Orbitide Pair", "--speaker", "A=1,2", "--speaker", "B=5,6"]
A, B = {1, 2}, {5, 6}


# ---------- devices ----------

@pytest.mark.parametrize(
    "flags, expected",
    [
        ([], {"Built-in Mic": ["0", "0", "1"],
              "Built-in Speakers": ["1", "2", "0"],
              "Orbitide Pair": ["2", "6", "0"]}),
        (["--outputs-only"], {"Built-in Speakers": ["1", "2", "0"],
                              "Orbitide Pair": ["2", "6", "0"]}),
    ],
)
def test_devices_shows_index_and_channel_counts(sd, run, flags, expected):
    code, out, _ = run("devices", *flags)
    names = [d["name"] for d in sd.devices]
    rows = {n: line.split()[:3] for line in out.splitlines() for n in names if line.endswith(n)}
    assert (code, rows) == (0, expected)


# ---------- routing-test: normal runs ----------

def test_dry_run_prints_the_plan_and_plays_nothing(sd, run):
    code, out, err = run(*PAIR, "--dry-run")
    assert (code, err, sd.played) == (0, "", [])
    assert "Orbitide Pair" in out and "A -> ch 1,2" in out and "B -> ch 5,6" in out
    assert out.index("A only") < out.index("B only") < out.index("A, B")
    assert "not playing" in out


@pytest.mark.parametrize("selector", ["Orbitide Pair", "2"])
def test_each_speaker_plays_alone_then_all_together(sd, run, selector):
    code, out, err = run(*PAIR, "--device", selector, "--beeps", "2")
    assert (code, err) == (0, "")
    assert "done" in out
    (played,) = sd.played
    assert (played["device"], played["samplerate"]) == (2, 48_000)
    assert played["data"].shape[1] == 6
    assert beeps_heard(played) == [A, A, B, B, A | B, A | B]
    # The default level is deliberately quiet, so a first run cannot blast a speaker.
    assert np.abs(played["data"]).max() == pytest.approx(0.1, rel=0.01)


# ---------- routing-test: impossible input ----------

@pytest.mark.parametrize("extra", [[], ["--dry-run"]], ids=["play", "dry-run"])
@pytest.mark.parametrize(
    "change, message",
    [
        pytest.param(["--beeps", "0"], "beeps", id="zero-beeps"),
        pytest.param(["--amplitude", "0.9"], "amplitude", id="too-loud"),
        pytest.param(["--speaker", "C=2,3"], "channel 2", id="shared-channel"),
        pytest.param(["--speaker", "C=7"], "only has 6", id="channel-not-on-device"),
        pytest.param(["--speaker", "C="], "no channels", id="no-channels-given"),
        pytest.param(["--device", "No Such Speaker"], "No Such Speaker", id="unknown-device"),
        pytest.param(["--device", "Built-in Mic"], "Built-in Mic", id="not-a-speaker"),
        pytest.param(["--samplerate", "96000"], "96000", id="rate-the-device-rejects"),
    ],
)
def test_impossible_input_is_an_error_and_plays_nothing(sd, run, change, message, extra):
    code, out, err = run(*PAIR, *change, *extra)
    assert (code, sd.played) == (2, [])
    assert "error" in err and message in err
    assert "done" not in out


# ---------- routing-test: odd but workable input ----------

def test_unusual_sample_rate_warns_and_plays_at_that_rate(sd, run):
    code, _, err = run(*PAIR, "--samplerate", "44100", "--beeps", "1")
    assert code == 0
    assert "warning" in err and "44100" in err
    (played,) = sd.played
    assert played["samplerate"] == 44_100
    assert beeps_heard(played) == [A, B, A | B]


def test_one_channel_speaker_warns_and_plays_on_that_channel_only(sd, run):
    code, _, err = run(
        "routing-test", "--device", "Orbitide Pair", "--beeps", "1",
        "--speaker", "Left=1,2", "--speaker", "Right=4",
    )
    assert code == 0
    assert "warning" in err and "Right" in err and "Left" not in err
    (played,) = sd.played
    assert beeps_heard(played) == [{1, 2}, {4}, {1, 2, 4}]


# ---------- routing-test: faulty playback never looks like success ----------

def test_buffer_problem_exits_1(sd, run):
    sd.status = "output underflow"
    code, out, err = run(*PAIR)
    assert code == 1
    assert "output underflow" in err
    assert "done" not in out


@pytest.mark.parametrize("moment", ["play_error", "wait_error"])
def test_device_failure_during_playback_exits_2(sd, run, moment):
    setattr(sd, moment, sd.PortAudioError("Device unavailable"))
    code, out, err = run(*PAIR)
    assert code == 2
    assert "Device unavailable" in err
    assert "done" not in out
