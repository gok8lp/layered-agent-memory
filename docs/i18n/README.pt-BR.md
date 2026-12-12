<p align="center">
  <a href="../../README.md">English</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.fr.md">Français</a> ·
  <strong>Português</strong> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.zh-CN.md">简体中文</a> ·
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

Uma camada local de memória e infraestrutura sem dependências para agentes de programação em CLI, baseada em arquivos Markdown simples.

Funciona com Claude Code, Codex, Gemini/Antigravity ou qualquer agente CLI que leia e escreva em um vault Markdown (como o Obsidian). O comando da CLI é `hafiza` ("memória" em turco); todos os comandos, subcomandos e flags possuem um alias em inglês.

---

## Por quê

Agentes de programação compartilham três falhas recorrentes quando usados em projetos reais ao longo de semanas:

1. **Agentes esquecem.** Toda nova sessão começa a frio, a menos que alguém forneça decisões anteriores, frentes abertas e restrições.
2. **Janelas de contexto enchem.** Saídas de ferramentas e arquivos longos de passagem de bastão consomem o orçamento de tokens até o modelo perder o foco da tarefa real.
3. **Notas apodrecem.** Vaults Markdown acumulam etapas ultrapassadas, fatos conflitantes e afirmações sem fonte nos quais nem humanos nem agentes conseguem confiar.

O `layered-agent-memory` trata dois pequenos arquivos Markdown de passagem de contexto — `Threads.md` (tópicos ativos como cards `### Title` sob `## Active Threads`) e `Last-Session.md` (cards de sessão no formato `## YYYY-MM-DD HH:MM · label · id`) — como memória de trabalho limitada ("RAM"), enquanto arquiva histórico, rastreia fatos bitemporais, pontua relevância e isola o contexto de subagentes em disco.

---

## Visão geral da arquitetura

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

Para um detalhamento módulo por módulo e dos arquivos de dados, consulte [docs/ARCHITECTURE.md](../ARCHITECTURE.md).

---

## Dez ideias de memória, implementadas

| # | Ideia / Termo da literatura | Implementação | Comando |
|---|---|---|---|
| 1 | **Memória hierárquica / contexto virtual** (MemGPT, Letta) | Contexto = RAM, vault = disco. Mede a pressão dos arquivos de passagem; acima de 85%, o hook de início de sessão avisa o agente para drenar. Os cards mais antigos de `Last-Session.md` são paginados literalmente para arquivos de arquivamento mensal. Redução medida: 95% → 76%. | `hafiza ram [--drain]` |
| 2 | **Computação durante o sono / consolidação de memória** | Um timer às 04:10 arquiva etapas superadas e condensa cards longos usando qualquer LLM via CLI (`HAFIZA_MODEL_KOMUT`). Uma barreira de segurança só aceita a reescrita se ela for mais curta e preservar todas as datas, `[[link]]`, URLs, trechos `` `code` `` e **rótulos de campo em negrito**; caso contrário, o original permanece. Cards fixados nunca são reescritos; os originais vão para `Arşiv/Threads-uyku.md`. | `hafiza sleep [--dry-run] [--model]` |
| 3 | **Grafo de conhecimento temporal** (Zep / Graphiti, bitemporal) | Arquivo JSONL somente de anexação com fatos contendo `valid-from` e `valid-to`. Fatos novos invalidam os anteriores em vez de apagá-los. Suporta consultas em um ponto no tempo (`--date 2026-11-01`), histórico completo, busca e importação de tópicos datados a partir de `Threads.md`. | `hafiza facts now\|history\|search\|add\|import` |
| 4 | **Curva do esquecimento / memória pontuada** (Ebbinghaus; Generative Agents) | Pontua cada card como `0.45 · recência` (meia-vida de 14 dias) + `0.25 · uso` + `0.20 · trabalho em aberto` + `0.10 · fixado`. Uma seleção gulosa encaixa os cards de maior valor no orçamento inicial; os descartados continuam pesquisáveis. | `hafiza score [--budget N]` |
| 5 | **Divulgação progressiva** | O início da sessão injeta apenas um mapa de ~1,5k caracteres (título, pontuação, próximo passo). Os agentes buscam os cards completos — de `Threads.md` ou dos arquivos — somente quando necessário. | `hafiza map`, `hafiza open "<title>"` |
| 6 | **Edição de contexto + ferramenta de memória** | O hook `PostToolUse` acompanha o tamanho acumulado das saídas de ferramentas por sessão; em 120k, 250k e 400k caracteres, solicita uma vez ao agente que persista fatos e delegue leituras pesadas. `hafiza write` recusa registros sem fonte. | `hafiza write --topic T --text M --source S` |
| 7 | **Isolamento de contexto para multiagente** | Monta um pacote de tarefa de ≤1,5k caracteres contendo apenas fatos vigentes com fonte e próximos passos ativos relevantes, em vez de repassar todo o histórico da sessão para um subagente. | `hafiza handoff <agent> "<task>"` |
| 8 | **Memória paramétrica** (Titans, TTT, LoRA) | Deliberadamente **não** é treinada nos pesos do modelo (esquecimento catastrófico, irreversibilidade). Em vez disso, exporta fatos ativos verificados e livres de segredos em JSONL no formato de chat para experimentos futuros. | `hafiza export-weights [path]` |
| 9 | **Proveniência / atribuição** | Todo fato armazenado traz fonte, autor e status `verified` vs. `claim`; as citações seguem o formato "segundo X, na data Y". Audita arquivos Markdown em busca de linhas de lista sem data ou sem fonte. | `hafiza sources audit [paths...]` |
| 10 | **Avaliações / testes de regressão** | `evals/calistir.py` verifica casos de roteamento de skills, invariantes de instruções, frontmatter de `SKILL.md` e testes unitários contra uma linha de base e relata regressões (pode acionar alertas no desktop via unidade path do systemd). Encontrou 3 bugs reais no roteador logo na primeira execução e pegou uma regressão introduzida pela própria correção. | `hafiza eval [--notify] [--update-baseline]` |

