<p align="center">
  <a href="../../README.md">English</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <strong>Español</strong> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.pt-BR.md">Português</a> ·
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

Una capa local de memoria e infraestructura sin dependencias para agentes de programación en CLI, respaldada por archivos Markdown planos.

Funciona con Claude Code, Codex, Gemini/Antigravity o cualquier agente CLI que lea y escriba en un vault de Markdown (como Obsidian). El comando CLI es `hafiza` («memoria» en turco); cada comando, subcomando y opción tiene un alias en inglés.

---

## Por qué

Los agentes de programación comparten tres fallos recurrentes cuando se usan en proyectos reales durante semanas:

1. **Los agentes olvidan.** Cada nueva sesión arranca en frío, salvo que alguien le suministre las decisiones previas, los hilos abiertos y las restricciones.
2. **Las ventanas de contexto se saturan.** Las salidas de herramientas y los archivos extensos de traspaso consumen el presupuesto de tokens hasta que el modelo pierde el hilo de la tarea real.
3. **Las notas se degradan.** Los vaults de Markdown acumulan pasos obsoletos, datos contradictorios y afirmaciones sin fuente en los que ni humanos ni agentes pueden confiar.

`layered-agent-memory` trata dos pequeños archivos Markdown de traspaso —`Threads.md` (temas activos como tarjetas `### Title` bajo `## Active Threads`) y `Last-Session.md` (tarjetas de sesión con el formato `## YYYY-MM-DD HH:MM · label · id`)— como memoria de trabajo acotada («RAM»), mientras archiva el historial, registra hechos bitemporales, puntúa la relevancia y aísla en disco el contexto de los subagentes.

---

## Visión general de la arquitectura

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

Para un desglose detallado por módulos y archivos de datos, consulta [docs/ARCHITECTURE.md](../ARCHITECTURE.md).

---

## Diez ideas de memoria, implementadas

| # | Idea / Término de la literatura | Implementación | Comando |
|---|---|---|---|
| 1 | **Memoria jerárquica / contexto virtual** (MemGPT, Letta) | Contexto = RAM, vault = disco. Mide la presión de los archivos de traspaso; por encima del 85 %, el hook de inicio de sesión indica al agente que drene. Las tarjetas más antiguas de `Last-Session.md` se paginan literalmente a archivos de archivo mensual. Reducción medida: 95 % → 76 %. | `hafiza ram [--drain]` |
| 2 | **Cómputo en reposo / consolidación de memoria** | Un temporizador a las 04:10 archiva pasos superados y condensa tarjetas largas con cualquier LLM de CLI (`HAFIZA_MODEL_KOMUT`). Un mecanismo de salvaguarda solo acepta la reescritura si es más corta y conserva cada fecha, `[[link]]`, URL, fragmento de `` `code` `` y **etiqueta de campo en negrita**; de lo contrario, se mantiene el original. Las tarjetas fijadas nunca se reescriben; los originales pasan a `Arşiv/Threads-uyku.md`. | `hafiza sleep [--dry-run] [--model]` |
| 3 | **Grafo de conocimiento temporal** (Zep / Graphiti, bitemporal) | Archivo JSONL de solo anexado con hechos dotados de `valid-from` y `valid-to`. Los hechos nuevos invalidan los anteriores en lugar de borrarlos. Admite consultas en un punto temporal concreto (`--date 2026-11-01`), historial completo, búsqueda e importación de viñetas fechadas desde `Threads.md`. | `hafiza facts now\|history\|search\|add\|import` |
| 4 | **Curva del olvido / memoria puntuada** (Ebbinghaus; Generative Agents) | Puntúa cada tarjeta como `0.45 · recencia` (vida media de 14 días) + `0.25 · uso` + `0.20 · trabajo abierto` + `0.10 · fijada`. Una selección voraz empaqueta las tarjetas de mayor valor dentro del presupuesto inicial; las descartadas siguen siendo buscables. | `hafiza score [--budget N]` |
| 5 | **Divulgación progresiva** | El inicio de sesión solo inyecta un mapa de ~1,5k caracteres (título, puntuación, siguiente paso). Los agentes obtienen las tarjetas completas —desde `Threads.md` o desde los archivos— únicamente cuando las necesitan. | `hafiza map`, `hafiza open "<title>"` |
| 6 | **Edición de contexto + herramienta de memoria** | El hook `PostToolUse` contabiliza el tamaño acumulado de salida de herramientas por sesión; al llegar a 120k, 250k y 400k caracteres avisa una sola vez al agente para que persista hechos y delegue lecturas pesadas. `hafiza write` rechaza entradas sin fuente. | `hafiza write --topic T --text M --source S` |
| 7 | **Aislamiento de contexto para multiagente** | Construye un paquete de tarea de ≤1,5k caracteres únicamente con los hechos vigentes con fuente y los siguientes pasos activos relevantes, en lugar de reenviar todo el historial de la sesión al subagente. | `hafiza handoff <agent> "<task>"` |
| 8 | **Memoria paramétrica** (Titans, TTT, LoRA) | Deliberadamente **no** se entrena en los pesos del modelo (olvido catastrófico, irreversibilidad). En su lugar, exporta hechos activos verificados y libres de secretos como JSONL en formato de chat para futuros experimentos. | `hafiza export-weights [path]` |
| 9 | **Procedencia / atribución** | Cada hecho almacenado incluye fuente, autor y estado `verified` frente a `claim`; las citas se leen como «según X, en la fecha Y». Audita archivos Markdown para detectar viñetas sin fecha o sin fuente. | `hafiza sources audit [paths...]` |
| 10 | **Evaluaciones / pruebas de regresión** | `evals/calistir.py` comprueba casos de enrutamiento de skills, invariantes de instrucciones, frontmatter de `SKILL.md` y pruebas unitarias frente a una línea base, e informa de regresiones (puede disparar alertas de escritorio mediante una unidad path de systemd). Detectó 3 errores reales del enrutador en la primera ejecución y atrapó una regresión introducida por la propia corrección. | `hafiza eval [--notify] [--update-baseline]` |

