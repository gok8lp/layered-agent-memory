# Last Session

## 2026-12-09 19:40 · notepulse-search · a1b2c3d4
- Implemented hybrid local search combining SQLite FTS5 (`porter unicode61` tokenizer) with quantized 384-dim int8 embeddings using Reciprocal Rank Fusion (`k=60`) on dev port `8042`.
- Measured p95 query latency at `18 ms` across `12,000` markdown chunks on CPU; single-field BM25 missed synonym queries while dense-only search degraded on exact symbol names.
- Added an explicit batch-size cap (`64` documents per pass) to `web/search/indexer.py` after profiling peak worker RSS during full vault rebuilds, keeping memory under `256 MB`.
- Verified `/api/search` and `/api/notes` SSE streaming endpoints with `48` passing integration tests; isolated remaining browser paste bug on Firefox Wayland.
- Next session: fix code-fence language stripping in `web/src/editor/paste.ts` and add a Playwright regression test before Friday.

## 2026-12-07 14:15 · traillog-sync · e5f60718
- Completed Android 15 instrumentation testing for Room database migration v3 using a realistic 4-hour synthetic GPX track fixture; background battery drain held steady at `1.8%/hr`.
- Refactored the protobuf delta uploader in `mobile/sync/batcher.kt` to cap frames at `50` track points and apply exponential backoff (`30s` base) on flaky cellular handoffs.
- Added strict checksum comparison after chunked uploads so partial retries cannot duplicate trail segments in local SQLite storage or remote object buckets.
- Recorded the migration testing rule in `knowledge/lessons.md` and updated `TrailLog mobile app` progress markers in `Threads.md`.
- Next session: wire `WorkManager` periodic constraint (`NetworkType.UNMETERED`) to flush queued GPX segments automatically.

## 2026-12-05 21:05 · backup-drill · 9a0b1c2d
- Executed full `42 GB` restore drill from the encrypted offsite `restic` repository onto a scratch volume; restore finished in `14 min` with zero SHA-256 verification mismatches.
- Audited automated snapshot schedule (`02:30` daily from `/srv/data`) and confirmed retention policy (`7` daily, `4` weekly, `6` monthly archives) reclaimed `11 GB` of stale blocks.
- Verified zero-dependency shell and Python 3.10+ preflight checks in `scripts/backup-check.sh` so cron/systemd units fail fast if mount points are missing.
- Documented checksum restore verification in `knowledge/lessons.md` and drafted `restic-check.service` failure hook edits.
- Next session: configure systemd `OnFailure=` webhook alert and add `restic check --read-data-subset=5%` to weekly prune.

## 2026-12-02 11:30 · weekly-review · 3e4f5a6b
- Reviewed all six active project cards in `Threads.md`, pinned `Weekly plan [pinned]`, and flagged `Legacy RSS reader` as an archive candidate after two months of inactivity.
- Audited `knowledge/decisions.md` for missing source links and verified that three architectural decisions carry dated file references while one retention entry still lacks a source.
- Summarized MemGPT virtual-context paging and Zep bi-temporal knowledge graph papers under `Machine learning reading list` to guide memory compaction experiments.
- Checked `pyproject` tooling notes and confirmed zero external dependencies remain required across the core CLI modules.
- Next session: benchmark NotePulse hybrid search latency and verify TrailLog offline queue flush behavior.
