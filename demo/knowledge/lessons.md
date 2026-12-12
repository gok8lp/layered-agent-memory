# Lessons Learned

> Operational lessons and post-incident rules. Every bullet should include a YYYY-MM-DD date and a source reference.

- 2026-11-02 · Always verify SHA-256 checksums on a sample restore rather than trusting backup exit codes alone (`ops/restic-verify.sh`).
- 2026-11-21 · Bound background indexing queues with an explicit batch limit so local embedding jobs do not OOM small laptops (`web/search/indexer.py`).
- 2026-12-04 · Test Android Room migrations against realistic multi-hour GPX fixtures before changing schema versions (`mobile/db/migrations.kt`).
- 2026-12-06 · Run vacuum before archiving legacy SQLite databases.
