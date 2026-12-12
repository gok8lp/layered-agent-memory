<p align="center">
  <a href="../../README.md">English</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.pt-BR.md">Português</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <strong>日本語</strong> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.ar.md">العربية</a> ·
  <a href="README.hi.md">हिन्दी</a>
</p>

# layered-agent-memory

[![Tests](https://github.com/gok8lp/layered-agent-memory/actions/workflows/test.yml/badge.svg)](https://github.com/gok8lp/layered-agent-memory/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](../../LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](../ARCHITECTURE.md)

プレーンな Markdown ファイルを基盤とする、ローカル動作・依存関係ゼロの CLI コーディングエージェント向けメモリおよびインフラ基盤です。

Claude Code、Codex、Gemini/Antigravity のほか、Obsidian などの Markdown Vault を読み書きできるあらゆる CLI エージェントで利用できます。CLI コマンド名は `hafiza`（トルコ語で「記憶」の意）ですが、すべてのコマンド・サブコマンド・フラグに英語エイリアスが用意されています。

---

## なぜ必要か

実プロジェクトでコーディングエージェントを何週間も使い続けると、共通して次の 3 つの問題に直面します。

1. **エージェントが忘れる。** 過去の意思決定・進行中のスレッド・制約条件を毎回与え直さない限り、新しいセッションは常に白紙から始まります。
2. **コンテキストウィンドウが溢れる。** ツール出力や肥大化した引き継ぎファイルがトークン予算を圧迫し、やがてモデルが本来のタスクを見失います。
3. **ノートが陳腐化する。** すでに置き換わった手順、矛盾する事実、出典不明の記述が Markdown Vault に蓄積し、人間にもエージェントにも信頼できなくなります。

`layered-agent-memory` は、2 つの小さな引き継ぎ用 Markdown ファイル——`Threads.md`（`## Active Threads` 配下に `### Title` カードとして進行中のトピックを管理）と `Last-Session.md`（`## YYYY-MM-DD HH:MM · label · id` 形式のセッションカード）——を容量制限付きのワーキングメモリ（「RAM」）として扱い、履歴のアーカイブ、バイテンポラル（二時制）な事実の追跡、関連度スコアリング、サブエージェント向けのコンテキスト分離をディスク側で担います。

---

## アーキテクチャ概要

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

各モジュールやデータファイルの詳細については、[docs/ARCHITECTURE.md](../ARCHITECTURE.md) を参照してください。

---

## 実装された 10 のメモリアイデア

| # | アイデア / 文献用語 | 実装内容 | コマンド |
|---|---|---|---|
| 1 | **階層型メモリ / 仮想コンテキスト**（MemGPT、Letta） | コンテキスト＝RAM、Vault＝ディスクとして扱います。引き継ぎファイルの圧迫度を計測し、85% を超えるとセッション開始フックがエージェントに退避を促します。古い `Last-Session.md` カードは原文のまま月次アーカイブへページアウトされます。実測での削減効果：95% → 76%。 | `hafiza ram [--drain]` |
| 2 | **スリープ時計算 / メモリ統合** | 04:10 のタイマーが、置き換わった手順をアーカイブし、任意の CLI LLM（`HAFIZA_MODEL_KOMUT`）で長いカードを要約します。ガードレールにより、元の文章より短く、かつすべての日付・`[[link]]`・URL・`` `code` `` スパン・**太字のフィールドラベル**を保持している場合のみ書き換えを採用します。ピン留めカードは一切書き換えられず、原文は `Arşiv/Threads-uyku.md` に保存されます。 | `hafiza sleep [--dry-run] [--model]` |
| 3 | **時系列ナレッジグラフ**（Zep / Graphiti、バイテンポラル） | `valid-from` と `valid-to` を持つ追記専用の JSONL 形式で事実を管理します。新しい事実は古い事実を削除せず無効化します。特定時点クエリ（`--date 2026-11-01`）、全履歴参照、検索、`Threads.md` からの日付付き箇条書きの取り込みに対応しています。 | `hafiza facts now\|history\|search\|add\|import` |
| 4 | **忘却曲線 / スコア付きメモリ**（エビングハウス、Generative Agents） | 各カードを `0.45 · recency`（半減期 14 日）+ `0.25 · usage` + `0.20 · open work` + `0.10 · pinned` で採点します。貪欲法により価値の高いカードから順に開始時の予算枠へ詰め込み、選外となったカードも検索可能なまま残ります。 | `hafiza score [--budget N]` |
| 5 | **段階的開示（Progressive disclosure）** | セッション開始時に注入するのは約 1.5k 文字のマップ（タイトル・スコア・次のステップ）のみです。エージェントは必要なときにだけ `Threads.md` やアーカイブからカード全文を取得します。 | `hafiza map`, `hafiza open "<title>"` |
| 6 | **コンテキスト編集 + メモリツール** | `PostToolUse` フックがセッションごとの累計ツール出力文字数を計測し、120k・250k・400k 文字の節目でそれぞれ一度だけ、事実の永続化と重い読み込みの委譲をエージェントに促します。`hafiza write` は出典のない書き込みを拒否します。 | `hafiza write --topic T --text M --source S` |
| 7 | **マルチエージェント向けコンテキスト分離** | セッション履歴全体をサブエージェントへ渡す代わりに、関連する最新の出典付き事実と進行中の次ステップだけを抽出した 1.5k 文字以下のタスクパケットを生成します。 | `hafiza handoff <agent> "<task>"` |
| 8 | **パラメトリックメモリ**（Titans、TTT、LoRA） | 破滅的忘却や不可逆性を避けるため、あえてモデルの重みへの学習は**行いません**。代わりに、検証済みかつシークレットを含まない有効な事実を、将来の実験向けにチャット形式の JSONL としてエクスポートします。 | `hafiza export-weights [path]` |
| 9 | **来歴管理 / 出典明記（Provenance）** | 保存されるすべての事実に出典・作成者・`verified` / `claim` のステータスを付与し、「X によると、Y 時点で」という形式で引用できます。Markdown ファイル内の日付・出典が欠落した箇条書きを監査する機能も備えています。 | `hafiza sources audit [paths...]` |
| 10 | **評価 / リグレッションテスト** | `evals/calistir.py` がスキルルーティングケース、指示の不変条件、`SKILL.md` のフロントマター、ユニットテストをベースラインと比較し、リグレッションを報告します（systemd の path ユニットによるデスクトップ通知にも対応）。初回実行で実際のルーターバグを 3 件検出し、その修正で入ったリグレッションも捕捉しました。 | `hafiza eval [--notify] [--update-baseline]` |

### エージェントインフラ機能

メモリ層に加え、マルチエージェントの日常運用に向けた 6 つの運用ツールが同じ CLI に同梱されています。

- **分離ワークスペース（`hafiza workspace`）** — エージェントのレーンごとに専用の git worktree とブランチを割り当てます。`close --merge` は未コミットの変更がある状態でのマージを拒否し、ブランチを削除することもありません。
- **ローカル可観測性（`hafiza observe`）** — Claude Code・Codex・Antigravity のセッションログを毎時スキャンし、ローカルの SQLite に集計します。エージェント／モデル／スキル別のトークン数、キャッシュの読み書き、ツールエラー率、クライアントのコスト記録に基づく Claude API 換算コストを可視化します。実ログでのベンチマークでは、18,548 件の呼び出しを 7.5 秒でインデックス化しました。
- **モーニングエージェント（`hafiza morning`）** — 07:30 のタイマーで、最近プッシュされたリポジトリの GitHub CI 失敗やオープンな Issue、評価リグレッション、夜間スリープ統合レポート、教訓候補を横断スキャンします。任意の LLM で失敗した CI ログを診断し、設定済みコマンドでタスクを起票してスマートフォンへサマリーを送信します。GitHub に対しては厳密に読み取り専用です。
- **自己改善ループ（`hafiza lessons`、Reflexion スタイル）** — トランスクリプトからユーザーによる修正指示を抽出し（注入されたスキル本文・通知・システムメモは除外）、エラー回数 3 回以上かつエラー率 30% 以上のツール情報と合わせて教訓候補を生成します。未処理件数はセッション開始時に表示され、エージェントまたは人間が承認（出典付きルールとして追記）または却下できます。
- **低トークンコードマップ（`hafiza code`）** — Python の `ast`、Kotlin・Rust・C/C++・JS/TS・Go・シェル向けの正規表現パターン、および ripgrep を組み合わせ、mtime キャッシュ付きでシンボル定義・アウトライン・呼び出し元を取得します。
- **マルチチャネル通知** — プロンプトの実行時間が 5 分以上かかった場合、`Stop` フックが KDE Connect → `adb` 経由の Android 通知 → デスクトップの `notify-send` の順で通知を試みます。

---

## 30 秒クイックスタート

同梱されている架空のデモ用 Vault（[demo/README.md](../../demo/README.md)）を使えば、手元の実ノートに一切触れずに CLI を試せます。

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza map
```

デモ Vault に対して、ほかの読み取り専用コマンドも試してみてください。

```sh
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza ram
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza score
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza open "NotePulse"
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza sleep --dry-run
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza handoff worker "review backup"
```

---

## インストール

要件：Python 3.10 以上（標準ライブラリのみ、pip パッケージ不要）。

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh --vault ~/notes [--systemd] [--claude-hooks]
```

- `--vault DIR`：`~/.config/hafiza/env` に `HAFIZA_VAULT` を書き込みます（テンプレート：[env.example](../../env.example)）。
- `--systemd`：Linux ユーザータイマー（`04:10` の夜間統合、`07:30` のモーニングブリーフ、毎時の可観測性スキャン）をインストールして有効化します。
- `--claude-hooks`：`~/.claude/settings.json` に `SessionStart`、`PostToolUse`、`Stop` の各フックを追加します（同ディレクトリにタイムスタンプ付きバックアップを保存）。
- **アンインストール：** `./install.sh --uninstall` はプログラムファイル、`~/.local/bin/hafiza`、systemd タイマーを削除しますが、ノート本体・`~/.config/hafiza/env`・`~/.local/state/hafiza` はそのまま残します。

**プラットフォームに関する注意：** 同梱のタイマーは Linux の `systemd --user` 向けです。CLI 自体は Python 3.10+ が動作するあらゆる環境で利用できます。macOS では `launchd` または `cron` で `hafiza sleep --model`、`hafiza morning`、`hafiza observe scan` を定期実行してください。

---

## コマンド一覧

すべてのコマンド・サブコマンド・フラグは英語とトルコ語の両方で動作します。

| 英語 | トルコ語 | 主なサブコマンド・フラグ | 用途 |
|---|---|---|---|
| `hafiza ram` | `hafiza ram` | `--drain`, `--dry-run`, `--threshold N` | 引き継ぎ RAM の圧迫度を計測し、上限超過時に古いセッションカードを退避 |
| `hafiza write` | `hafiza yaz` | `--topic K --text M --source S [--verified] [--author A] [--date D] [--coexist]` | 出典付きの事実を時系列ストアへ追記（出典なしの入力は拒否） |
| `hafiza facts` | `hafiza zaman` | `now [topic] [--date D]`, `history <topic>`, `search <query>`, `add`, `import [paths]` | バイテンポラルな事実の検索・参照・取り込み |
| `hafiza sources` | `hafiza kaynak` | `audit [paths...]` | 日付または出典が欠落している箇条書きを検出 |
| `hafiza score` | `hafiza puan` | `[--budget N]` | 忘却曲線スコアで `Threads.md` のカードを順位付け |
| `hafiza map` | `hafiza acilis` | `[--hook claude\|duz] [--budget N]` | 段階的開示マップと RAM・教訓の通知を出力 |
| `hafiza open` | `hafiza ac` | `<title fragment>` | `Threads.md` またはアーカイブからカード全文を取得 |
| `hafiza sleep` | `hafiza uyku` | `[--dry-run] [--model]` | `Threads.md` を統合し、置き換わった項目をアーカイブして競合レポートを出力 |
| `hafiza handoff` | `hafiza pano` | `<agent> "<task>" [--save] [--budget N]` | 別エージェント向けに 1.5k 文字以下の分離コンテキストパケットを生成 |
| `hafiza export-weights` | `hafiza agirlik-veri` | `[target]` | 検証済み・シークレット除外済みの有効な事実をチャット JSONL として出力（学習なし） |
| `hafiza observe` | `hafiza gozlem` | `scan`, `report [--days N] [--write]` | Claude/Codex/Antigravity のログを SQLite へ索引化し、利用レポートを出力 |
| `hafiza workspace` | `hafiza isyeri` | `open <repo> <lane>`, `list`, `close <repo> <lane> [--merge]` | エージェントごとに分離された git worktree を管理 |
| `hafiza code` | `hafiza kod` | `def <name>`, `callers <name>`, `outline [path]` (`--root DIR`) | AST／正規表現による低トークンなシンボル定義・呼び出し元・アウトライン抽出 |
| `hafiza lessons` | `hafiza ders` | `list`, `write`, `accept <id> --rule R [--target dersler\|kurallar]`, `reject <id>` | 抽出された修正・エラー由来の教訓候補をレビューしてルール化 |
| `hafiza morning` | `hafiza sabah` | `[--no-model]` | GitHub CI/Issue・評価・スリープ統合レポート・教訓・可観測性を一括スキャン |
| `hafiza eval` | `hafiza eval` | `[--notify] [--update-baseline] [--json]` | ルーティング・指示・スキル構造・ユニットテストの評価を実行 |

---

## ベンチマーク

Antigravity CLI を用いて、10 種類のモデルに対し同一の 10 問（読み取り専用）のテストを実施しました。

- **対象モデル：** Gemini 4 Hydrogen（low / medium / high）、Neon（medium / high）、Carbon（low / high）、Orchestrator Argon、Claude Sonnet 5.5、Claude Opus 5.5。
- **結果：** 全モデルが **10/10**（合計 **100/100**）を達成。各モデルが **10〜17** 回の `hafiza` コマンドを実行し、Vault への書き込みは **0 回**（ファイル整合性チェックで確認済み）でした。

**率直な補足：** これらはルックアップ型の CLI 探索問題であるため、100/100 というスコアには天井効果が含まれています。このテストが示しているのは、コーディングエージェントが `--help` の出力やドキュメントから `hafiza` を確実に発見・操作できるという点であり、このメモリ層を使うことで下流のコーディングタスク成功率が向上することを証明するものでは**ありません**。

`demo/` Vault 向けの問題と自動採点スクリプトは [bench/README.md](../../bench/README.md) にあります。ひっかけ問題を含む、より高難度なマルチステップ問題集は [bench/hard-questions.md](../../bench/hard-questions.md) に用意されており、実行後に結果を公開予定です。

---

## 安全性への設計配慮

- **削除しない設計。** ページアウトされたセッション、置き換わった手順、スリープ状態のカード、要約前の原文はすべてアーカイブファイルへ追記されます。更新された事実も削除せず、`valid-to` タイムスタンプで無効化します。
- **競合検知付きのアトミック書き込み。** 引き継ぎファイルを書き換える際は、読み込み時に SHA-256 ハッシュを計算し、`~/.local/state/hafiza/yedek/` 配下にタイムスタンプ付きバックアップを保存したうえで、並行変更がないことを検証し、`os.replace` でアトミックに差し替えます。
- **シークレットのフィルタリング。** 認証情報の代入パターン（`password: ...`、`token=...`）やキー形式（`PRIVATE KEY`、`sk-...`、`ghp_...`、`AKIA...`、`xox...`）に一致するパターンフィルターにより、事実・マップ・引き継ぎパケット・レポート・通知のすべてにおいてシークレットを除去または拒否します。
- **フェイルオープンなフック。** セッションフックは常に終了コード `0` を返すため、メモリツールのエラーによって進行中のコーディングセッションがクラッシュすることはありません。
- **ガードレール付き統合。** LLM によるカードの書き換えは、元の内容より短くなり、かつすべての日付・`[[link]]`・URL・`` `code` `` スパン・**太字のフィールドラベル**が保持されている場合に限って採用されます。ピン留めカードは一切変更されません。
- **読み取り専用のモーニングエージェント。** `hafiza morning` は GitHub の CI 実行結果や Issue を参照するだけで、コミットのプッシュ、プルリクエストの作成、コメントの投稿は一切行いません。

---

## 制約事項

- **CLI 出力の言語：** 標準出力のメッセージやレポート見出しは現在トルコ語です（コマンド・サブコマンド・フラグはすべて英語エイリアスに対応しています）。ローカライズの PR を歓迎します。
- **フラットな JSONL グラフ：** 時系列の事実はグラフデータベースではなく、追記専用の JSONL ファイルに保存されます。
- **LSP 非対応：** `hafiza code` は Python `ast`、各言語の正規表現、`ripgrep` を用いてキャッシュ付きシンボルマップを構築するため、完全な型解決は行いません。
- **フック同梱は Claude Code のみ：** すぐに使えるフック設定は Claude Code 向け（`./install.sh --claude-hooks`）のみ提供しています。ほかのエージェント（Codex、Gemini/Antigravity など）は、`AGENTS.md` の指示経由で `hafiza` CLI を直接呼び出します。
- **Linux 優先のスケジューリング：** 同梱のタイマーは `systemd --user` を前提としています。macOS ユーザーは `launchd` または `cron` を利用する必要があります。

---

## ロードマップ

- CLI 出力メッセージのローカライズ（まず英語、その後に他言語へ展開）。
- Claude Code 以外のエージェントハーネス向けフックテンプレートの追加。
- ルックアップ探索にとどまらない、下流タスク完了率およびトークン効率のベンチマーク整備。
- 定期統合・可観測性・モーニングブリーフ用の、そのまま使える macOS `launchd` plist テンプレートの提供。

---

## プロジェクトノート

1 人の開発者が少人数のコーディングエージェントチーム（リードとしてテスト作成とレビューを担う Claude と、並列レーンで各モジュールを実装する Gemini モデル群）をオーケストレーションし、一晩で構築しました。コードベースは純粋な Python 3.10+ 標準ライブラリのみで書かれた約 6,000 行（テスト含む）の単一責務モジュール群で構成されており、GitHub Actions 上で Python 3.10〜3.13 を対象に 70 件のユニットテストが実行されています。

コントリビューションを歓迎します。詳細は [CONTRIBUTING.md](../../CONTRIBUTING.md) と [docs/ARCHITECTURE.md](../ARCHITECTURE.md) をご覧ください。ライセンスは [MIT](../../LICENSE) です。