### Infraestrutura para agentes

Além da camada de memória, a mesma CLI traz seis ferramentas operacionais voltadas para o dia a dia multiagente:

- **Workspaces isolados (`hafiza workspace`)** — Um git worktree e uma branch por trilha de agente. `close --merge` recusa fazer merge se houver alterações pendentes e nunca apaga a branch.
- **Observabilidade local (`hafiza observe`)** — Varredura de hora em hora dos logs de sessão do Claude Code, Codex e Antigravity para um banco SQLite local: tokens por agente/modelo/skill, leituras/escritas de cache, taxas de erro de ferramentas e custo equivalente na API da Claude com base nos registros de custo do cliente. Medido em logs reais: 18.548 chamadas indexadas em 7,5 s.
- **Agente matinal (`hafiza morning`)** — Um timer às 07:30 varre falhas de CI no GitHub e issues abertas em repositórios com push recente, regressões de evals, relatório noturno de consolidação e candidatos a lições; diagnostica logs de CI com falha usando um LLM opcional, abre tarefas pelo seu comando configurado e envia um resumo para o celular. Estritamente somente leitura em relação ao GitHub.
- **Ciclo de autoaperfeiçoamento (`hafiza lessons`, estilo Reflexion)** — Extrai correções do usuário a partir das transcrições (filtrando corpos de skills injetados, notificações e notas do sistema), além de ferramentas com ≥3 erros e taxa de erro ≥30%, gerando candidatos a lições. A contagem pendente aparece no início da sessão; o agente ou o humano aceita (adiciona uma regra com fonte) ou rejeita cada item.
- **Mapa de código com baixo consumo de tokens (`hafiza code`)** — Definições de símbolos, estruturas e chamadores apoiados por ripgrep usando `ast` do Python e padrões regex para Kotlin, Rust, C/C++, JS/TS, Go e shell, com cache por mtime.
- **Notificações multicanal** — O hook `Stop` notifica seu celular quando um prompt leva ≥5 minutos, tentando primeiro KDE Connect, depois notificações Android via `adb` e, por fim, `notify-send` no desktop.

---

## Início rápido em 30 segundos

Experimente a CLI no vault fictício incluído ([demo/README.md](../../demo/README.md)) sem encostar em nenhuma nota real:

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza map
```

Explore outros comandos somente leitura no vault de demonstração:

```sh
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza ram
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza score
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza open "NotePulse"
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza sleep --dry-run
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza handoff worker "review backup"
```

---

## Instalação

Requisitos: Python 3.10+ (apenas biblioteca padrão, zero pacotes pip).

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh --vault ~/notes [--systemd] [--claude-hooks]
```