### Infraestructura para agentes

Más allá de la capa de memoria, la misma CLI incluye seis herramientas operativas diseñadas para el trabajo diario multiagente:

- **Espacios de trabajo aislados (`hafiza workspace`)** — Un git worktree y una rama propios por cada carril de agente. `close --merge` se niega a fusionar si hay cambios sin confirmar y nunca elimina la rama.
- **Observabilidad local (`hafiza observe`)** — Escaneo cada hora de los registros de sesión de Claude Code, Codex y Antigravity hacia una base SQLite local: tokens por agente/modelo/skill, lecturas y escrituras de caché, tasas de error de herramientas y coste equivalente en la API de Claude a partir de los registros de coste del cliente. Probado con registros reales: 18 548 llamadas indexadas en 7,5 s.
- **Agente matutino (`hafiza morning`)** — Un temporizador a las 07:30 revisa fallos de CI en GitHub e issues abiertos en repositorios con push reciente, regresiones de evaluaciones, informe nocturno de consolidación y candidatos a lecciones; diagnostica registros de CI fallidos con un LLM opcional, abre tareas mediante tu comando configurado y envía un resumen al teléfono. Estrictamente de solo lectura respecto a GitHub.
- **Bucle de automejora (`hafiza lessons`, estilo Reflexion)** — Extrae correcciones del usuario a partir de las transcripciones (filtrando cuerpos de skills inyectados, notificaciones y notas del sistema) junto con herramientas con ≥3 errores y ≥30 % de tasa de error para generar candidatos a lecciones. El recuento pendiente aparece al iniciar sesión; el agente o el humano acepta (añade una regla con fuente) o rechaza cada elemento.
- **Mapa de código de bajo consumo de tokens (`hafiza code`)** — Definiciones de símbolos, esquemas y llamadores respaldados por ripgrep usando `ast` de Python y expresiones regulares para Kotlin, Rust, C/C++, JS/TS, Go y shell, con caché por mtime.
- **Notificaciones multicanal** — El hook `Stop` avisa a tu teléfono cuando una petición tarda ≥5 minutos, intentando primero KDE Connect, luego notificaciones de Android vía `adb` y por último `notify-send` en escritorio.

---

## Inicio rápido en 30 segundos

Prueba la CLI con el vault ficticio incluido ([demo/README.md](../../demo/README.md)) sin tocar ninguna nota real:

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza map
```

Explora más comandos de solo lectura sobre el vault de demostración:

```sh
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza ram
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza score
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza open "NotePulse"
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza sleep --dry-run
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza handoff worker "review backup"
```

---

## Instalación

Requisitos: Python 3.10+ (solo biblioteca estándar, cero paquetes pip).

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh --vault ~/notes [--systemd] [--claude-hooks]
```

