<p align="center">
  <a href="../../README.md">English</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.pt-BR.md">Português</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <strong>한국어</strong> ·
  <a href="README.ar.md">العربية</a> ·
  <a href="README.hi.md">हिन्दी</a>
</p>

# layered-agent-memory

[![Tests](https://github.com/gok8lp/layered-agent-memory/actions/workflows/test.yml/badge.svg)](https://github.com/gok8lp/layered-agent-memory/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](../../LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](../../docs/ARCHITECTURE.md)

순수 Markdown 파일 기반으로 동작하는, 의존성 없는 로컬 CLI 코딩 에이전트용 메모리 및 인프라 레이어입니다.

Claude Code, Codex, Gemini/Antigravity를 비롯해 Markdown 볼트(Obsidian 등)를 읽고 쓸 수 있는 모든 CLI 에이전트와 함께 사용할 수 있습니다. CLI 명령어는 `hafiza`(튀르키예어로 "기억"이라는 뜻)이며, 모든 명령어, 하위 명령어, 플래그에 영어 별칭이 제공됩니다.

---

## 왜 필요한가

실제 프로젝트에서 코딩 에이전트를 몇 주 이상 사용하다 보면 세 가지 고질적인 문제가 반복됩니다.

1. **에이전트는 금방 잊어버립니다.** 이전 결정 사항, 진행 중인 스레드, 제약 조건을 매번 넣어주지 않으면 새 세션은 항상 백지상태에서 시작합니다.
2. **컨텍스트 윈도우가 금세 꽉 찹니다.** 도구 출력과 길어진 인수인계 파일이 토큰 예산을 잠식하다 보면, 모델이 실제 작업의 맥락을 놓치게 됩니다.
3. **노트가 썩어갑니다.** Markdown 볼트에는 이미 대체된 단계, 서로 충돌하는 사실, 출처 없는 주장이 쌓여 사람도 에이전트도 신뢰할 수 없게 됩니다.

`layered-agent-memory`는 두 개의 작은 Markdown 인수인계 파일—`Threads.md`(`## Active Threads` 아래 `### Title` 카드 형태의 활성 주제)와 `Last-Session.md`(`## YYYY-MM-DD HH:MM · label · id` 형태의 세션 카드)—을 용량이 제한된 작업 메모리("RAM")로 다룹니다. 동시에 이력 아카이브, 이중 시간(bi-temporal) 사실 추적, 관련성 점수 산정, 서브에이전트 컨텍스트 격리는 디스크에서 처리합니다.

---

## 아키텍처 개요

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

모듈별 및 데이터 파일별 상세 설명은 [docs/ARCHITECTURE.md](../../docs/ARCHITECTURE.md)를 참고하세요.

---

## 구현된 10가지 메모리 아이디어

| # | 아이디어 / 문헌 용어 | 구현 방식 | 명령어 |
|---|---|---|---|
| 1 | **계층적 메모리 / 가상 컨텍스트** (MemGPT, Letta) | 컨텍스트 = RAM, 볼트 = 디스크. 인수인계 메모리 압력을 측정하여 85%를 넘으면 세션 시작 훅이 에이전트에게 비우기를 안내합니다. 가장 오래된 `Last-Session.md` 카드는 월별 아카이브 파일로 원문 그대로 페이지 아웃됩니다. 실측 감소율: 95% → 76%. | `hafiza ram [--drain]` |
| 2 | **수면 시간 연산 / 메모리 통합** | 04:10 타이머가 임의의 CLI LLM(`HAFIZA_MODEL_KOMUT`)으로 대체된 단계를 아카이브하고 긴 카드를 압축합니다. 가드레일은 결과가 더 짧고 모든 날짜, `[[link]]`, URL, `` `code` `` 구간, **굵은 필드 레이블**을 그대로 유지할 때만 재작성을 허용하며, 그렇지 않으면 원본을 보존합니다. 고정(pinned) 카드는 절대 재작성되지 않으며, 원본은 `Arşiv/Threads-uyku.md`에 보관됩니다. | `hafiza sleep [--dry-run] [--model]` |
| 3 | **시간적 지식 그래프** (Zep / Graphiti, 이중 시간) | `valid-from`과 `valid-to`를 갖는 추가 전용(append-only) JSONL 사실 저장소입니다. 새로운 사실이 들어오면 기존 사실을 삭제하는 대신 무효화 처리합니다. 특정 시점 조회(`--date 2026-11-01`), 전체 이력 확인, 검색, `Threads.md`의 날짜가 포함된 글머리 기호 가져오기를 지원합니다. | `hafiza facts now\|history\|search\|add\|import` |
| 4 | **망각 곡선 / 점수 기반 메모리** (Ebbinghaus; Generative Agents) | 각 카드를 `0.45 · 최신성`(반감기 14일) + `0.25 · 사용량` + `0.20 · 진행 중인 작업` + `0.10 · 고정 여부`로 채점합니다. 탐욕 알고리즘으로 시작 예산 안에 가장 가치가 높은 카드들을 담으며, 제외된 카드도 검색은 계속 가능합니다. | `hafiza score [--budget N]` |
| 5 | **점진적 공개 (Progressive disclosure)** | 세션 시작 시 약 1.5k자 분량의 맵(제목, 점수, 다음 단계)만 주입합니다. 에이전트는 필요할 때만 `Threads.md`나 아카이브에서 전체 카드를 가져옵니다. | `hafiza map`, `hafiza open "<title>"` |
| 6 | **컨텍스트 편집 + 메모리 도구** | `PostToolUse` 훅이 세션당 누적 도구 출력 크기를 추적하며, 120k, 250k, 400k자에 도달할 때마다 사실을 기록하고 무거운 읽기 작업은 위임하도록 에이전트에게 한 번씩 안내합니다. `hafiza write`는 출처 없는 항목의 기록을 거부합니다. | `hafiza write --topic T --text M --source S` |
| 7 | **멀티 에이전트 컨텍스트 격리** | 전체 세션 이력을 서브에이전트에 전달하는 대신, 관련된 최신 출처 기반 사실과 활성 다음 단계만 담은 1.5k자 이하의 작업 패킷을 생성합니다. | `hafiza handoff <agent> "<task>"` |
| 8 | **파라메트릭 메모리** (Titans, TTT, LoRA) | 파국적 망각과 비가역성 때문에 가중치에 직접 학습시키지 **않도록** 의도적으로 설계했습니다. 대신 향후 실험을 위해 검증되고 비밀 정보가 제거된 활성 사실들을 채팅 형식 JSONL로 내보냅니다. | `hafiza export-weights [path]` |
| 9 | **출처 추적 / 귀속** | 저장되는 모든 사실에는 출처, 작성자, `verified` 대 `claim` 상태가 함께 기록되며, 인용은 "X에 따르면, Y 날짜 기준" 형태로 표시됩니다. Markdown 파일에서 날짜나 출처가 빠진 글머리 기호 줄을 감사(audit)합니다. | `hafiza sources audit [paths...]` |
| 10 | **평가 / 회귀 테스트** | `evals/calistir.py`가 스킬 라우팅 케이스, 지침 불변식, `SKILL.md` 프론트매터, 단위 테스트를 기준선(baseline)과 비교해 회귀를 보고합니다(systemd path 유닛을 통해 데스크톱 알림 트리거 가능). 첫 실행에서 실제 라우터 버그 3건을 찾아냈고, 수정 과정에서 발생한 회귀도 포착했습니다. | `hafiza eval [--notify] [--update-baseline]` |

### 에이전트 인프라

메모리 레이어 외에도, 동일한 CLI에 멀티 에이전트 일상 작업을 위한 6가지 운영 도구가 함께 포함되어 있습니다.

- **격리된 워크스페이스 (`hafiza workspace`)** — 에이전트 레인당 하나의 git worktree와 브랜치를 할당합니다. `close --merge`는 작업 트리가 깨끗하지 않으면 병합을 거부하며 브랜치를 절대 삭제하지 않습니다.
- **로컬 관측성 (`hafiza observe`)** — Claude Code, Codex, Antigravity 세션 로그를 매시간 스캔해 로컬 SQLite에 적재합니다. 에이전트/모델/스킬별 토큰, 캐시 읽기/쓰기, 도구 오류율, 클라이언트 비용 기록 기반의 Claude API 환산 비용을 집계합니다. 실제 로그 벤치마크: 18,548건 호출을 7.5초 만에 인덱싱.
- **모닝 에이전트 (`hafiza morning`)** — 07:30 타이머가 최근 푸시된 저장소의 GitHub CI 실패 및 열린 이슈, 평가 회귀, 야간 통합 리포트, 교훈 후보를 스캔합니다. 선택적 LLM으로 실패한 CI 로그를 진단하고, 설정된 명령어로 작업을 등록하며, 휴대폰으로 요약을 전송합니다. GitHub에 대해서는 엄격히 읽기 전용으로 동작합니다.
- **자기 개선 루프 (`hafiza lessons`, Reflexion 스타일)** — 트랜스크립트에서 사용자 수정 사항(주입된 스킬 본문, 알림, 시스템 노트는 필터링)과 오류가 3회 이상이면서 오류율이 30% 이상인 도구를 추출해 교훈 후보로 만듭니다. 대기 중인 항목 수가 세션 시작 시 표시되며, 에이전트나 사람이 각 항목을 수락(출처가 명시된 규칙 추가) 또는 거절합니다.
- **저토큰 코드 맵 (`hafiza code`)** — Python `ast`와 Kotlin, Rust, C/C++, JS/TS, Go, 셸용 정규식 패턴을 사용하고 ripgrep과 mtime 캐싱을 결합해 심볼 정의, 아웃라인, 호출자를 제공합니다.
- **다채널 알림** — 프롬프트 실행이 5분 이상 걸리면 `Stop` 훅이 KDE Connect, `adb` Android 알림, 데스크톱 `notify-send` 순으로 시도해 휴대폰에 알림을 보냅니다.

---

## 30초 빠른 시작

실제 노트를 건드리지 않고, 포함된 가상 볼트([demo/README.md](../../demo/README.md))에서 CLI를 바로 체험해 보세요.

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza map
```

데모 볼트를 대상으로 더 많은 읽기 전용 명령어를 실행해 볼 수 있습니다.

```sh
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza ram
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza score
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza open "NotePulse"
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza sleep --dry-run
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza handoff worker "review backup"
```

---

## 설치

요구 사항: Python 3.10+ (표준 라이브러리만 사용, pip 패키지 없음).

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh --vault ~/notes [--systemd] [--claude-hooks]
```

- `--vault DIR`은 `~/.config/hafiza/env`에 `HAFIZA_VAULT`를 기록합니다(템플릿: [env.example](../../env.example)).
- `--systemd`는 Linux 사용자 타이머(야간 통합 `04:10`, 모닝 브리핑 `07:30`, 시간별 관측성 스캔)를 설치하고 활성화합니다.
- `--claude-hooks`는 `~/.claude/settings.json`에 `SessionStart`, `PostToolUse`, `Stop` 훅을 추가합니다(같은 위치에 타임스탬프가 포함된 백업 저장).
- **제거:** `./install.sh --uninstall`은 노트, `~/.config/hafiza/env`, `~/.local/state/hafiza`는 유지한 채 프로그램 파일, `~/.local/bin/hafiza`, systemd 타이머만 제거합니다.

**플랫폼 참고 사항:** 타이머는 Linux `systemd --user`를 기준으로 합니다. CLI 자체는 Python 3.10+가 실행되는 모든 환경에서 동작하며, macOS에서는 `launchd`나 `cron`으로 `hafiza sleep --model`, `hafiza morning`, `hafiza observe scan`을 스케줄링하면 됩니다.

---

## 명령어

모든 명령어, 하위 명령어, 플래그는 영어와 튀르키예어 모두에서 동작합니다.

| 영어 | 튀르키예어 | 주요 하위 명령어 및 플래그 | 용도 |
|---|---|---|---|
| `hafiza ram` | `hafiza ram` | `--drain`, `--dry-run`, `--threshold N` | 인수인계 RAM 압력 측정; 가득 차면 가장 오래된 세션 카드를 페이지 아웃 |
| `hafiza write` | `hafiza yaz` | `--topic K --text M --source S [--verified] [--author A] [--date D] [--coexist]` | 출처가 있는 사실을 시간 저장소에 추가(출처 없는 입력 거부) |
| `hafiza facts` | `hafiza zaman` | `now [topic] [--date D]`, `history <topic>`, `search <query>`, `add`, `import [paths]` | 이중 시간 사실 조회, 검사 또는 가져오기 |
| `hafiza sources` | `hafiza kaynak` | `audit [paths...]` | 날짜나 출처가 누락된 글머리 기호 줄 찾기 |
| `hafiza score` | `hafiza puan` | `[--budget N]` | 망각 곡선 점수로 `Threads.md` 카드 순위 매기기 |
| `hafiza map` | `hafiza acilis` | `[--hook claude\|duz] [--budget N]` | RAM 및 교훈 알림이 포함된 점진적 공개 맵 출력 |
| `hafiza open` | `hafiza ac` | `<title fragment>` | `Threads.md` 또는 아카이브에서 전체 카드 텍스트 조회 |
| `hafiza sleep` | `hafiza uyku` | `[--dry-run] [--model]` | `Threads.md` 통합, 대체된 항목 아카이브, 충돌 리포트 작성 |
| `hafiza handoff` | `hafiza pano` | `<agent> "<task>" [--save] [--budget N]` | 다른 에이전트를 위한 1.5k자 이하의 격리된 컨텍스트 패킷 생성 |
| `hafiza export-weights` | `hafiza agirlik-veri` | `[target]` | 검증되고 비밀 정보가 제거된 활성 사실을 채팅 JSONL로 내보내기(학습 없음) |
| `hafiza observe` | `hafiza gozlem` | `scan`, `report [--days N] [--write]` | Claude/Codex/Antigravity 로그를 SQLite에 인덱싱하고 사용 리포트 출력 |
| `hafiza workspace` | `hafiza isyeri` | `open <repo> <lane>`, `list`, `close <repo> <lane> [--merge]` | 에이전트별 격리된 git worktree 관리 |
| `hafiza code` | `hafiza kod` | `def <name>`, `callers <name>`, `outline [path]` (`--root DIR`) | 저토큰 AST/정규식 기반 심볼 정의, 호출자, 아웃라인 조회 |
| `hafiza lessons` | `hafiza ders` | `list`, `write`, `accept <id> --rule R [--target dersler\|kurallar]`, `reject <id>` | 추출된 수정/오류 교훈 후보 검토 및 승격 |
| `hafiza morning` | `hafiza sabah` | `[--no-model]` | GitHub CI/이슈, 평가, 수면 리포트, 교훈, 관측성 스캔 |
| `hafiza eval` | `hafiza eval` | `[--notify] [--update-baseline] [--json]` | 라우팅, 지침, 스킬 구조, 단위 테스트 평가 실행 |

---

## 벤치마크

Antigravity CLI를 통해 10개 모델을 대상으로 동일한 10문항 읽기 전용 시험을 실행했습니다.

- **테스트된 모델:** Gemini 4 Hydrogen (low / medium / high), Neon (medium / high), Carbon (low / high), Orchestrator Argon, Claude Sonnet 5.5, Claude Opus 5.5.
- **결과:** 모든 모델이 각각 **10–17**개의 `hafiza` 명령어를 실행해 **10/10**점(총 **100/100**)을 기록했으며, 볼트 쓰기는 **0건**이었습니다(파일 무결성 검사로 검증).

**솔직한 한계:** 이 문항들은 조회(lookup) 중심의 CLI 탐색 질문이므로 100/100은 천장 효과(ceiling effect)를 반영합니다. 이 시험은 코딩 에이전트가 `--help` 텍스트와 문서만으로 `hafiza`를 안정적으로 발견하고 조작할 수 있음을 보여주지만, 메모리 레이어를 사용하는 것이 실제 하위 코딩 작업의 성공률을 높인다는 점까지 입증하는 것은 **아닙니다**.

`demo/` 볼트용 문항과 자동 채점기는 [bench/README.md](../../bench/README.md)에 있습니다. 함정 문항이 포함된 더 어려운 다단계 문제 세트는 [bench/hard-questions.md](../../bench/hard-questions.md)에 있으며, 실행 후 결과가 공개될 예정입니다.

---

## 안전 설계

- **삭제 없음.** 페이지 아웃된 세션, 대체된 단계, 수면 카드, 압축 전 원본은 모두 아카이브 파일에 추가되며, 교체된 사실도 삭제되지 않고 `valid-to` 타임스탬프로 무효화됩니다.
- **충돌 감지를 갖춘 원자적 쓰기.** 인수인계 파일을 다시 쓸 때마다 읽기 시점에 SHA-256 해시를 계산하고, `~/.local/state/hafiza/yedek/` 아래에 타임스탬프 백업을 생성하며, 그사이 파일이 동시에 변경되지 않았는지 검증한 뒤 `os.replace`로 원자적으로 교체합니다.
- **비밀 정보 필터링.** 자격 증명 할당(`password: ...`, `token=...`) 및 키 형식(`PRIVATE KEY`, `sk-...`, `ghp_...`, `AKIA...`, `xox...`)과 일치하는 패턴 필터가 사실, 맵, 인수인계 패킷, 리포트, 알림 전반에서 비밀 정보를 제거하거나 거부합니다.
- **Fail-open 훅.** 세션 훅은 항상 `0`으로 종료되어 메모리 도구의 오류가 진행 중인 코딩 세션을 중단시키지 않습니다.
- **가드레일이 적용된 통합.** LLM 카드 재작성은 결과가 더 짧고 모든 날짜, `[[link]]`, URL, `` `code` `` 구간, **굵은 필드 레이블**을 보존한 경우에만 채택되며, 그렇지 않으면 폐기됩니다. 고정 카드는 절대 수정되지 않습니다.
- **읽기 전용 모닝 에이전트.** `hafiza morning`은 커밋 푸시, PR 생성, 댓글 작성을 절대 수행하지 않고 GitHub CI 실행과 이슈만 조회합니다.

---

## 제한 사항

- **CLI 출력 언어:** 출력 메시지와 리포트 헤더는 현재 튀르키예어로 되어 있습니다(모든 명령어, 하위 명령어, 플래그는 영어 별칭을 지원합니다). 현지화 PR을 환영합니다.
- **평면 JSONL 그래프:** 시간적 사실은 그래프 데이터베이스가 아닌 추가 전용 JSONL 파일에 저장됩니다.
- **LSP 미지원:** `hafiza code`는 Python `ast`, 언어별 정규식, `ripgrep`으로 캐시된 심볼 맵을 구축하며, 완전한 타입 해석은 수행하지 않습니다.
- **Claude Code 훅만 기본 제공:** 바로 쓸 수 있는 훅 연결은 Claude Code용으로만 제공됩니다(`./install.sh --claude-hooks`). 다른 에이전트(Codex, Gemini/Antigravity 등)는 `AGENTS.md`의 지침을 통해 `hafiza` CLI를 직접 호출합니다.
- **Linux 우선 스케줄링:** 기본 제공 타이머는 `systemd --user`를 사용하며, macOS 사용자는 `launchd`나 `cron`이 필요합니다.

---

## 로드맵

- CLI 출력 메시지 현지화(영어 우선 지원 후 추가 언어 확대).
- Claude Code 외 다른 에이전트 하네스용 훅 템플릿.
- 단순 조회 탐색을 넘어선 하위 작업 완료율 및 토큰 효율성 벤치마크.
- 스케줄된 통합, 관측성, 모닝 브리핑을 위한 바로 사용 가능한 macOS `launchd` plist 템플릿.

---

## 프로젝트 노트

한 명의 개발자가 소규모 코딩 에이전트 팀(테스트 작성과 리뷰를 맡은 리드 Claude, 병렬 레인에서 모듈을 구현한 Gemini 모델들)을 오케스트레이션하여 하룻밤 만에 구축했습니다. 코드베이스는 작은 단일 목적 모듈들로 구성된 순수 Python 3.10+ 표준 라이브러리 기반 약 6,000줄(테스트 포함) 규모이며, GitHub Actions에서 Python 3.10–3.13에 걸쳐 실행되는 69개의 단위 테스트로 검증됩니다.

기여를 환영합니다 — [CONTRIBUTING.md](../../CONTRIBUTING.md)와 [docs/ARCHITECTURE.md](../../docs/ARCHITECTURE.md)를 참고하세요. 라이선스는 [MIT](../../LICENSE)입니다.