- `--vault DIR` grava `HAFIZA_VAULT` em `~/.config/hafiza/env` (modelo: [env.example](../../env.example)).
- `--systemd` instala e ativa timers de usuário no Linux: consolidação noturna (`04:10`), resumo matinal (`07:30`) e varredura horária de observabilidade.
- `--claude-hooks` adiciona os hooks `SessionStart`, `PostToolUse` e `Stop` em `~/.claude/settings.json` (salvando um backup com timestamp ao lado).
- **Desinstalação:** `./install.sh --uninstall` remove os arquivos do programa, `~/.local/bin/hafiza` e os timers do systemd, preservando suas notas, `~/.config/hafiza/env` e `~/.local/state/hafiza`.

**Notas de plataforma:** Os timers são voltados para `systemd --user` no Linux. A CLI em si roda em qualquer ambiente com Python 3.10+; no macOS, agende `hafiza sleep --model`, `hafiza morning` e `hafiza observe scan` com `launchd` ou `cron`.

---

## Comandos

Todos os comandos, subcomandos e flags funcionam tanto em inglês quanto em turco.

| Inglês | Turco | Subcomandos e flags principais | Finalidade |
|---|---|---|---|
| `hafiza ram` | `hafiza ram` | `--drain`, `--dry-run`, `--threshold N` | Medir a pressão de RAM de passagem e paginar os cards de sessão mais antigos quando cheio |
| `hafiza write` | `hafiza yaz` | `--topic K --text M --source S [--verified] [--author A] [--date D] [--coexist]` | Anexar um fato com fonte ao armazenamento temporal (recusa entradas sem fonte) |
| `hafiza facts` | `hafiza zaman` | `now [topic] [--date D]`, `history <topic>`, `search <query>`, `add`, `import [paths]` | Consultar, inspecionar ou importar fatos bitemporais |
| `hafiza sources` | `hafiza kaynak` | `audit [paths...]` | Encontrar itens de lista sem data ou sem fonte |
| `hafiza score` | `hafiza puan` | `[--budget N]` | Classificar os cards de `Threads.md` pela pontuação da curva do esquecimento |
| `hafiza map` | `hafiza acilis` | `[--hook claude\|duz] [--budget N]` | Exibir o mapa de divulgação progressiva com avisos de RAM e lições |
| `hafiza open` | `hafiza ac` | `<title fragment>` | Recuperar o texto completo de um card em `Threads.md` ou nos arquivos |
| `hafiza sleep` | `hafiza uyku` | `[--dry-run] [--model]` | Consolidar `Threads.md`, arquivar itens superados e gerar relatório de conflitos |
| `hafiza handoff` | `hafiza pano` | `<agent> "<task>" [--save] [--budget N]` | Gerar um pacote de contexto isolado de ≤1,5k caracteres para outro agente |
| `hafiza export-weights` | `hafiza agirlik-veri` | `[target]` | Exportar fatos ativos verificados e sem segredos em JSONL de chat (sem treinamento) |
| `hafiza observe` | `hafiza gozlem` | `scan`, `report [--days N] [--write]` | Indexar logs do Claude/Codex/Antigravity no SQLite e exibir relatório de uso |
| `hafiza workspace` | `hafiza isyeri` | `open <repo> <lane>`, `list`, `close <repo> <lane> [--merge]` | Gerenciar git worktrees isolados por agente |
| `hafiza code` | `hafiza kod` | `def <name>`, `callers <name>`, `outline [path]` (`--root DIR`) | Definições de símbolos, chamadores e estruturas via AST/regex com poucos tokens |
| `hafiza lessons` | `hafiza ders` | `list`, `write`, `accept <id> --rule R [--target dersler\|kurallar]`, `reject <id>` | Revisar e promover candidatos a lições extraídos de correções e erros |
| `hafiza morning` | `hafiza sabah` | `[--no-model]` | Varrer CI/issues do GitHub, evals, relatório noturno, lições e observabilidade |
| `hafiza eval` | `hafiza eval` | `[--notify] [--update-baseline] [--json]` | Executar evals de roteamento, instruções, estrutura de skills e testes unitários |

---

## Benchmark

Executamos o mesmo teste de 10 perguntas em modo somente leitura em 10 modelos via Antigravity CLI:

- **Modelos testados:** Gemini 4 Hydrogen (low / medium / high), Neon (medium / high), Carbon (low / high), Orchestrator Argon, Claude Sonnet 5.5 e Claude Opus 5.5.
- **Resultado:** Todos os modelos alcançaram **10/10** (**100/100** no total), executando de **10 a 17** comandos `hafiza` cada, com **zero** escritas no vault (verificado por checagens de integridade de arquivos).

