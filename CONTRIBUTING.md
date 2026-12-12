# Contributing

Contributions are welcome. This project stays intentionally small, local, and easy to inspect.

## Design Rules

- **Zero dependencies:** Python 3.10+ standard library only. Do not add third-party packages.
- **Small single-purpose modules:** Keep each file focused on one job (see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)).
- **Preserve safety invariants:**
  - Never delete user notes or facts (archive or invalidate instead).
  - Use `ortak.atomik_yaz` with SHA checks and `ortak.yedekle` before mutating vault files.
  - Keep secret filtering (`ortak.GIZLI`) active on all stored facts, reports, and notifications.
  - Session hooks must fail open (`exit 0`).
- **No personal data:** Never commit real vault notes, local paths, tokens, or session logs.

## Running Tests

```sh
python3 -m unittest discover -s hafiza -p 'test_*.py' -v
python3 -m unittest discover -s evals -p 'test_*.py' -v
```

CI runs this suite on Python 3.10, 3.11, 3.12, and 3.13.

## High-Value Areas

- **CLI output i18n:** Translating printed output and report headers to English and other languages (command/flag aliases already exist in `hafiza/hafiza.py`).
- **Documentation translations:** Adding or updating translations under `docs/i18n/`.
- **Agent integrations:** Hook setups for CLI agents beyond Claude Code.
- **Benchmarks:** Harder downstream task evaluations under `bench/` that go beyond lookup questions.
- **macOS scheduling:** `launchd` plist templates matching the `systemd/` timers.

## Pull Requests

Keep PRs scoped to one change, add or update unit tests for behavioral changes, and describe how you verified them.
