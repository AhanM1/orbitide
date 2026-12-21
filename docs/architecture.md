# Orbitide architecture

Orbitide scans a room and shows, through the phone camera, where to put the Bluetooth speakers you already own. It then calibrates their timing and level for one listening seat.

## Device responsibilities

| Device | Owns | Tech |
|---|---|---|
| **Mac host** (primary) | Playback timeline, logical→physical channel map, per-speaker delay/gain, acoustic analysis, placement scoring, session state | Python, NumPy, SciPy, sounddevice/PortAudio → Core Audio; FastAPI from Stage 2 |
| **iPhone client** (Stage 2+) | UI, calibration mic capture, AR session and anchors, surface selection | Swift, SwiftUI, AVAudioEngine (`.measurement` mode), ARKit, RealityKit, RoomPlan (Stage 5, LiDAR only) |
| **Bluetooth speakers** | Sound output only. Each one is usually 2 channels in an Aggregate Device | A2DP via macOS |
| **Windows PC** | Testing; *possible* networked playback node (fallback only) | — |

## Data flow

```
                Wi-Fi (HTTP/JSON + WAV upload)
  ┌──────────┐  ─────────────────────────────▶  ┌──────────────────────────────┐
  │  iPhone  │  commands: identify/calibrate    │           Mac host           │
  │  mic+AR  │  ◀─────────────────────────────  │ ┌──────────┐  ┌────────────┐ │
  └────▲─────┘  results: offsets, gains,        │ │ timeline │─▶│ channel map│ │
       │        layout (surface IDs, roles)     │ └──────────┘  └─────┬──────┘ │
       │                                        │ analysis (pure) ◀── WAV      │
       │ acoustic path                          └───────────────────────┼──────┘
       │                                         one Core Audio stream  │ Bluetooth
       └──────────── 🔊 A   🔊 B   (🔊 C  🔊 D) ◀────────────────────────┘
```

**Wi-Fi requests trigger operations. The Mac schedules every sound inside one audio timeline.** Because we never ask the network for sample-accurate timing, the phone and Mac clocks don't have to be synchronized. Relative arrival times come from the known chirp spacing within *one* phone recording.

## Layering rule

```
cli / api (FastAPI, later)  ──▶  audio_io (sounddevice)  — the only hardware-touching module
          │
          └──────────────────▶  pure modules: channel_map, routing_pattern, (later) signals,
                                 analysis, placement — NumPy in, NumPy/dataclasses out
```

Analysis gets a NumPy array and a sample rate. It does not know whether they came from a live stream, a saved WAV or the phone. The tests rely on this, and so will replaying saved recordings.

## Conventions

- **Channels are 1-based** in the CLI and JSON, matching Audio MIDI Setup → *Configure Speakers*. `ChannelMap.columns_for` is the only place that converts to 0-based buffer columns.
- **Sample rates are explicit.** Arrival times use the *recording* rate. Delay corrections become output frames at the *playback* rate.
- **Units:** seconds and Hz in APIs, metres for geometry. Room axes are defined in Stage 3.
- **Data:** JSON for profiles, geometry, assignments and calibration metadata. WAV for signals and recordings. `data/` and `results/` are git-ignored.

## Stage gates

| Stage | Gate to move on |
|---|---|
| 1. Mac routing + sync | (a) Verified channel map by ear. (b) Chirp offsets estimated on synthetic data to within 1 sample. (c) Measured before/after residual distribution over 10 min, plus a reconnection, with dropouts logged |
| 2. iPhone remote + mic | Phone → Mac → speakers → phone loop yields offsets/gains. A fresh recording confirms the correction. Session IDs prevent result mix-ups |
| 3. Placement (manual room) | Two feasible layouts for a real room, each with a readable explanation, and measured comparison |
| 4. AR guidance | A newcomer places the right speaker on the right surface using only the phone |
| 5. RoomPlan + surround | End-to-end scan → recommend → place → calibrate → listen. Tested hardware and configurations reported |

## Channels ≠ speakers (explicit policy)

The routing layer maps *logical speaker labels* to physical channels. A later **render** step maps *source channels* (e.g. L, R, or 4-ch L/R/SL/SR) to speaker labels:

- **source = speakers:** 1:1 by role.
- **source > speakers** (4-ch scene, 2 speakers): fold down by role. Rears are mixed into the same-side front at −3 dB, and the downmix is reported in the UI.
- **source < speakers** (stereo, 4 speakers): rears get the same-side front channel, delayed and attenuated, or stay silent (user choice). No fake surround is implied.

This gets formalized in Stage 3. It's listed here so nobody silently drops channels in the meantime.

## Fallback decision (Stage 1)

If one Mac can't keep two Bluetooth speakers independently addressable and stable, record the failure mode before picking a fallback. Possible failures:

1. **Routing fails:** the Aggregate Device won't open, or sound comes out of the wrong or both speakers.
2. **Stable offset:** fine, because a constant delay fixes it.
3. **Gradual drift:** try *Drift Correction* in Audio MIDI Setup first.
4. **Abrupt latency jumps or dropouts:** these come from codec renegotiation or interference.

Only 1 or uncorrectable 3/4 justify evaluating the Windows PC as a networked playback node. That route needs buffering plus clock sync (NTP-like offset estimation and resampling), which is a significant cost, so it needs evidence first.

## Future modules and endpoints (not created yet)

- `signals.py` (log-sine chirps), `analysis.py` (cross-correlation arrival, level), `timeline.py` (scheduled multi-event playback with per-speaker delay/gain) — Stage 1 next
- `api.py` (FastAPI): `POST /sessions`, `POST /sessions/{id}/identify/{speaker}`, `POST /sessions/{id}/calibrate` → sequence timing, `POST /sessions/{id}/recording` (WAV + sample rate), `GET /sessions/{id}/result` — Stage 2
- `placement.py`, `room.py` (surfaces with stable IDs, listener pose) — Stage 3
