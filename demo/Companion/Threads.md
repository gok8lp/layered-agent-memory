# Threads

> Active project memory cards. Keep dated status lines and next steps concise.

## Active Threads
### Weekly plan [pinned]
- **Status (2026-12-11):** Completed schema migration tests for NotePulse and verified Sunday snapshot pruning on the home server; mid-week sprint focused on offline sync stability.
- **Next step:** Review open `TrailLog` background sync bug, benchmark `RRF` k=60 search recall, and lock Friday release checklist.
- **Decisions:** Keep all CLI automation zero-dependency on Python 3.10+ (`knowledge/decisions.md`).

### NotePulse web app
- **Status (2026-11-18):** Built initial FastAPI skeleton and markdown importer; tag autocomplete works on 2,000 sample notes.
- **Status (2026-12-09):** Added hybrid local search combining SQLite FTS5 (`porter unicode61` tokenizer) with quantized embeddings via Reciprocal Rank Fusion (`k=60`) on dev port `8042`; SSE streaming endpoint passes integration tests.
- **Benchmarks (2026-12-04):** Measured p95 query latency at `18 ms` over `12,000` markdown chunks using 384-dim int8 vectors on CPU; incremental indexer caps batches at `64` documents to keep worker RSS under `256 MB`.
- **Architecture:** Single-process FastAPI backend serves the prebuilt React SPA static bundle and exposes `/api/search` and `/api/notes` endpoints.
- **Open issue:** Browser paste handler drops code-fence language tags when copying multi-line blocks from Firefox on Wayland.
- **Next step:** Fix the Wayland clipboard parser in `web/src/editor/paste.ts` and add a Playwright regression test before tagging `v0.4.0`.

### TrailLog mobile app
- **Status (2026-12-07):** Offline GPX track recorder runs on Android 15; Room database migration v3 passed instrumentation tests and battery drain stayed at `1.8%/hr` during a 4-hour hike.
- **Sync notes:** Delta upload batches `50` track points per protobuf frame and retries with exponential backoff (`30s` base).
- **Next step:** Wire `WorkManager` periodic constraint (`NetworkType.UNMETERED`) to flush queued GPX segments automatically. (Eski adım: 2026-11-24 Evaluate Flutter prototype)

### Home server backup
- **Status (2026-12-05):** Nightly `restic` snapshots run at `02:30` from `/srv/data` to an encrypted offsite bucket; retention keeps `7` daily, `4` weekly, and `6` monthly archives.
- **Verification:** Last restore drill on `2026-11-29` recovered `42 GB` in `14 min` with zero SHA-256 mismatches (`knowledge/lessons.md`).
- **Next step:** Configure a systemd `OnFailure=` alert on `restic-check.service` and run `restic check --read-data-subset=5%` after each weekly prune.

### Machine learning reading list
- **Status (2026-12-01):** Finished MemGPT virtual-context paging notes and Zep bi-temporal graph paper; summarized retrieval vs. consolidation trade-offs in `knowledge/decisions.md`.
- **Benchmarks to track:** LongMemEval, LoCoMo, and needle-in-haystack multi-hop variants for evaluating memory compaction losses.
- **Next step:** Read the Generative Agents recency-importance decay section and prototype a synthetic 10-question benchmark harness for memory CLI tools.

### Legacy RSS reader
- **Status (2026-10-08):** Python feedparser daemon migrated to container; OPML import works for 90 feeds, but SQLite lock contention appears when polling intervals overlap.
- **Archive candidate:** Low priority since migrating daily news reading to terminal digest scripts (`Last-Session` notes in October).
- **Next step:** Export the remaining OPML subscriptions to `archive/feeds-2026.opml` and mark the container read-only.