- `--vault DIR` escribe `HAFIZA_VAULT` en `~/.config/hafiza/env` (plantilla: [env.example](../../env.example)).
- `--systemd` instala y habilita temporizadores de usuario en Linux: consolidación nocturna (`04:10`), resumen matutino (`07:30`) y escaneo horario de observabilidad.
- `--claude-hooks` añade los hooks `SessionStart`, `PostToolUse` y `Stop` a `~/.claude/settings.json` (guardando al lado una copia de seguridad con marca temporal).
- **Desinstalación:** `./install.sh --uninstall` elimina los archivos del programa, `~/.local/bin/hafiza` y los temporizadores de systemd, conservando tus notas, `~/.config/hafiza/env` y `~/.local/state/hafiza`.

**Notas sobre plataformas:** Los temporizadores apuntan a `systemd --user` en Linux. La CLI en sí funciona en cualquier sistema con Python 3.10+; en macOS, programa `hafiza sleep --model`, `hafiza morning` y `hafiza observe scan` mediante `launchd` o `cron`.

---

## Comandos

Cada comando, subcomando y opción funciona tanto en inglés como en turco.

| Inglés | Turco | Subcomandos y opciones clave | Propósito |
|---|---|---|---|
| `hafiza ram` | `hafiza ram` | `--drain`, `--dry-run`, `--threshold N` | Medir la presión de RAM de traspaso y paginar las tarjetas de sesión más antiguas cuando se llena |
| `hafiza write` | `hafiza yaz` | `--topic K --text M --source S [--verified] [--author A] [--date D] [--coexist]` | Añadir un hecho con fuente al almacén temporal (rechaza entradas sin fuente) |
| `hafiza facts` | `hafiza zaman` | `now [topic] [--date D]`, `history <topic>`, `search <query>`, `add`, `import [paths]` | Consultar, inspeccionar o importar hechos bitemporales |
| `hafiza sources` | `hafiza kaynak` | `audit [paths...]` | Encontrar líneas de viñeta a las que les falte fecha o fuente |
| `hafiza score` | `hafiza puan` | `[--budget N]` | Ordenar las tarjetas de `Threads.md` según la puntuación de la curva del olvido |
| `hafiza map` | `hafiza acilis` | `[--hook claude\|duz] [--budget N]` | Imprimir el mapa de divulgación progresiva con avisos de RAM y lecciones |
| `hafiza open` | `hafiza ac` | `<title fragment>` | Recuperar el texto completo de una tarjeta desde `Threads.md` o los archivos |
| `hafiza sleep` | `hafiza uyku` | `[--dry-run] [--model]` | Consolidar `Threads.md`, archivar elementos superados y generar informe de conflictos |
| `hafiza handoff` | `hafiza pano` | `<agent> "<task>" [--save] [--budget N]` | Generar un paquete de contexto aislado de ≤1,5k caracteres para otro agente |
| `hafiza export-weights` | `hafiza agirlik-veri` | `[target]` | Exportar hechos activos verificados y sin secretos como JSONL de chat (sin entrenamiento) |
| `hafiza observe` | `hafiza gozlem` | `scan`, `report [--days N] [--write]` | Indexar registros de Claude/Codex/Antigravity en SQLite e imprimir el informe de uso |
| `hafiza workspace` | `hafiza isyeri` | `open <repo> <lane>`, `list`, `close <repo> <lane> [--merge]` | Gestionar git worktrees aislados por agente |
| `hafiza code` | `hafiza kod` | `def <name>`, `callers <name>`, `outline [path]` (`--root DIR`) | Definiciones de símbolos, llamadores y esquemas con AST/regex y bajo consumo de tokens |
| `hafiza lessons` | `hafiza ders` | `list`, `write`, `accept <id> --rule R [--target dersler\|kurallar]`, `reject <id>` | Revisar y promover candidatos a lecciones extraídos de correcciones y errores |
| `hafiza morning` | `hafiza sabah` | `[--no-model]` | Revisar CI/issues de GitHub, evaluaciones, informe de consolidación, lecciones y observabilidad |
| `hafiza eval` | `hafiza eval` | `[--notify] [--update-baseline] [--json]` | Ejecutar evaluaciones de enrutamiento, instrucciones, estructura de skills y pruebas unitarias |

---

## Benchmark

Ejecutamos el mismo examen de 10 preguntas en modo de solo lectura en 10 modelos mediante Antigravity CLI:

- **Modelos probados:** Gemini 4 Hydrogen (low / medium / high), Neon (medium / high), Carbon (low / high), Orchestrator Argon, Claude Sonnet 5.5 y Claude Opus 5.5.
- **Resultado:** Todos los modelos obtuvieron **10/10** (**100/100** en total), ejecutando entre **10 y 17** comandos `hafiza` cada uno, con **cero** escrituras en el vault (verificado mediante comprobaciones de integridad de archivos).

