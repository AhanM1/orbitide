"""Hardware-free tests: channel-map validation and the routing-test buffer."""

import numpy as np
import pytest

from orbitide.channel_map import ChannelMapError, build_channel_map
from orbitide.routing_pattern import build_routing_pattern

SR = 48_000


# ---------- channel map ----------

def test_parses_two_stereo_speakers():
    cmap = build_channel_map(["A=1,2", "B=3,4"])
    assert cmap.speakers == {"A": (1, 2), "B": (3, 4)}
    assert cmap.columns_for("B") == [2, 3]  # 1-based channels -> 0-based columns


@pytest.mark.parametrize(
    "specs, msg",
    [
        (["A=1,2", "B=2,3"], "mapped to both"),        # overlap across speakers
        (["A=1,1", "B=3"], "listed twice"),             # duplicate within a speaker
        (["A=0", "B=1"], "numbered from 1"),            # zero-based mistake
        (["A=1", "A=2"], "more than once"),             # duplicate label
        (["A=1"], "at least 2"),                        # too few speakers
        (["A:1", "B=2"], "LABEL=CH"),                   # bad syntax
        (["A=x", "B=2"], "not an integer"),
        (["A=", "B=2"], "no channels"),
    ],
)
def test_rejects_invalid_maps(specs, msg):
    with pytest.raises(ChannelMapError, match=msg):
        build_channel_map(specs)


def test_rejects_channel_beyond_device():
    cmap = build_channel_map(["A=1,2", "B=3,4"])
    with pytest.raises(ChannelMapError, match="only has 2 output"):
        cmap.validate_against(2)


# ---------- routing buffer ----------

def _active_columns(block: np.ndarray) -> set[int]:
    return {c for c in range(block.shape[1]) if np.any(block[:, c] != 0)}


@pytest.mark.parametrize(
    "specs, device_channels",
    [
        (["A=1,2", "B=3,4"], 4),   # two BT speakers in a 4-ch aggregate
        (["A=1", "B=4"], 6),       # one channel each, unused channels in between
        (["L=1,2", "R=3,4", "SL=5,6", "SR=7,8"], 8),  # Stage 5 shape
    ],
)
def test_segments_activate_only_intended_channels(specs, device_channels):
    cmap = build_channel_map(specs)
    pat = build_routing_pattern(cmap, device_channels, SR)
    buf = pat.buffer

    assert buf.shape[1] == device_channels
    assert buf.dtype == np.float32
    # One solo segment per speaker, in label order, then "all".
    assert [s.active for s in pat.segments] == [(lb,) for lb in cmap.labels] + [tuple(cmap.labels)]

    for seg in pat.segments:
        expected = {col for lb in seg.active for col in cmap.columns_for(lb)}
        assert _active_columns(buf[seg.start : seg.stop]) == expected, seg.name

    # Outside segments everything is exactly silent.
    mask = np.ones(len(buf), dtype=bool)
    for seg in pat.segments:
        mask[seg.start : seg.stop] = False
    assert not np.any(buf[mask])

    # Mapped-but-unused and unmapped channels never sound.
    mapped = {c for lb in cmap.labels for c in cmap.columns_for(lb)}
    for c in set(range(device_channels)) - mapped:
        assert not np.any(buf[:, c])


def test_both_channels_of_one_speaker_carry_same_signal():
    cmap = build_channel_map(["A=1,2", "B=3,4"])
    buf = build_routing_pattern(cmap, 4, SR).buffer
    np.testing.assert_array_equal(buf[:, 0], buf[:, 1])
    np.testing.assert_array_equal(buf[:, 2], buf[:, 3])


def test_speakers_have_distinct_pitches_and_safe_level():
    cmap = build_channel_map(["A=1,2", "B=3,4"])
    pat = build_routing_pattern(cmap, 4, SR, amplitude=0.1)
    assert len(set(pat.pitches_hz.values())) == 2
    assert np.max(np.abs(pat.buffer)) <= 0.1 + 1e-6

    # Dominant frequency in each solo segment matches the assigned pitch.
    for seg in pat.segments[:2]:
        lb = seg.active[0]
        x = pat.buffer[seg.start : seg.stop, cmap.columns_for(lb)[0]]
        spec = np.abs(np.fft.rfft(x))
        peak_hz = np.argmax(spec) * SR / len(x)
        assert abs(peak_hz - pat.pitches_hz[lb]) < 5


def test_deterministic():
    cmap = build_channel_map(["A=1,2", "B=3,4"])
    a = build_routing_pattern(cmap, 4, SR).buffer
    b = build_routing_pattern(cmap, 4, SR).buffer
    np.testing.assert_array_equal(a, b)


def test_amplitude_cap():
    cmap = build_channel_map(["A=1", "B=2"])
    with pytest.raises(ValueError, match="amplitude"):
        build_routing_pattern(cmap, 2, SR, amplitude=0.9)


@pytest.mark.parametrize("beeps", [0, -1, -5])
def test_rejects_impossible_beep_counts(beeps):
    cmap = build_channel_map(["A=1", "B=2"])
    with pytest.raises(ValueError, match="beeps"):
        build_routing_pattern(cmap, 2, SR, beeps=beeps)


@pytest.mark.parametrize("samplerate", [0, -48_000])
def test_rejects_non_positive_samplerate(samplerate):
    cmap = build_channel_map(["A=1", "B=2"])
    with pytest.raises(ValueError, match="sample rate"):
        build_routing_pattern(cmap, 2, samplerate)


def test_rejects_samplerate_too_low_for_the_pitches():
    # A 330 Hz tone needs more than 660 samples/s, or it plays as a different pitch.
    cmap = build_channel_map(["A=1", "B=2"])
    with pytest.raises(ValueError, match="sample rate"):
        build_routing_pattern(cmap, 2, 660)


@pytest.mark.parametrize("amplitude", [0, -0.1, 0.51, float("nan"), float("inf")])
def test_rejects_unsafe_or_meaningless_amplitude(amplitude):
    cmap = build_channel_map(["A=1", "B=2"])
    with pytest.raises(ValueError, match="amplitude"):
        build_routing_pattern(cmap, 2, SR, amplitude=amplitude)


def test_single_beep_is_the_smallest_valid_pattern():
    cmap = build_channel_map(["A=1", "B=2"])
    pat = build_routing_pattern(cmap, 2, SR, beeps=1)
    assert all(s.stop > s.start for s in pat.segments)
    assert all(np.any(pat.buffer[s.start : s.stop]) for s in pat.segments)
