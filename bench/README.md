# Benchmark

A 10-question, read-only CLI discovery benchmark against the fictional `demo/` vault.

## How to Run

1. Create a logs directory and an isolated state directory (so local state and transcripts do not interfere with the clean demo environment):

```sh
mkdir -p bench/logs
export HAFIZA_VAULT=demo
export HAFIZA_COMPANION=Companion
export HAFIZA_DURUM=/tmp/hafiza-bench-state
```

2. Run your agent CLI in non-interactive mode with `bench/questions.md` and save each run as `bench/logs/<model>.log`. Examples:

```sh
# Antigravity CLI
agy --print-timeout 300s --model gemini-4-hydrogen-medium -p "$(cat bench/questions.md)" > bench/logs/hydrogen-medium.log

# Claude Code
claude -p "$(cat bench/questions.md)" > bench/logs/claude-sonnet.log

# Codex CLI
codex exec "$(cat bench/questions.md)" > bench/logs/codex.log
```

> Tip: If your local machine has real session files under `~/.claude/projects`, run in an isolated `HOME` (e.g. `HOME=/tmp/hafiza-bench-home`) so Question 7 reflects a clean demo environment (`0` pending lesson candidates). Check `git status` before and after to verify the exam remained read-only.

3. Grade all `.log` files in the directory:

```sh
python3 bench/grade.py bench/logs
```

## Baseline Results and Ceiling-Effect Caveat

On the author's original vault, the same 10-question read-only exam was run across 10 models via the Antigravity CLI:

- **Models tested:** Gemini 4 Hydrogen (low / medium / high), Neon (medium / high), Carbon (low / high), Orchestrator Argon, Claude Sonnet 5.5, and Claude Opus 5.5.
- **Result:** All 10 models scored **10/10** (**100/100** total), using **10–17** `hafiza` commands each, with **zero** vault writes (verified via file integrity checks).

**Caveat (ceiling effect):** These are lookup-style CLI discovery questions, so 100/100 demonstrates a clear ceiling effect. The benchmark shows that coding agents can discover and use `hafiza` from its `--help` output and documentation; it does **not** prove that using the memory layer improves downstream coding task success.