**Advertencia honesta:** Se trata de preguntas de descubrimiento y consulta de la CLI, por lo que el 100/100 refleja un efecto techo. El examen demuestra que los agentes de programación pueden descubrir y manejar `hafiza` con fiabilidad a partir de su texto `--help` y su documentación; **no** demuestra que usar la capa de memoria mejore la tasa de éxito en tareas posteriores de programación.

Las preguntas y el evaluador automático para el vault `demo/` se encuentran en [bench/README.md](../../bench/README.md). Un conjunto más exigente de varios pasos con una pregunta trampa está en [bench/hard-questions.md](../../bench/hard-questions.md); los resultados se publicarán cuando se ejecute.

---

## Diseño de seguridad

- **Sin borrados.** Las sesiones paginadas, los pasos superados, las tarjetas en reposo y los originales previos a la condensación se anexan a archivos de archivo; los hechos reemplazados se invalidan con una marca temporal `valid-to` en vez de eliminarse.
- **Escrituras atómicas con detección de conflictos.** Cada reescritura de un archivo de traspaso calcula un hash SHA-256 al leer, guarda una copia de seguridad con marca temporal en `~/.local/state/hafiza/yedek/`, verifica que el archivo no haya cambiado de forma concurrente y lo reemplaza atómicamente mediante `os.replace`.
- **Filtrado de secretos.** Un filtro de patrones que detecta asignaciones de credenciales (`password: ...`, `token=...`) y formatos de clave (`PRIVATE KEY`, `sk-...`, `ghp_...`, `AKIA...`, `xox...`) elimina o rechaza secretos en hechos, mapas, paquetes de traspaso, informes y notificaciones.
- **Hooks con fallo abierto.** Los hooks de sesión siempre salen con código `0` para que un error en la herramienta de memoria nunca interrumpa una sesión activa de programación.
- **Consolidación con salvaguardas.** Las reescrituras de tarjetas por LLM se descartan salvo que el resultado sea más corto y conserve cada fecha, `[[link]]`, URL, fragmento de `` `code` `` y **etiqueta de campo en negrita**. Las tarjetas fijadas nunca se modifican.
- **Agente matutino de solo lectura.** `hafiza morning` inspecciona ejecuciones de CI e issues de GitHub sin hacer nunca push de commits, abrir pull requests ni publicar comentarios.

---

## Limitaciones

- **Idioma de salida de la CLI:** Los mensajes impresos y los encabezados de los informes están actualmente en turco (todos los comandos, subcomandos y opciones aceptan alias en inglés). Las PR de localización son bienvenidas.
- **Grafo JSONL plano:** Los hechos temporales residen en un archivo JSONL de solo anexado, no en una base de datos de grafos.
- **Sin LSP:** `hafiza code` construye un mapa de símbolos en caché usando `ast` de Python, expresiones regulares por lenguaje y `ripgrep`; no realiza resolución completa de tipos.
- **Hooks listos solo para Claude Code:** La integración automática de hooks viene preparada para Claude Code (`./install.sh --claude-hooks`). Otros agentes (Codex, Gemini/Antigravity, etc.) invocan directamente la CLI `hafiza` mediante instrucciones en `AGENTS.md`.
- **Programación centrada en Linux:** Los temporizadores incluidos utilizan `systemd --user`; en macOS es necesario configurar `launchd` o `cron`.

---

## Hoja de ruta

- Mensajes de salida de la CLI localizados (primero en inglés y después en otros idiomas).
- Plantillas de hooks para otros entornos de agentes más allá de Claude Code.
- Benchmarks posteriores de resolución de tareas y eficiencia de tokens más allá del descubrimiento de consulta.
- Plantillas plist de `launchd` listas para macOS destinadas a la consolidación programada, la observabilidad y los resúmenes matutinos.

---

## Notas del proyecto

Construido en una noche por un solo desarrollador orquestando un pequeño equipo de agentes de programación (Claude como líder escribiendo pruebas y revisando, y modelos Gemini implementando módulos en carriles paralelos). El código base suma ~6 000 líneas (pruebas incluidas) de biblioteca estándar pura de Python 3.10+ repartidas en pequeños módulos de propósito único, cubiertos por 70 pruebas unitarias que se ejecutan en GitHub Actions con Python 3.10–3.13.

Las contribuciones son bienvenidas — consulta [CONTRIBUTING.md](../../CONTRIBUTING.md) y [docs/ARCHITECTURE.md](../ARCHITECTURE.md). Licenciado bajo [MIT](../../LICENSE).
