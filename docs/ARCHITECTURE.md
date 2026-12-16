# Architecture

`layered-agent-memory` is organized as small, single-purpose Python 3.10+ standard-library modules with plain-text Markdown/JSONL vault storage and local SQLite/JSON runtime state.

## Modules (`hafiza/`)

- `hafiza/hafiza.py` — Unified CLI entrypoint, English-to-Turkish command/subcommand/flag alias translator, and module dispatcher.
- `hafiza/ortak.py` — Shared vault/state path resolution, `~/.config/hafiza/env` loader, memory folder and file-name resolution (with legacy layout fallback), topic card parser, date extractor, secret regex filter, timestamped backups, and SHA-checked atomic writes.
- `hafiza/ram.py` — Measures `Topics.md` and `Sessions.md` character pressure against configured limits and triggers draining above the threshold (default 85%).
- `hafiza/sayfala.py` — Pages oldest `Sessions.md` session cards verbatim into monthly archive files while keeping at least the two newest cards in RAM.
- `hafiza/puan.py` — Scores `Topics.md` topic cards by recency (14-day half-life), 30-day usage frequency, open-work markers, and pinned status for greedy budget selection.
- `hafiza/acilis.py` — Generates the progressive-disclosure opening map (`map` / Claude `SessionStart` hook with RAM and lesson notices) and retrieves full cards on demand (`open`).
- `hafiza/uyku.py` — Nightly consolidation: imports dated facts, archives superseded steps and low-scoring cards, optionally condenses long cards via `HAFIZA_MODEL_KOMUT` under strict preservation guardrails, and writes a conflict report.
- `hafiza/zaman.py` — Append-only bi-temporal fact store (`valid-from`/`valid-to`) supporting sourced writes, superseding updates, point-in-time queries, topic history, search, and `Topics.md` import.
- `hafiza/kaynak.py` — Audits Markdown notes for bullet lines missing a `YYYY-MM-DD` date or source attribution.
- `hafiza/pano.py` — Builds a ≤1.5k-char isolated handoff packet containing only relevant active facts and topic cards for another agent.
- `hafiza/agirlik_veri.py` — Exports verified, secret-free active facts into chat-format JSONL for future LoRA experiments (does not train models).
- `hafiza/gozlem.py` — Incrementally scans Claude Code, Codex, and Antigravity session logs into SQLite and renders token, cache, cost, skill, and tool-error reports.
- `hafiza/isyeri.py` — Creates, lists, and safely closes/merges isolated per-agent git worktrees while preserving branches.
- `hafiza/kod_harita.py` — Extracts symbol definitions (Python `ast` + regex for Kotlin, Rust, C/C++, JS/TS, Go, shell), outlines, and ripgrep-backed callers with mtime caching.
- `hafiza/ders.py` — Mines user corrections (filtering injected skill/system messages) and high-error tools from transcripts and SQLite into human-reviewed lesson candidates.
- `hafiza/sabah.py` — Morning brief generator: inspects recent GitHub CI failures/issues (read-only), eval status, sleep report, lesson candidates, and 1-day observability, then sends a phone summary.
- `hafiza/bildir.py` — Best-effort, secret-filtered notification helper trying KDE Connect, then `adb` Android notifications, then desktop `notify-send`.
- `hafiza/baglam_bekci.py` — Claude Code `PostToolUse` hook tracking cumulative tool-output volume per session and issuing one-time prompts at 120k, 250k, and 400k characters.
- `hafiza/bitti_bildir.py` — Claude Code `Stop` hook sending a one-time notification when a user prompt takes 5 minutes or longer.

## Evals, Timers & Tooling

- `evals/calistir.py` — Runs skill-routing cases, instruction invariants, `SKILL.md` frontmatter checks, and `hafiza` unit tests against `evals/taban.json` to detect regressions.
- `systemd/hafiza-uyku.{service,timer}` — Nightly consolidation user timer (`04:10`).
- `systemd/hafiza-sabah.{service,timer}` — Morning brief user timer (`07:30`).
- `systemd/hafiza-gozlem.{service,timer}` — Hourly observability log-scan user timer.
- `bench/questions.md` & `bench/grade.py` — 10-question read-only CLI discovery exam and keyword-rule grader for `demo/`.
- `install.sh` & `env.example` — Idempotent installer/uninstaller and configuration file template.

## Data Files

### Vault (`$HAFIZA_VAULT`)

The memory folder is `memory/` (override with `HAFIZA_MEMORY_DIR`).

- `memory/Topics.md` — Active topic cards (`### Title` under `## Active Topics`), treated as working memory (default 8,000-char soft limit).
- `memory/Sessions.md` — Recent session cards (`## YYYY-MM-DD HH:MM · label · id`), paged out oldest-first under RAM pressure (default 3,000-char soft limit).
- `memory/Kurallar.md` — Durable agent rules file written when accepting a lesson with `--target kurallar`.
- `memory/Arşiv/Sessions-YYYY-MM.md` — Append-only monthly archives of verbatim paged-out session cards.
- `memory/Arşiv/Topics-uyku.md` — Append-only archive of superseded steps, low-scoring sleeping cards, and pre-condensation card originals.

Legacy layout: vaults using a `*Companion` folder with `Threads.md` / `Last-Session.md` (and `## Active Threads`, `Last-Session-YYYY-MM.md`, `Threads-uyku.md`) keep working with no config change; files are read and written under their existing names.
- `knowledge/zaman-grafigi.jsonl` — Append-only bi-temporal fact log (`id`, topic, text, `valid-from`/`valid-to`, source, author, verification state).
- `knowledge/uyku-raporu.md` — Latest nightly consolidation summary and active-fact conflict list.
- `knowledge/sabah-ozeti.md` — Latest morning brief covering GitHub CI/issues, evals, sleep report, lessons, and observability.
- `knowledge/gozlem-raporu.md` — Optional Markdown observability report created by `hafiza observe report --write`.
- `knowledge/ders-adaylari.md` — Exported list of pending lesson candidates created by `hafiza lessons write`.
- `knowledge/dersler.md` — Accepted sourced lessons appended by `hafiza lessons accept`.

### Configuration

- `~/.config/hafiza/env` (`$HAFIZA_AYAR`) — Environment settings loaded by CLI modules and systemd units.
- `evals/taban.json` & `evals/vakalar/*.jsonl` — Eval regression baseline and test-case files.

### Local State (`$HAFIZA_DURUM`, default `~/.local/state/hafiza`)

- `gozlem.db` — SQLite database indexing agent calls, token/cache counts, tool errors, skill usage, and client-reported costs.
- `yedek/<name>-YYYYMMDD-HHMMSS.<ext>` — Timestamped pre-write backups taken before modifying vault hand-off files.
- `baglam/<session>.json` — Per-session tool-output character counters for `PostToolUse` (auto-pruned after 7 days).
- `bitti/<session>.json` — Last notified prompt UUID per session so `Stop` notifications fire once per long prompt.
- `ders-durum.json` — Tracks pending, accepted, and rejected lesson candidate IDs.
- `sabah-gorulen.json` — Previously seen CI failure URLs to avoid opening duplicate tasks.
- `eval-son.json` — Machine-readable JSON summary from the most recent `hafiza eval` run.
- `kod-harita/<sha1>.json` — Per-repository mtime-indexed symbol cache for `hafiza code`.
- `pano/<timestamp>-<agent>.md` — Saved handoff packets produced by `hafiza handoff --save`.
- `isyerleri/<repo>/<lane>` — Isolated git worktrees created by `hafiza workspace open`.
- `agirlik-veri.jsonl` — Default chat-format JSONL export written by `hafiza export-weights`.
