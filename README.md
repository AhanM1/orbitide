# Orbitide

Orbitide scans your room, shows you in AR where to put the Bluetooth speakers you already own, and calibrates their timing and level so they make a surround image for one seat.

A CS + Music portfolio project. See [docs/architecture.md](docs/architecture.md) for device roles, data flow and stage gates.

```
host/   Mac host: Python package `orbitide`, CLI, tests
ios/    iPhone client (Stage 2+)
docs/   architecture and experiment notes
planning/   plan, loop rules and build rules
```

**Status: Stage 1. Mac-only routing.** Commands available: `orbitide devices` and `orbitide routing-test`.

## Setup (Mac)

```bash
cd host
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -q          # hardware-free tests
```

The `sounddevice` wheel bundles PortAudio, so you don't need Homebrew.

## Channel numbering

**The CLI numbers channels from 1**, the same as Audio MIDI Setup. Open your Aggregate Device and click **Configure Speakers…** to see the channels listed as 1, 2, 3, 4. A Bluetooth speaker normally takes two consecutive channels, in the order its sub-device appears in the aggregate's list. For example, `--speaker A=1,2` sends one mono signal to both channels of the first speaker.

## First hardware experiment: two-speaker routing

1. **Pair** both speakers in System Settings → Bluetooth. Call them A and B.
2. **Make an aggregate.** Open Audio MIDI Setup (`/Applications/Utilities`), click **+**, choose **Create Aggregate Device**, and rename it `Orbitide Pair`.
   - Tick speaker A first, then B. The order sets the channel numbers: A = 1,2 and B = 3,4.
   - Set **Clock Source** to speaker A. Turn on **Drift Correction** for speaker B only.
   - Write down the sample rate the aggregate shows.
3. **List devices.** Run `.venv/bin/orbitide devices --outputs-only`. `Orbitide Pair` should show 4 `out` channels.
4. **Dry run.** Set system volume low (about 25%), then run:
   ```bash
   .venv/bin/orbitide routing-test --device "Orbitide Pair" --speaker A=1,2 --speaker B=3,4 --dry-run
   ```
5. **Play.** Run the same command without `--dry-run`.

**What you should hear (about 7 s):** 1 s of silence, then

| Time | Expected |
|---|---|
| ~1.0 s | Speaker **A only**: 3 low beeps (220 Hz) |
| ~3.0 s | Speaker **B only**: 3 higher beeps (330 Hz) |
| ~5.1 s | **Both at once**: 3 beeps, A low + B high, forming a fifth |

**Pass:** A plays only during the A segment, B plays only during the B segment, both play in the last segment, nothing is silent or doubled, and the stream reports no underruns. Run it 3 times, then disconnect and reconnect one speaker and run it again.

If it passes, the channel map is verified and we move on to chirp generation, synthetic offset recovery and seat recording. If it fails, write down exactly what you heard (for example, "B silent", "both segments came from A" or "audio cut out after 2 s") before trying anything else. See *Fallback decision* in the architecture doc.

The command exits with 0 if it played cleanly (or was a dry run), 1 if the Mac reported a buffer problem while playing, and 2 if it could not run. A 0 does not rule out Bluetooth dropouts, which the Mac can't see, so listen for gaps.

Useful variants:

- Use `--speaker A=1 --speaker B=3` to check that each speaker's left channel alone still drives the whole speaker. Some speakers play only one side.
- Use `--amplitude 0.05` for a quieter test. The level is capped at 0.5.
