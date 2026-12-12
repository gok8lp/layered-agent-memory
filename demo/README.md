# Demo Vault

This folder is a self-contained, fictional English Markdown vault for trying `layered-agent-memory` (`hafiza`) without exposing real notes.

## Contents

- `Companion/Threads.md` — 6 active project cards (`~3.5k` chars) including a `[pinned]` card, a `(Eski adım: ...)` superseded marker, and repeating `**Status**` lines so scoring and sleep dry-runs have realistic input.
- `Companion/Last-Session.md` — 4 session cards (`~3.3k` chars, ~111% of the default `3,000`-char limit) so `hafiza ram` and `hafiza map` demonstrate a live RAM pressure warning.
- `knowledge/decisions.md` and `knowledge/lessons.md` — dated engineering notes where most bullets include sources and one bullet intentionally lacks a source for `hafiza sources audit`.

## Try it

Run commands from the repository root with `HAFIZA_VAULT=demo` and `HAFIZA_COMPANION=Companion` (set `HAFIZA_DURUM` to a temporary directory if you want isolated state):

```sh
HAFIZA_VAULT=demo HAFIZA_COMPANION=Companion hafiza map
HAFIZA_VAULT=demo HAFIZA_COMPANION=Companion hafiza ram
HAFIZA_VAULT=demo HAFIZA_COMPANION=Companion hafiza score
HAFIZA_VAULT=demo HAFIZA_COMPANION=Companion hafiza open "NotePulse"
HAFIZA_VAULT=demo HAFIZA_COMPANION=Companion hafiza sources audit demo/knowledge/decisions.md
HAFIZA_VAULT=demo HAFIZA_COMPANION=Companion hafiza sleep --dry-run
HAFIZA_VAULT=demo HAFIZA_COMPANION=Companion hafiza handoff worker "review backup"
```

If `hafiza` is not yet on `PATH`, substitute `python3 hafiza/hafiza.py` for `hafiza`.
