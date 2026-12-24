# Step 1: harden-base

**Status:** passed
**Started:** 2026-12-23

## Goal

The CLI and audio wrapper are tested without hardware. Bad input stops with a clear error, odd input warns, and a faulty playback can never look like a pass.

## Check

```bash
cd host && .venv/bin/python -m pytest -q
```

**Passes when:** exit code 0, with tests for `beeps` ≤ 0, sample rate ≤ 0, unknown device, too few channels, and `--dry-run` never playing.

## Limits

- Files this loop may edit: `host/src/orbitide/{audio_io,cli,routing_pattern}.py`, `host/tests/`, `README.md`, this file
- Other loops running now, and their files: none
- Out of scope: recording, chirps, real playback
- Stop after 3 failed attempts, or when the same failure happens twice.

## Design choices

- Input that works but may mislead (non-default sample rate, one-channel speaker): **warn and continue**, so experiments stay possible.
- Buffer problem reported during playback: **count it as failed**, so later automated checks can't pass on a glitchy run.
- Exit codes that follow from this: 0 = played cleanly or dry run, 1 = played but faulty, 2 = could not run.

## Tests written first

- `test_routing.py`: impossible beeps and sample rates are refused. Catches silent "successful" runs.
- `test_audio_io.py`: device lookup, configuration check and playback against a fake `sounddevice`. Catches wrong-device and swallowed-error mistakes.
- `test_cli.py`: exit codes, warnings, and exactly what reaches the player. Catches dry runs that play sound.

## Log

### Baseline (2026-12-23): tests written, code unchanged

- Output: 24 failed, 51 passed. Expected: each failure is a gap the tests were written to find.
- Found while studying the real library: a Bluetooth device with a mic is listed twice under one name, so choosing it by name failed as "multiple devices".

### Attempt 1 (2026-12-23)

- Changed: `validate_settings` refuses bad beeps, sample rate and amplitude before the device is opened; device lookup considers outputs only; playback errors become `DeviceError`; odd input warns; a buffer problem exits 1.
- Command run: the check above
- Output: 75 passed
- Outcome: passed
- Also run on the Mac with the real audio library, using `--dry-run` (no sound): a name shared by an input and an output now resolves to the output; zero beeps, a zero sample rate and an unknown device each exit 2.

## Result

**passed**: no sound was played in this loop, so nothing here shows that real speakers work. Known limit for Step 3: the Mac may not report a speaker that vanishes mid-playback, and never reports Bluetooth dropouts. Only a recording can catch those.

## Taught back

Sample rate, channels, buffers and underruns; fakes, exit codes and tests-first. To try: predict what `--samplerate 600` does with speakers at 220 and 330 Hz, then run it with `--dry-run`.
