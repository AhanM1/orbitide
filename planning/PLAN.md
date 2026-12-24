# Orbitide plan

This is the order of work, from today's code to the MVP to the finished project. [docs/architecture.md](../docs/architecture.md) says how the system is shaped. This file says what to build next and how we know it worked. Each step runs as a loop: see [loops/README.md](loops/README.md). General rules are in [build-rules.md](build-rules.md).

## Where we are going

**Final version.** You scan a room with an iPhone. Orbitide recommends where your Bluetooth speakers should go, shows each spot in AR, calibrates timing and level for one seat, and plays a multichannel surround file (4-channel or 5.1 WAV) there.

**MVP.** One Mac, two Bluetooth speakers, one seat, no iPhone app. One command measures the speakers and saves a correction. A second plays a stereo WAV with that correction on or off, so the difference can be heard and measured.

The MVP comes first because everything else depends on one unproven assumption: **that two Bluetooth speakers on one Mac hold a steady enough relative delay to be corrected.** AR guidance is worth little if they don't. Step 7 answers this before we build on top of it.

**After the MVP, two things lead:** surround playback and AR placement guidance. Placement scoring starts simple. There is no fixed deadline, so steps are ordered by risk and learning, not by date.

**Not in the MVP:** phone app, AR, placement advice, more than two speakers, network playback, live system audio.

## Where we are now (2026-12-23)

| Area | State |
|---|---|
| Channel map, routing pattern | Written. 17 hardware-free tests pass |
| `cli.py`, `audio_io.py` | Written, no tests |
| Routing on real speakers | No result recorded in the repo |
| Recording, chirps, analysis, correction | Not started |
| iPhone app | Not started. Full Xcode is not installed on this Mac |

Known defect: `--beeps 0` is accepted. It builds segments that end before they start, so the CLI would play silence and report success. Step 1 fixes it.

## Ideas the design rests on

**1. Relative timing from one recording.** We never need to know when the Mac "really" played a sound. We compare arrivals from different speakers inside one recording.

**2. Play chirps in mirror order: A B B A.** The Mac's output and the microphone run on different clocks. A rate mismatch of 50 parts per million shifts arrivals by 50 µs for each second between chirps, about 2.4 samples at 48 kHz, which would break a 1-sample target. In mirror order, every speaker's chirps have the same average scheduled time, so the chirp-spacing error cancels when we subtract averages. What remains is a tiny scaling of the delay itself: 30 µs, or 1.4 samples, for a 300 ms delay at 100 parts per million. We remove that too, by comparing the measured gap between a speaker's two chirps with the scheduled gap and dividing out the ratio. The same trick extends to A B C D D C B A.

**3. Delay the early speaker, turn down the loud one.** With arrival `t_i` and level `L_i` (dB):

    delay_i = max(t) - t_i        gain_i = min(L) - L_i   (dB, never positive)

Never boosting means a correction cannot cause clipping.

**4. Take the first strong peak, not the biggest.** A reflection can be louder than the direct sound, but it always arrives later.

**5. A clean stream status does not prove clean sound.** PortAudio reports buffer problems on the Mac. It cannot see a Bluetooth dropout after that, so dropouts must be found in the recording.

**6. A calibration expires.** Reconnecting may change the delay, as may simply reopening the stream. Moving a speaker or the seat, or changing volume, also invalidates it. Step 7 measures the first two.

## Target numbers

Ahan agreed the timing targets on 2026-12-23. The level and dropout targets are proposals to confirm before Step 7. Changing a target after measuring means restarting the loop and logging why.

| Quantity | Target | Reason |
|---|---|---|
| Arrival error, simulated | ≤ 1 sample at 48 kHz (21 µs) | The method should be far better than the hardware |
| Relative delay after correction, median | ≤ 1 ms | Around 1 ms, a phantom centre collapses toward the earlier speaker. 1 ms is also 34 cm of sound travel |
| Same, 95th percentile over 10 min | ≤ 5 ms | A working limit to stay clear of audible echo on sharp sounds |
| Level difference after correction | ≤ 1 dB | Small enough not to pull the image noticeably |
| Dropouts in 10 min | 0 | Any dropout is audible |

## Test strategy

Tests come **before** the code in every step.

1. **Unit tests** compare pure functions with answers worked out by hand.
2. **Simulator tests** (from Step 2) push a playback buffer through a fake room with a known delay, gain, reflections, noise, clock mismatch and dropouts. The code must recover the values we put in.
3. **CLI tests** replace `audio_io` with a fake, so exit codes and messages are tested without sound.
4. **Replay tests** (from Step 4) run the analysis on saved real recordings. `data/` is git-ignored, so these skip *visibly* if the files are absent. A skip never counts as a pass.
5. **Hardware checks** use real speakers and a mic. A person sets them up, but the program decides pass or fail through its exit code.

The simulator must be checked against hand-worked cases of its own. Otherwise one mistake shared by simulator and analysis would pass unnoticed.

