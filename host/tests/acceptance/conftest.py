"""Safety net for every acceptance test: the real sounddevice cannot be imported.

A test that forgets to install a fake then fails instead of playing sound.
"""

import sys

import pytest


@pytest.fixture(autouse=True)
def no_real_audio(monkeypatch):
    monkeypatch.setitem(sys.modules, "sounddevice", None)
