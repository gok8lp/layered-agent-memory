# Demo Vault

This folder is a self-contained, fictional English Markdown vault for trying `layered-agent-memory` (`hafiza`) without exposing real notes.

## Contents

- `memory/Topics.md` — 6 active topic cards (`~3.5k` chars) including a `[pinned]` card, a `(Eski adım: ...)` superseded marker, and repeating `**Status**` lines so scoring and sleep dry-runs have realistic input.
- `memory/Sessions.md` — 4 session cards (`~3.3k` chars, ~111% of the default `3,000`-char limit) so `hafiza ram` and `hafiza map` demonstrate a live RAM pressure warning.
- `knowledge/decisions.md` and `knowledge/lessons.md` — dated engineering notes where most bullets include sources and one bullet intentionally lacks a source for `hafiza sources audit`.

## Try it

Run commands from the repository root with `HAFIZA_VAULT=demo` (the `memory/` folder is found automatically; set `HAFIZA_DURUM` to a temporary directory if you want isolated state):

```sh
HAFIZA_VAULT=demo hafiza map
HAFIZA_VAULT=demo hafiza ram
HAFIZA_VAULT=demo hafiza score
HAFIZA_VAULT=demo hafiza open "NotePulse"
HAFIZA_VAULT=demo hafiza sources audit demo/knowledge/decisions.md
HAFIZA_VAULT=demo hafiza sleep --dry-run
HAFIZA_VAULT=demo hafiza handoff worker "review backup"
```

If `hafiza` is not yet on `PATH`, substitute `python3 hafiza/hafiza.py` for `hafiza`.