Every analysis must also **refuse bad input**: silence, clipping, a missing speaker, a cut-off recording or poor signal-to-noise must give an error, never a plausible number.

## How we work together

Claude writes most of the code, in Python and Swift. Ahan makes the design choices and learns how each part works. Every step follows this order:

1. **Explain** the idea, using this project's own code or data.
2. **Ask** the design choices that matter, with a recommendation. The tables below list the first one for each step.
3. **Test, then build**, explaining the parts that aren't obvious.
4. **Teach back:** a short walkthrough of what was built and why, plus one small thing to try, such as changing a value and predicting the result.

Ahan can take over writing any piece by saying so.

## Steps to the MVP

Test commands run from `host/`, written here as `pytest` for `.venv/bin/python -m pytest`. Commands and files that don't exist yet are created by their step. **Every step must also keep the full test suite passing.**

| # | Name | Builds | Check |
|---|---|---|---|
| 1 | `harden-base` | CLI and audio wrapper tests with a fake device; validation of `beeps` and sample rate | `pytest -q` passes, including new tests for `beeps` ≤ 0, sample rate ≤ 0, unknown device, too few channels, `--dry-run` never playing |
| 2 | `simulator` | `simulator.py`: playback buffer in, mic recording out | `pytest tests/test_simulator.py`: hand-worked delay, gain, reflection, clock mismatch and dropout cases |
| 3 | `routing-verify` | Mic recording in `audio_io`; `verify-routing` command; tone detector | `pytest tests/test_verify_routing.py`: accepts correct routing; rejects swapped, silent, doubled and noisy cases |
| 4 | `routing-hardware` | Nothing new: real speakers. Closes gate 1(a) | `orbitide verify-routing …` exits 0 three times in a row, then once after reconnecting a speaker |
| 5 | `chirps` | `signals.py`: log chirps with fades, mirror-order schedule | `pytest tests/test_signals.py`: length, band, peak level, sharp autocorrelation, equal average times |
| 6 | `arrival-analysis` | `analysis.py`: matched filter, first-peak choice, level. Closes gate 1(b) | `pytest tests/test_analysis.py`: ≤ 1 sample error across the test grid below |
| 7 | `stability` | `measure-stability` command and saved results. **Go/no-go** | `orbitide measure-stability … --minutes 10` exits 0 against the target numbers |
| 8 | `correction` | `correction.py`: delays and gains from arrivals, applied to a buffer | `pytest tests/test_correction.py`: simulated residual ≤ 1 sample and ≤ 0.1 dB, no gain above 0 dB |
| 9 | `calibrate` | `calibrate` command: measure, correct, **measure again**, save profile. Also reports how the speakers' tone differs by frequency band. Closes gate 1(c) | `orbitide calibrate …` exits 0 only if the second, fresh recording meets the targets |
| 10 | `mvp-play` | `play song.wav --profile … [--bypass]`, level-matched so louder isn't mistaken for better | `pytest tests/test_play.py`, then the MVP acceptance below |

**Test grid for Step 6:** offsets of 0, ±0.5 sample, ±10 ms and ±300 ms; 44.1 and 48 kHz; signal-to-noise of 30, 20 and 10 dB; clock mismatch of 0 and ±100 ppm; no reflection, a weaker one and one louder than the direct sound. Then the bad-input cases above, each of which must raise an error.

**Order.** 1 → 2 → 3 → 4, and 2 → 5 → 6. Step 7 needs 4 and 6. Then 8 → 9 → 10. Steps 3 and 5 may run at the same time because they touch different files, provided `cli.py` changes stay in Step 3.

### Step 7: the decision

Measure the A-to-B delay repeatedly in three situations: within one stream for 10 minutes, across 5 stream restarts, and across 3 reconnections.

| Result | What we do |
|---|---|
| Steady within a stream and across restarts | Go. One calibration lasts until reconnection |
| Steady within a stream, different after restarts | Go, but calibrate inside the stream that plays the music |
| Slow, steady drift | Turn on Drift Correction in Audio MIDI Setup and rerun |
| Sudden jumps or dropouts | Log them and rerun once with speakers closer and less interference. If they remain, stop and decide |

If it stops there, the choices are: aim for spacious ambience, which tolerates timing error better than a phantom centre; use wired speakers; or study network playback on the Windows PC. That last one needs clock synchronisation and is a project of its own.

### MVP acceptance

All on real speakers, with results saved under `results/`:

1. `verify-routing` exits 0.
2. `calibrate` exits 0, with its second recording meeting every target.
3. A 10-minute `measure-stability` run with the correction applied exits 0.
4. `play` works with and without `--bypass`.
5. The README lets someone else repeat it, and names the exact speakers and Mac tested.

### Design choices to ask during the MVP