**Ressalva honesta:** São perguntas de consulta e descoberta de CLI, então 100/100 reflete um efeito teto. O exame mostra que agentes de programação conseguem descobrir e operar o `hafiza` de forma confiável a partir do texto `--help` e da documentação; ele **não** prova que o uso da camada de memória melhore o desempenho em tarefas reais de programação subsequentes.

As perguntas e o avaliador automático para o vault `demo/` ficam em [bench/README.md](../../bench/README.md). Um conjunto mais difícil em várias etapas, com uma pegadinha, está em [bench/hard-questions.md](../../bench/hard-questions.md); os resultados serão publicados assim que forem executados.

---

## Design de segurança

- **Sem exclusões.** Sessões paginadas, etapas superadas, cards em sono e originais anteriores à condensação são anexados a arquivos de arquivamento; fatos substituídos são invalidados com um timestamp `valid-to` em vez de removidos.
- **Escritas atômicas com detecção de conflitos.** Toda reescrita de arquivo de passagem calcula um hash SHA-256 na leitura, grava um backup com timestamp em `~/.local/state/hafiza/yedek/`, verifica se o arquivo não mudou concorrentemente e o substitui de forma atômica via `os.replace`.
- **Filtragem de segredos.** Um filtro por padrões que reconhece atribuições de credenciais (`password: ...`, `token=...`) e formatos de chave (`PRIVATE KEY`, `sk-...`, `ghp_...`, `AKIA...`, `xox...`) remove ou rejeita segredos em fatos, mapas, pacotes de passagem, relatórios e notificações.
- **Hooks fail-open.** Os hooks de sessão sempre encerram com código `0` para que um erro na ferramenta de memória nunca derrube uma sessão ativa de programação.
- **Consolidação com guardrails.** Reescritas de cards feitas por LLM são descartadas a menos que o resultado seja menor e preserve cada data, `[[link]]`, URL, trecho `` `code` `` e **rótulo de campo em negrito**. Cards fixados nunca são alterados.
- **Agente matinal somente leitura.** `hafiza morning` inspeciona execuções de CI e issues do GitHub sem nunca enviar commits, abrir pull requests ou publicar comentários.

---

## Limitações

- **Idioma da saída da CLI:** As mensagens exibidas e os cabeçalhos dos relatórios estão atualmente em turco (todos os comandos, subcomandos e flags aceitam aliases em inglês). PRs de localização são bem-vindos.
- **Grafo em JSONL plano:** Os fatos temporais vivem em um arquivo JSONL somente de anexação, não em um banco de dados de grafos.
- **Sem LSP:** `hafiza code` monta um mapa de símbolos em cache usando `ast` do Python, regexes por linguagem e `ripgrep`; ele não faz resolução completa de tipos.
- **Hooks prontos apenas para Claude Code:** A integração pronta de hooks é fornecida para Claude Code (`./install.sh --claude-hooks`). Outros agentes (Codex, Gemini/Antigravity etc.) chamam a CLI `hafiza` diretamente via instruções em `AGENTS.md`.
- **Agendamento focado em Linux:** Os timers incluídos usam `systemd --user`; usuários de macOS precisam de `launchd` ou `cron`.

---

## Roadmap

- Mensagens de saída da CLI localizadas (inglês primeiro, depois outros idiomas).
- Modelos de hooks para outros ambientes de agentes além do Claude Code.
- Benchmarks subsequentes de conclusão de tarefas e eficiência de tokens além da descoberta por consulta.
- Modelos plist de `launchd` prontos para macOS visando consolidação agendada, observabilidade e resumos matinais.

---

## Notas do projeto

Construído em uma noite por um único desenvolvedor orquestrando uma pequena equipe de agentes de programação (Claude como líder escrevendo testes e revisando, e modelos Gemini implementando módulos em trilhas paralelas). A base de código tem ~6.000 linhas (testes incluídos) em biblioteca padrão pura de Python 3.10+, organizadas em pequenos módulos de propósito único e cobertas por 70 testes unitários executados no GitHub Actions em Python 3.10–3.13.

Contribuições são bem-vindas — veja [CONTRIBUTING.md](../../CONTRIBUTING.md) e [docs/ARCHITECTURE.md](../ARCHITECTURE.md). Licenciado sob [MIT](../../LICENSE).
