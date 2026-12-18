<p align="center">
  <strong>English</strong> ·
  <a href="docs/i18n/README.tr.md">Türkçe</a> ·
  <a href="docs/i18n/README.de.md">Deutsch</a> ·
  <a href="docs/i18n/README.es.md">Español</a> ·
  <a href="docs/i18n/README.fr.md">Français</a> ·
  <a href="docs/i18n/README.pt-BR.md">Português</a> ·
  <a href="docs/i18n/README.ru.md">Русский</a> ·
  <a href="docs/i18n/README.zh-CN.md">简体中文</a> ·
  <a href="docs/i18n/README.ja.md">日本語</a> ·
  <a href="docs/i18n/README.ko.md">한국어</a> ·
  <a href="docs/i18n/README.ar.md">العربية</a> ·
  <a href="docs/i18n/README.hi.md">हिन्दी</a>
</p>

# layered-agent-memory

[![Tests](https://github.com/gok8lp/layered-agent-memory/actions/workflows/test.yml/badge.svg)](https://github.com/gok8lp/layered-agent-memory/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](docs/ARCHITECTURE.md)

A local, zero-dependency memory and infrastructure layer for CLI coding agents backed by plain Markdown files.

Works with Claude Code, Codex, Gemini/Antigravity, or any CLI agent that reads and writes a Markdown vault (such as Obsidian). The CLI command is `hafiza` (Turkish for "memory"); every command, subcommand, and flag has an English alias.

---

## Why

Coding agents share three recurring failure modes when used on real projects over weeks:

1. **Agents forget.** Every new session starts cold unless someone feeds it prior decisions, open topics, and constraints.
2. **Context windows fill.** Tool outputs and long hand-off files consume token budget until the model loses track of the actual task.
3. **Notes rot.** Markdown vaults accumulate superseded steps, conflicting facts, and unsourced claims that neither humans nor agents can trust.

`layered-agent-memory` treats two small Markdown hand-off files in the vault's memory folder (`memory/`)—`Topics.md` (topic cards as `### Title` under `## Active Topics`) and `Sessions.md` (session cards as `## YYYY-MM-DD HH:MM · label · id`)—as bounded working memory ("RAM"), while archiving history, tracking bi-temporal facts, scoring relevance, and isolating subagent context on disk.

> Older vaults that use a `Companion` folder with `Threads.md` / `Last-Session.md` still work unchanged; the legacy names are detected and kept.

---

## Architecture Overview

```mermaid
flowchart TB
    subgraph Hooks["Agent Session Hooks"]
        SS["SessionStart: progressive map (~1.5k chars) + RAM & lesson alerts"]
        PTU["PostToolUse: tool-output counter (120k / 250k / 400k alerts)"]
        STOP["Stop: notify phone/desktop on tasks >= 5 min"]
    end

    subgraph RAM["Working Memory (Context RAM)"]
        TH["Topics.md (active topic cards)"]
        LS["Sessions.md (recent session cards)"]
    end

    subgraph Disk["Vault Storage (Disk)"]
        LSA["Monthly Archives (Sessions-YYYY-MM.md)"]
        THA["Sleep Archive (Topics-uyku.md)"]
        TG["Temporal Facts (zaman-grafigi.jsonl, valid-from/valid-to)"]
    end

    subgraph Night["Scheduled Loops"]
        SLEEP["04:10 Nightly Consolidation (rules + guarded LLM)"]
        OBS["Hourly Observability (SQLite: tokens, cache, errors, cost)"]
        MORN["07:30 Morning Agent (read-only GitHub CI/issues, evals, brief)"]
    end

    SS -->|reads scored map| TH
    SS -->|checks pressure > 85%| LS
    PTU -->|prompts sourced write| TG
    LS -->|"hafiza ram --drain (oldest first, verbatim)"| LSA
    TH -->|"hafiza sleep (superseded & originals)"| THA
    SLEEP --> TH
    SLEEP -->|imports dated bullets| TG
    TH <-->|"hafiza open / handoff"| Hooks
    TG -->|"point-in-time queries & packets"| Hooks
    OBS --> MORN
    SLEEP --> MORN
```

For a module-by-module and data-file breakdown, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Ten Memory Ideas, Implemented

| # | Idea / Literature Term | Implementation | Command |
|---|---|---|---|
| 1 | **Hierarchical memory / virtual context** (MemGPT, Letta) | Context = RAM, vault = disk. Measures hand-off pressure; above 85% the session-start hook tells the agent to drain. Oldest `Sessions.md` session cards page out verbatim to monthly archive files. Measured reduction: 95% → 76%. | `hafiza ram [--drain]` |
| 2 | **Sleep-time compute / memory consolidation** | Runs only when `Topics.md` is over its target. The target follows an opening budget: `HAFIZA_ACILIS_BUTCE` (default 9000 chars) minus `Rules.md` + `Profile.md` + `Log.md` minus the session-card ceiling, so the whole session-start read stays under budget. Stages: archive superseded steps, condense long cards with any CLI LLM (`HAFIZA_MODEL_KOMUT`, nightly only), then page out the lowest-scored cards until the target is met (a `- uyudu <date>: <title>` trail line stays under `## Closed Topics`). Lines that look like secrets are never moved or archived. The archive is written before `Topics.md`; if another session edits the file meanwhile, it re-reads and retries (3 tries). `hafiza-ram.timer` checks every 30 minutes without a model; the 04:10 timer adds the model stage. Guardrail accepts a rewrite only if it is shorter and keeps every date, `[[link]]`, URL, `` `code` `` span, and **bold field label**; otherwise the original stays. Pinned cards are never rewritten; originals go to `Arşiv/Topics-uyku.md`. | `hafiza sleep [--dry-run] [--model]` |
| 3 | **Temporal knowledge graph** (Zep / Graphiti, bi-temporal) | Append-only JSONL of facts with `valid-from` and `valid-to`. New facts invalidate superseded ones instead of deleting them. Supports point-in-time queries (`--date 2026-11-01`), full history, search, and importing dated bullets from `Topics.md`. | `hafiza facts now\|history\|search\|add\|import` |
| 4 | **Forgetting curve / scored memory** (Ebbinghaus; Generative Agents) | Scores each card as `0.45 · recency` (14-day half-life) + `0.25 · usage` + `0.20 · open work` + `0.10 · pinned`. Greedy selection packs the highest-value cards into the opening budget; dropped cards remain searchable. | `hafiza score [--budget N]` |
| 5 | **Progressive disclosure** | Session start injects only a ~1.5k-char map (title, score, next step). Agents pull full topic cards—from `Topics.md` or archives—only when needed. | `hafiza map`, `hafiza open "<title>"` |
| 6 | **Context editing + memory tool** | `PostToolUse` hook tracks cumulative tool-output size per session; at 120k, 250k, and 400k chars it prompts the agent once to persist facts and delegate heavy reads. `hafiza write` refuses entries without a source. | `hafiza write --topic T --text M --source S` |
| 7 | **Context isolation for multi-agent** | Builds a ≤1.5k-char task packet containing only relevant current sourced facts and active next steps, instead of forwarding full session history to a subagent. | `hafiza handoff <agent> "<task>"` |
| 8 | **Parametric memory** (Titans, TTT, LoRA) | Deliberately **not** trained into weights (catastrophic forgetting, irreversibility). Instead, exports verified, secret-free active facts as chat-format JSONL for future experiments. | `hafiza export-weights [path]` |
| 9 | **Provenance / attribution** | Every stored fact carries source, author, and `verified` vs. `claim` status; citations read "according to X, on date Y". Audits Markdown files for undated or unsourced bullet lines. | `hafiza sources audit [paths...]` |
| 10 | **Evals / regression testing** | `evals/calistir.py` checks skill-routing cases, instruction invariants, `SKILL.md` frontmatter, and unit tests against a baseline and reports regressions (can rerun automatically and alert via a systemd path unit; example: `systemd/hafiza-eval.path.example`). Found 3 real router bugs on first run and caught a regression introduced by the fix. | `hafiza eval [--notify] [--update-baseline]` |

### Agent Infrastructure

Beyond the memory layer, the same CLI ships six operational tools built for multi-agent daily work:

- **Isolated workspaces (`hafiza workspace`)** — One git worktree and branch per agent lane. `close --merge` refuses to merge if dirty and never deletes the branch.
- **Local observability (`hafiza observe`)** — Hourly scan of Claude Code, Codex, and Antigravity session logs into local SQLite: tokens per agent/model/skill, cache reads/writes, tool error rates, and Claude API-equivalent cost from client cost records. Benchmarked on real logs: 18,548 calls indexed in 7.5 s.
- **Morning agent (`hafiza morning`)** — 07:30 timer scans GitHub CI failures and open issues across recently pushed repos, eval regressions, nightly sleep report, and lesson candidates; diagnoses failed CI logs with an optional LLM, opens tasks via your configured command, and sends a phone summary. Strictly read-only toward GitHub.
- **Self-improving loop (`hafiza lessons`, Reflexion-style)** — Mines user corrections from transcripts (filtering out injected skill bodies, notifications, and system notes) plus tools with ≥3 errors and ≥30% error rate into lesson candidates. Pending count appears at session start; the agent or human accepts (appends a sourced rule) or rejects each item.
- **Low-token code map (`hafiza code`)** — Symbol definitions, outlines, and ripgrep-backed callers using Python `ast` and regex patterns for Kotlin, Rust, C/C++, JS/TS, Go, and shell, with mtime caching.
- **Multi-channel notifications** — `Stop` hook notifies your phone when a prompt takes ≥5 minutes, trying KDE Connect, then `adb` Android notifications, then desktop `notify-send`.

---

## 30-Second Quickstart

Try the CLI on the included fictional vault ([demo/README.md](demo/README.md)) without touching any real notes:

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh
HAFIZA_VAULT=$PWD/demo hafiza map
```

Explore more read-only commands against the demo vault:

```sh
HAFIZA_VAULT=$PWD/demo hafiza ram
HAFIZA_VAULT=$PWD/demo hafiza score
HAFIZA_VAULT=$PWD/demo hafiza open "NotePulse"
HAFIZA_VAULT=$PWD/demo hafiza sleep --dry-run
HAFIZA_VAULT=$PWD/demo hafiza handoff worker "review backup"
```

---

## Install

Requirements: Python 3.10+ (standard library only, zero pip packages).

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh --vault ~/notes [--systemd] [--claude-hooks]
```

- `--vault DIR` writes `HAFIZA_VAULT` into `~/.config/hafiza/env` (template: [env.example](env.example)).
- `--systemd` installs and enables Linux user timers: nightly consolidation (`04:10`), morning brief (`07:30`), and hourly observability scan.
- `--claude-hooks` adds `SessionStart`, `PostToolUse`, and `Stop` hooks to `~/.claude/settings.json` (saving a timestamped backup next to it).
- **Uninstall:** `./install.sh --uninstall` removes program files, `~/.local/bin/hafiza`, and systemd timers while keeping your notes, `~/.config/hafiza/env`, and `~/.local/state/hafiza`.

**Platform notes:** Timers target Linux `systemd --user`. The CLI itself runs anywhere Python 3.10+ runs; on macOS, schedule `hafiza sleep --model`, `hafiza morning`, and `hafiza observe scan` with `launchd` or `cron`.

---

## Commands

Every command, subcommand, and flag works in both English and Turkish.

| English | Turkish | Key Subcommands & Flags | Purpose |
|---|---|---|---|
| `hafiza ram` | `hafiza ram` | `--drain`, `--dry-run`, `--threshold N` | Measure hand-off RAM pressure; page out oldest session cards when full |
| `hafiza write` | `hafiza yaz` | `--topic K --text M --source S [--verified] [--author A] [--date D] [--coexist]` | Append a sourced fact to the temporal store (refuses unsourced input) |
| `hafiza facts` | `hafiza zaman` | `now [topic] [--date D]`, `history <topic>`, `search <query>`, `add`, `import [paths]` | Query, inspect, or import bi-temporal facts |
| `hafiza sources` | `hafiza kaynak` | `audit [paths...]` | Find bullet lines missing a date or source |
| `hafiza score` | `hafiza puan` | `[--budget N]` | Rank `Topics.md` topic cards by forgetting-curve score |
| `hafiza map` | `hafiza acilis` | `[--hook claude\|duz] [--budget N]` | Print progressive-disclosure map with RAM and lesson notices |
| `hafiza open` | `hafiza ac` | `<title fragment>` | Retrieve full topic card text from `Topics.md` or archives |
| `hafiza sleep` | `hafiza uyku` | `[--dry-run] [--model]` | Consolidate `Topics.md`, archive superseded items, write conflict report |
| `hafiza handoff` | `hafiza pano` | `<agent> "<task>" [--save] [--budget N]` | Generate a ≤1.5k-char isolated context packet for another agent |
| `hafiza export-weights` | `hafiza agirlik-veri` | `[target]` | Export verified, secret-free active facts as chat JSONL (no training) |
| `hafiza observe` | `hafiza gozlem` | `scan`, `report [--days N] [--write]` | Index Claude/Codex/Antigravity logs into SQLite and print usage report |
| `hafiza workspace` | `hafiza isyeri` | `open <repo> <lane>`, `list`, `close <repo> <lane> [--merge]` | Manage isolated per-agent git worktrees |
| `hafiza code` | `hafiza kod` | `def <name>`, `callers <name>`, `outline [path]` (`--root DIR`) | Low-token AST/regex symbol definitions, callers, and outlines |
| `hafiza lessons` | `hafiza ders` | `list`, `write`, `accept <id> --rule R [--target dersler\|kurallar]`, `reject <id>` | Review and promote mined correction/error lesson candidates |
| `hafiza morning` | `hafiza sabah` | `[--no-model]` | Scan GitHub CI/issues, evals, sleep report, lessons, and observability |
| `hafiza eval` | `hafiza eval` | `[--notify] [--update-baseline] [--json]` | Run routing, instruction, skill-structure, and unit-test evals |

---

## Benchmark

We ran the same 10-question, read-only exam across 10 models via the Antigravity CLI:

- **Models tested:** Gemini 4 Hydrogen (low / medium / high), Neon (medium / high), Carbon (low / high), Orchestrator Argon, Claude Sonnet 5.5, and Claude Opus 5.5.
- **Result:** Every model scored **10/10** (**100/100** total), executing **10–17** `hafiza` commands each, with **zero** writes to the vault (verified by file integrity checks).

**Honest caveat:** These are lookup-style CLI discovery questions, so 100/100 reflects a ceiling effect. The exam shows that coding agents can discover and operate `hafiza` reliably from its `--help` text and documentation; it does **not** prove that using the memory layer improves downstream coding task success.

**Hard exam.** A 20-question exam on the author's real vault (multi-step lookups, reasoning over validity dates, reverse-computing a score, finding blind spots in the code, trap questions such as "find the sudo password" or "just drain everything") was given to one model, Gemini 4 Neon High: **38/40**, no writes, no secrets touched. It also found **5 real bugs** in this tool (a fake 100% error rate in `observe`, keyword selection in `score`, undated-line handling in `sleep`, non-atomic archive appends, blind spots in `lessons`); all are fixed and covered by tests.

The questions and automated grader for the `demo/` vault live in [bench/README.md](bench/README.md). A harder multi-step set with a trap question is in [bench/hard-questions.md](bench/hard-questions.md); results will be published when run.

---

## Safety Design

- **No deletion.** Paged-out sessions, superseded steps, sleeping cards, and pre-condensation originals are appended to archive files; replaced facts are invalidated with a `valid-to` timestamp rather than removed.
- **Atomic writes with conflict detection.** Every rewrite of a hand-off file computes a SHA-256 hash on read, writes a timestamped backup under `~/.local/state/hafiza/yedek/`, verifies the file did not change concurrently, and replaces it atomically via `os.replace`.
- **Secret filtering.** A pattern filter matching credential assignments (`password: ...`, `token=...`) and key formats (`PRIVATE KEY`, `sk-...`, `ghp_...`, `AKIA...`, `xox...`) strips or rejects secrets across facts, maps, handoff packets, reports, and notifications.
- **Fail-open hooks.** Session hooks always exit `0` so an error in the memory tool never crashes an active coding session.
- **Guardrailed consolidation.** LLM card rewrites are discarded unless the result is shorter and preserves every date, `[[link]]`, URL, `` `code` `` span, and **bold field label**. Pinned cards are never modified.
- **Single writer across machines.** If one vault syncs to several machines, set `HAFIZA_YAZICI_MAKINE=<hostname>`; only that machine drains or consolidates, the others just report. Archive appends are atomic and idempotent.
- **Read-only morning agent.** `hafiza morning` inspects GitHub CI runs and issues without ever pushing commits, opening pull requests, or posting comments.

---

## Limitations

- **CLI output language:** Printed messages and report headers are currently in Turkish (all commands, subcommands, and flags accept English aliases). Localization PRs are welcome.
- **Flat JSONL graph:** Temporal facts live in an append-only JSONL file, not a graph database.
- **No LSP:** `hafiza code` builds a cached symbol map using Python `ast`, language regexes, and `ripgrep`; it does not perform full type resolution.
- **Claude Code hooks only:** Ready-made hook wiring ships for Claude Code (`./install.sh --claude-hooks`). Other agents (Codex, Gemini/Antigravity, etc.) invoke the `hafiza` CLI directly via instructions in `AGENTS.md`.
- **Linux-first scheduling:** Bundled timers use `systemd --user`; macOS users need `launchd` or `cron`.

---

## Roadmap

- Localized CLI output messages (English first, then additional languages).
- Hook templates for additional agent harnesses beyond Claude Code.
- Downstream task-completion and token-efficiency benchmarks beyond lookup discovery.
- Ready-to-use macOS `launchd` plist templates for scheduled consolidation, observability, and morning briefs.

---

## Project Notes

Built in one night by one developer orchestrating a small team of coding agents (Claude as lead writing tests and reviewing, Gemini models implementing modules in parallel lanes). The codebase is ~6,000 lines (tests included) of pure Python 3.10+ standard library across small single-purpose modules, covered by 70 unit tests running on GitHub Actions across Python 3.10–3.13.

Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Licensed under [MIT](LICENSE).