| Step | Question |
|---|---|
| 1 | Which bad inputs should stop the program, and which should only warn? |
| 2 | How realistic must the fake room be: a few reflections, or a full room model? |
| 3 | How sure must the detector be before it says a speaker is in the wrong place? |
| 5 | Chirp length and range: longer survives noise better, but is more annoying to hear |
| 6 | How strong must a first peak be to count as the direct sound? |
| 7 | Go, adjust or stop, from the measured results |
| 8 | Whole-sample delays (simple) or fractional ones (finer)? |
| 9 | When should a saved calibration be refused as too old? |
| 10 | What should `play` do if the profile doesn't match the connected speakers? |

## Steps to the final version

These are less detailed on purpose. Each gets an exact check when its loop file is written, using what the MVP taught us.

| # | Name | Builds | Check will be based on | First design choice |
|---|---|---|---|---|
| 11 | `render` | `render.py`: 4-channel and 5.1 WAVs to whatever speakers exist | Generated test files with a different tone per channel: each lands where expected or is reported as dropped; no clipping | What happens to the centre and bass channels? |
| 12 | `four-speakers` | Up to 4 speakers on one Mac. **Needs two more speakers** | Step 7's check on 3, then 4 speakers. The highest count that passes is the supported limit | Which speakers to add, after Step 7 passes |
| 13 | `host-api` | FastAPI sessions, upload, results; pairing token, since it listens on the local network | Wrong session, duplicate upload, bad WAV and missing token all rejected | How the phone finds and pairs with the Mac |
| 14 | `ios-remote-mic` | SwiftUI remote; mic capture with voice processing off | Phone and Mac mic agree within 1 ms at the same position; full loop passes. Closes gate 2 | What the main screen shows |
| 15 | `room-model` | `room.py`: axes, surfaces with stable IDs, seat and facing direction | JSON round-trip and geometry tests | Which facts about a surface matter |
| 16 | `ar-marking` | ARKit: mark the seat and usable surfaces by hand, no LiDAR needed | Marked distances within a set error of tape-measured ones | How marking a surface should feel |
| 17 | `placement` | `placement.py`: simple score from angle, distance match and height, with a reason for each | Hand-worked rooms rank as expected; impossible rooms are refused | How to trade a good angle against equal distance |
| 18 | `ar-guidance` | Speaker footprint and direction arrow shown at each target | Placed position within a set distance of the target; a newcomer completes it unaided. Closes gate 4 | What the guide shows and when it says "done" |
| 19 | `placement-measured` | Two layouts compared in a real room | Both calibrate within targets; comparison report generated. Closes gate 3 | Which two layouts to compare |
| 20 | `final` | Mark room → recommend → place → calibrate → play a surround file | Every earlier check passes in one session, plus a blind listening test | Which piece to demo |
| 21 | `roomplan` | Optional: room scan on a LiDAR iPhone, feeding the same room model | Scanned dimensions within a set error of tape-measured ones. Closes gate 5 | When a scan should override hand-marked surfaces |

**Order.** Step 11 needs no new hardware, because the simulator can stand in for four speakers. If the extra speakers haven't arrived, skip Step 12 and carry on with 13, but Step 12 must pass before Step 20 claims surround. Step 21 waits for a Pro iPhone; everything before it works on a non-Pro one.

This order replaces the stage order in the architecture doc. The gates themselves still apply.

**Blind test for Step 20:** the program plays corrected or uncorrected sound at random and scores the answers. At least 12 of 16 correct has under a 4% chance of happening by guessing.

## Risks

| Risk | Sign | Response |
|---|---|---|
| Bluetooth delay is unstable | Step 7 fails | Decision table above |
| Opening a Bluetooth device's own mic drops it to call-quality audio | It also appears as a 16 kHz input, as the headphones on this Mac do | Never record from a playback device; refuse it in code |
| Mic processing distorts the result | Phone and Mac mics disagree | Use the Mac mic for the MVP; compare in Step 14 |
| Mic isn't where the listener's head is | Good numbers, poor sound | Put the Mac at the seat to measure; 10 cm costs up to 0.3 ms |
| A speaker sleeps or fades in after silence | First chirp missing or quiet | Play a quiet lead-in; reject the run if the pair of chirps disagree |
| Too many Bluetooth links for one Mac | Dropouts at 3 or 4 speakers | Step 12 sets the supported limit |
| Two different speaker models sound different | Levels match but the image shifts with pitch | Compare levels in a band both can play; report the tone difference in Step 9, then decide whether to correct it |
| No LiDAR on the first iPhone | Room scanning unavailable | Hand-marked surfaces are the main path; Step 21 is optional |

## Needed from Ahan

- **Before Step 4:** the two speakers' model names, and the `Orbitide Pair` aggregate device.
- **Before Step 7:** agreement on the level (1 dB) and dropout (0) targets.
- **Before Step 12:** two more Bluetooth speakers, bought or borrowed only after Step 7 passes.
- **Before Step 14:** full Xcode installed; iPhone model and iOS version.
- **Before Step 21:** a Pro iPhone with LiDAR.
