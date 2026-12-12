# Architectural Decisions

> Durable technical choices. Every bullet should include a YYYY-MM-DD date and a source reference.

- 2026-10-18 · Use pure Python 3.10+ standard library for local automation scripts to avoid virtualenv drift ([[Weekly plan]], `scripts/backup-check.sh`).
- 2026-11-12 · Switch NotePulse search from pure cosine similarity to Reciprocal Rank Fusion (k=60) combining SQLite FTS5 and int8 embeddings (`web/search/hybrid.py`).
- 2026-11-28 · Cap GPX upload batches at 50 points per protobuf frame to bound cellular retry memory on TrailLog (`mobile/sync/batcher.kt`).
- 2026-12-03 · Retain local rotation logs for 14 days before pruning.
