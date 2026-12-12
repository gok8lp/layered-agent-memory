<p align="center">
  <a href="../../README.md">English</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.pt-BR.md">Português</a> ·
  <a href="README.ru.md">Русский</a> ·
  <strong>简体中文</strong> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.ar.md">العربية</a> ·
  <a href="README.hi.md">हिन्दी</a>
</p>

# layered-agent-memory

[![Tests](https://github.com/gok8lp/layered-agent-memory/actions/workflows/test.yml/badge.svg)](https://github.com/gok8lp/layered-agent-memory/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](../../LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](../ARCHITECTURE.md)

基于纯 Markdown 文件构建的本地、零依赖 CLI 编程智能体记忆与基础设施层。

适用于 Claude Code、Codex、Gemini/Antigravity，以及任何能读写 Markdown 知识库（如 Obsidian）的 CLI 智能体。CLI 命令名为 `hafiza`（土耳其语，意为“记忆”）；所有命令、子命令和标志均提供英文别名。

---

## 为什么需要它

在实际项目中连续使用数周后，编程智能体通常会反复遇到三种失效模式：

1. **智能体失忆。** 每次新会话都是冷启动，除非有人手动把之前的决策、未竟事项和约束条件重新喂给它。
2. **上下文窗口爆满。** 工具输出和冗长的交接文件不断吞噬 token 预算，最终导致模型偏离真正的任务。
3. **笔记腐化。** Markdown 知识库里会越积越多已被取代的步骤、相互矛盾的事实以及缺乏出处的断言，人和智能体都无从信任。

`layered-agent-memory` 将两个精简的 Markdown 交接文件——`Threads.md`（在 `## Active Threads` 下以 `### Title` 卡片记录活跃议题）和 `Last-Session.md`（以 `## YYYY-MM-DD HH:MM · label · id` 记录会话卡片）——视作容量受控的工作记忆（“RAM”），同时在磁盘上完成历史归档、双时态事实追踪、相关性评分以及子智能体上下文隔离。

---

## 架构概览

```mermaid
flowchart TB
    subgraph Hooks["Agent Session Hooks"]
        SS["SessionStart: progressive map (~1.5k chars) + RAM & lesson alerts"]
        PTU["PostToolUse: tool-output counter (120k / 250k / 400k alerts)"]
        STOP["Stop: notify phone/desktop on tasks >= 5 min"]
    end

    subgraph RAM["Working Memory (Context RAM)"]
        TH["Threads.md (active ### cards)"]
        LS["Last-Session.md (recent session cards)"]
    end

    subgraph Disk["Vault Storage (Disk)"]
        LSA["Monthly Archives (Last-Session-YYYY-MM.md)"]
        THA["Sleep Archive (Threads-uyku.md)"]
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

关于各模块和数据文件的详细说明，请参阅 [docs/ARCHITECTURE.md](../ARCHITECTURE.md)。

---

## 已落地的十大记忆理念

| # | 理念 / 文献术语 | 实现方式 | 命令 |
|---|---|---|---|
| 1 | **分层记忆 / 虚拟上下文**（MemGPT、Letta） | 上下文 = RAM，知识库 = 磁盘。实时衡量交接文件压力；超过 85% 时，`SessionStart` 钩子会提醒智能体执行清理。最旧的 `Last-Session.md` 卡片会原样换出至按月归档文件。实测占用率从 95% 降至 76%。 | `hafiza ram [--drain]` |
| 2 | **睡眠期计算 / 记忆巩固** | 04:10 定时任务会归档已过时的步骤，并调用任意 CLI LLM（`HAFIZA_MODEL_KOMUT`）精简过长卡片。护栏机制仅在改写结果更短且完整保留所有日期、`[[link]]`、URL、`` `code` `` 片段和**粗体字段标签**时才接受改写，否则保留原文。置顶卡片永不改写；原文归档至 `Arşiv/Threads-uyku.md`。 | `hafiza sleep [--dry-run] [--model]` |
| 3 | **时序知识图谱**（Zep / Graphiti，双时态） | 采用仅追加的 JSONL 存储带 `valid-from` 和 `valid-to` 的事实。新事实会使被取代的旧事实失效而非直接删除。支持按时间点查询（`--date 2026-11-01`）、查看完整历史、检索以及从 `Threads.md` 导入带日期的条目。 | `hafiza facts now\|history\|search\|add\|import` |
| 4 | **遗忘曲线 / 评分记忆**（艾宾浩斯；Generative Agents） | 按公式 `0.45 · recency`（14 天半衰期）+ `0.25 · usage` + `0.20 · open work` + `0.10 · pinned` 为每张卡片打分。贪心算法将高价值卡片装入开场预算，未入选卡片依然可被检索。 | `hafiza score [--budget N]` |
| 5 | **渐进式披露** | 会话启动时仅注入约 1.5k 字符的摘要地图（标题、评分、下一步）。智能体仅在需要时从 `Threads.md` 或归档中按需拉取完整卡片。 | `hafiza map`, `hafiza open "<title>"` |
| 6 | **上下文编辑 + 记忆工具** | `PostToolUse` 钩子统计单次会话的累计工具输出量；分别在 120k、250k 和 400k 字符时触发一次提醒，提示智能体将事实持久化并将重度读取委派出去。`hafiza write` 拒绝没有出处的写入。 | `hafiza write --topic T --text M --source S` |
| 7 | **多智能体上下文隔离** | 生成一份 ≤1.5k 字符的任务数据包，仅包含与当前任务相关的有效带出处事实和活跃下一步，而非将完整会话历史转发给子智能体。 | `hafiza handoff <agent> "<task>"` |
| 8 | **参数化记忆**（Titans、TTT、LoRA） | 有意**不**将记忆训练进模型权重（避免灾难性遗忘与不可逆问题）。取而代之，将已验证且不含密钥的活跃事实导出为对话格式 JSONL，供后续实验使用。 | `hafiza export-weights [path]` |
| 9 | **溯源 / 归因** | 每条存储的事实均携带出处、作者以及 `verified` 或 `claim` 状态；引用格式为“据 X 于日期 Y”。支持审计 Markdown 文件中缺失日期或出处的列表项。 | `hafiza sources audit [paths...]` |
| 10 | **评测 / 回归测试** | `evals/calistir.py` 对照基线检查技能路由用例、指令不变量、`SKILL.md` frontmatter 和单元测试，并报告回归（可通过 systemd path 单元触发桌面告警）。首次运行即发现了 3 个真实路由 bug，并捕获了修复过程中引入的一次回归。 | `hafiza eval [--notify] [--update-baseline]` |

### 智能体基础设施

除记忆层之外，同一套 CLI 还内置了六项面向多智能体日常协作的运维工具：

- **隔离工作区（`hafiza workspace`）** — 为每条智能体通道分配独立的 git worktree 与分支。`close --merge` 在工作区存在未提交改动时拒绝合并，且绝不删除分支。
- **本地可观测性（`hafiza observe`）** — 每小时扫描 Claude Code、Codex 和 Antigravity 的会话日志并写入本地 SQLite：按智能体/模型/技能统计 token 用量、缓存读写、工具错误率，以及根据客户端费用记录换算的 Claude API 等效成本。真实日志基准测试：7.5 秒索引 18,548 次调用。
- **晨间智能体（`hafiza morning`）** — 07:30 定时扫描近期推送仓库的 GitHub CI 失败与未关闭 issue、评测回归、夜间睡眠报告以及经验教训候选；可选调用 LLM 诊断失败的 CI 日志，通过自定义命令创建任务，并向手机发送摘要。对 GitHub 严格保持只读。
- **自改进闭环（`hafiza lessons`，Reflexion 风格）** — 从会话记录中挖掘用户纠正（自动过滤注入的技能正文、通知和系统提示），并结合出错 ≥3 次且错误率 ≥30% 的工具，提炼经验教训候选。待处理数量会在会话启动时提示；智能体或人工可逐条接受（追加带出处的规则）或拒绝。
- **低 Token 代码地图（`hafiza code`）** — 借助 Python `ast`、面向 Kotlin、Rust、C/C++、JS/TS、Go 和 shell 的正则模式以及 ripgrep，提取符号定义、大纲和调用方，并支持基于 mtime 的缓存。
- **多渠道通知** — 当单次提示耗时 ≥5 分钟时，`Stop` 钩子会依次尝试 KDE Connect、`adb` Android 通知和桌面 `notify-send` 向你推送提醒。

---

## 30 秒快速上手

使用自带的虚构示例知识库（[demo/README.md](../../demo/README.md)）体验 CLI，完全不会触碰你的真实笔记：

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza map
```

继续在示例知识库上尝试更多只读命令：

```sh
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza ram
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza score
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza open "NotePulse"
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza sleep --dry-run
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza handoff worker "review backup"
```

---

## 安装

环境要求：Python 3.10+（仅依赖标准库，零 pip 第三方包）。

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh --vault ~/notes [--systemd] [--claude-hooks]
```

- `--vault DIR` 将 `HAFIZA_VAULT` 写入 `~/.config/hafiza/env`（配置模板见 [env.example](../../env.example)）。
- `--systemd` 安装并启用 Linux 用户级定时器：夜间记忆巩固（`04:10`）、晨间简报（`07:30`）以及每小时可观测性扫描。
- `--claude-hooks` 向 `~/.claude/settings.json` 添加 `SessionStart`、`PostToolUse` 和 `Stop` 钩子（并在同目录保留带时间戳的备份）。
- **卸载：** `./install.sh --uninstall` 会移除程序文件、`~/.local/bin/hafiza` 和 systemd 定时器，同时完整保留你的笔记、`~/.config/hafiza/env` 和 `~/.local/state/hafiza`。

**平台说明：** 内置定时器面向 Linux `systemd --user`。CLI 本身可在任何支持 Python 3.10+ 的平台上运行；macOS 用户可通过 `launchd` 或 `cron` 定时调度 `hafiza sleep --model`、`hafiza morning` 和 `hafiza observe scan`。

---

## 命令一览

所有命令、子命令和标志均同时支持英文与土耳其语。

| 英文 | 土耳其语 | 主要子命令与标志 | 用途 |
|---|---|---|---|
| `hafiza ram` | `hafiza ram` | `--drain`, `--dry-run`, `--threshold N` | 测量交接 RAM 压力；满载时将最旧的会话卡片换出归档 |
| `hafiza write` | `hafiza yaz` | `--topic K --text M --source S [--verified] [--author A] [--date D] [--coexist]` | 向时序存储追加带出处的事实（拒绝无出处输入） |
| `hafiza facts` | `hafiza zaman` | `now [topic] [--date D]`, `history <topic>`, `search <query>`, `add`, `import [paths]` | 查询、检视或导入双时态事实 |
| `hafiza sources` | `hafiza kaynak` | `audit [paths...]` | 查找缺失日期或出处的列表项 |
| `hafiza score` | `hafiza puan` | `[--budget N]` | 按遗忘曲线评分为 `Threads.md` 卡片排序 |
| `hafiza map` | `hafiza acilis` | `[--hook claude\|duz] [--budget N]` | 输出渐进式披露地图及 RAM 与经验教训提醒 |
| `hafiza open` | `hafiza ac` | `<title fragment>` | 从 `Threads.md` 或归档中调取完整卡片内容 |
| `hafiza sleep` | `hafiza uyku` | `[--dry-run] [--model]` | 巩固整理 `Threads.md`，归档已过时条目并生成冲突报告 |
| `hafiza handoff` | `hafiza pano` | `<agent> "<task>" [--save] [--budget N]` | 为其他智能体生成 ≤1.5k 字符的隔离上下文数据包 |
| `hafiza export-weights` | `hafiza agirlik-veri` | `[target]` | 将已验证且不含密钥的活跃事实导出为对话 JSONL（不执行训练） |
| `hafiza observe` | `hafiza gozlem` | `scan`, `report [--days N] [--write]` | 将 Claude/Codex/Antigravity 日志索引至 SQLite 并输出用量报告 |
| `hafiza workspace` | `hafiza isyeri` | `open <repo> <lane>`, `list`, `close <repo> <lane> [--merge]` | 管理按智能体隔离的 git worktree |
| `hafiza code` | `hafiza kod` | `def <name>`, `callers <name>`, `outline [path]` (`--root DIR`) | 基于 AST/正则的低 token 符号定义、调用方与代码大纲查询 |
| `hafiza lessons` | `hafiza ders` | `list`, `write`, `accept <id> --rule R [--target dersler\|kurallar]`, `reject <id>` | 审核并提升从纠正和错误中挖掘出的经验教训候选 |
| `hafiza morning` | `hafiza sabah` | `[--no-model]` | 扫描 GitHub CI/issue、评测结果、睡眠报告、经验教训与可观测性数据 |
| `hafiza eval` | `hafiza eval` | `[--notify] [--update-baseline] [--json]` | 运行路由、指令、技能结构与单元测试评测 |

---

## 基准测试

我们通过 Antigravity CLI 在 10 个模型上运行了同一套 10 道只读测试题：

- **参测模型：** Gemini 4 Hydrogen（low / medium / high）、Neon（medium / high）、Carbon（low / high）、Orchestrator Argon、Claude Sonnet 5.5 以及 Claude Opus 5.5。
- **测试结果：** 所有模型均取得 **10/10**（总计 **100/100**），每个模型执行了 **10–17** 条 `hafiza` 命令，且对知识库实现了**零**写入（已通过文件完整性校验）。

**坦诚说明：** 这些题目属于查询型 CLI 探索测试，因此 100/100 存在明显的天花板效应。该测试证明编程智能体能够依据 `--help` 文本和文档可靠地发现并操作 `hafiza`，但并**不能**证明使用该记忆层就能提升下游编程任务的完成率。

针对 `demo/` 知识库的测试题和自动评分器位于 [bench/README.md](../../bench/README.md)。包含陷阱题的进阶多步测试集位于 [bench/hard-questions.md](../../bench/hard-questions.md)，运行后将公布结果。

---

## 安全设计

- **永不删除。** 换出的会话、已被取代的步骤、休眠卡片以及精简前的原文均以追加方式写入归档文件；被替换的事实通过标记 `valid-to` 时间戳使其失效，而不会被移除。
- **带冲突检测的原子写入。** 每次改写交接文件时，都会在读取时计算 SHA-256 哈希，在 `~/.local/state/hafiza/yedek/` 下保存带时间戳的备份，校验文件未被并发修改，最后通过 `os.replace` 原子替换。
- **密钥过滤。** 内置模式过滤器可匹配凭据赋值（`password: ...`、`token=...`）和常见密钥格式（`PRIVATE KEY`、`sk-...`、`ghp_...`、`AKIA...`、`xox...`），在事实、地图、交接数据包、报告和通知中自动剥离或拒绝敏感信息。
- **故障开放（Fail-open）钩子。** 会话钩子始终以退出码 `0` 结束，确保记忆工具的异常绝不会中断正在进行的编程会话。
- **带护栏的记忆巩固。** LLM 对卡片的改写只有在结果更短且完整保留所有日期、`[[link]]`、URL、`` `code` `` 片段和**粗体字段标签**时才会被采纳，否则直接丢弃。置顶卡片永不被修改。
- **只读晨间智能体。** `hafiza morning` 仅检查 GitHub CI 运行记录和 issue，绝不推送提交、创建 Pull Request 或发表评论。

---

## 局限性

- **CLI 输出语言：** 当前打印的消息与报告标题为土耳其语（所有命令、子命令和标志均支持英文别名）。欢迎提交本地化 PR。
- **扁平 JSONL 图谱：** 时序事实存储在仅追加的 JSONL 文件中，而非图数据库。
- **无 LSP：** `hafiza code` 使用 Python `ast`、语言正则和 `ripgrep` 构建缓存符号地图，不执行完整的类型解析。
- **仅内置 Claude Code 钩子：** 开箱即用的钩子集成目前仅针对 Claude Code（`./install.sh --claude-hooks`）。其他智能体（Codex、Gemini/Antigravity 等）通过 `AGENTS.md` 中的指令直接调用 `hafiza` CLI。
- **Linux 优先的定时调度：** 自带定时器基于 `systemd --user`；macOS 用户需使用 `launchd` 或 `cron`。

---

## 路线图

- CLI 输出消息本地化（优先支持英文，随后扩展更多语言）。
- 为 Claude Code 之外的更多智能体框架提供钩子模板。
- 超越查询探索测试，构建面向下游任务完成率与 token 效率的基准评测。
- 提供开箱即用的 macOS `launchd` plist 模板，覆盖定时记忆巩固、可观测性与晨间简报。

---

## 项目说明

由一名开发者在一夜之间通过编排一支小型编程智能体团队构建完成（Claude 担任主控负责编写测试与代码审查，Gemini 系列模型在并行通道中实现各模块）。整个代码库包含约 6,000 行（含测试）纯 Python 3.10+ 标准库代码，拆分为职责单一的小型模块，并由 70 个单元测试覆盖，通过 GitHub Actions 在 Python 3.10–3.13 上持续验证。

欢迎参与贡献——请参阅 [CONTRIBUTING.md](../../CONTRIBUTING.md) 和 [docs/ARCHITECTURE.md](../ARCHITECTURE.md)。本项目采用 [MIT](../../LICENSE) 许可证开源。
