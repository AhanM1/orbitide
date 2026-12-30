# Build rules

Read [PLAN.md](PLAN.md) for the current step, [docs/architecture.md](../docs/architecture.md) for the design, and [loops/README.md](loops/README.md) before starting any step.

## Rules

- Be meticulous. Write a comprehensive test suite first, then the code.
- Claude writes most of the code. Ask the user about design choices before building, with a recommendation, and teach along the way: explain the idea first, then walk through what was built and why.
- Explain audio and software as if to a beginner: define each term in plain words when it first appears, and use this project's own code or sounds as the example.
- Act once there is enough information. Give a recommendation, not a survey, and ask only when the decision is really the user's.
- Don't spawn agents unless the user asks. Running the director (`claude --agent director`) counts as asking.
- Commit or push only when asked, and never commit likely secrets. Running the director counts as asking for commits, pushes and merges of verified pull requests.
- Look at a target before deleting or overwriting it.
- Report results faithfully, including failed tests.
- Keep the user's personal and project details out of requests to outside services.
- Run slow commands in independent parallel parts, without skipping checks or making results less reliable.

## Commands

```bash
cd host
.venv/bin/python -m pytest -q      # hardware-free tests
.venv/bin/orbitide devices         # list audio devices
```

`routing-test` makes sound. Use `--dry-run` unless the user is ready to listen. Agents must never play sound: they always use `--dry-run`, and tests use a fake audio device.
