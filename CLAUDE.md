# Orbitide

Follow the build rules, and read [planning/PLAN.md](planning/PLAN.md) before starting any step.

@planning/build-rules.md

## Where things live

- `host/src/orbitide/`: the Python package. `audio_io.py` is the only module that touches audio hardware; `cli.py` calls it. Everything else is pure: NumPy in, NumPy or dataclasses out.
- `host/tests/`: unit tests. `host/tests/acceptance/`: the tests that define "done" for an issue. Whoever writes the code may not change those.
- `docs/architecture.md`: the design. `ios/`: a placeholder until Step 14.

Conventions: channels are numbered from 1 outside the code, and only `ChannelMap.columns_for` converts them. Units are seconds and Hz, and sample rates are always passed explicitly. The CLI exits 0 for a clean or dry run, 1 for faulty playback and 2 if it could not run.

## Director workflow

- `.claude/director.json` holds the setup and check commands. `main` changes only through pull requests, and CI runs on macOS.
- `planning/PLAN.md` and `planning/loops/` stay the process. GitHub issues track the work: each step's issue links its plan row and loop file, and the loop file links the issue.
- The loop file is updated in the step's own pull request: design choices, every attempt including failures, and the result.
- Finish each step with the teach-back from the plan.

## Decisions reserved for Ahan

- The design choices listed in the plan for each step
- Target numbers, and go or no-go at Step 7
- Anything that plays sound or needs real speakers, a microphone or a phone
