<p align="center">
  <a href="../../README.md">English</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <strong>Deutsch</strong> ·
  <a href="README.es.md">Español</a> ·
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
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](../../docs/ARCHITECTURE.md)

Eine lokale, abhängigkeitsfreie Speicher- und Infrastrukturschicht für CLI-Coding-Agents auf Basis einfacher Markdown-Dateien.

Funktioniert mit Claude Code, Codex, Gemini/Antigravity sowie jedem anderen CLI-Agenten, der einen Markdown-Vault (wie Obsidian) liest und schreibt. Der CLI-Befehl lautet `hafiza` (türkisch für „Gedächtnis“); jeder Befehl, jeder Unterbefehl und jedes Flag besitzt einen englischen Alias.

---

## Warum

Beim Einsatz in realen Projekten über mehrere Wochen hinweg zeigen Coding-Agents immer wieder drei typische Ausfallmuster:

1. **Agents vergessen.** Jede neue Sitzung startet kalt, sofern man ihr nicht manuell frühere Entscheidungen, offene Themenstränge und Rahmenbedingungen mitgibt.
2. **Kontextfenster laufen voll.** Tool-Ausgaben und lange Übergabedateien zehren das Token-Budget auf, bis das Modell die eigentliche Aufgabe aus den Augen verliert.
3. **Notizen veralten.** In Markdown-Vaults sammeln sich überholte Schritte, widersprüchliche Fakten und unbelegte Behauptungen an, denen weder Mensch noch Agent vertrauen können.

`layered-agent-memory` behandelt zwei kompakte Markdown-Übergabedateien – `Threads.md` (aktive Themen als `### Title`-Karten unter `## Active Threads`) und `Last-Session.md` (Sitzungskarten als `## YYYY-MM-DD HH:MM · label · id`) – als begrenzten Arbeitsspeicher („RAM“), während Verläufe archiviert, bitemporale Fakten verfolgt, Relevanz bewertet und Subagenten-Kontexte auf der Festplatte isoliert werden.

---

## Architekturübersicht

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

Eine Aufschlüsselung nach Modulen und Datendateien findet sich in [docs/ARCHITECTURE.md](../../docs/ARCHITECTURE.md).

---

## Zehn Memory-Konzepte, konkret umgesetzt

| # | Konzept / Fachbegriff | Umsetzung | Befehl |
|---|---|---|---|
| 1 | **Hierarchischer Speicher / Virtueller Kontext** (MemGPT, Letta) | Kontext = RAM, Vault = Festplatte. Misst den Übergabe-Speicherdruck; ab über 85 % weist der Session-Start-Hook den Agenten an, Speicher freizugeben. Die ältesten Karten aus `Last-Session.md` werden wortgetreu in monatliche Archivdateien ausgelagert. Gemessene Reduktion: 95 % → 76 %. | `hafiza ram [--drain]` |
| 2 | **Sleep-Time-Compute / Gedächtniskonsolidierung** | Ein Timer um 04:10 Uhr archiviert überholte Schritte und verdichtet lange Karten mit einem beliebigen CLI-LLM (`HAFIZA_MODEL_KOMUT`). Ein Guardrail akzeptiert eine Neufassung nur dann, wenn sie kürzer ist und sämtliche Datumsangaben, `[[link]]`, URLs, `` `code` ``-Abschnitte sowie **fette Feldbezeichnungen** bewahrt; andernfalls bleibt das Original erhalten. Angeheftete Karten werden nie umgeschrieben; Originale wandern nach `Arşiv/Threads-uyku.md`. | `hafiza sleep [--dry-run] [--model]` |
| 3 | **Temporaler Wissensgraph** (Zep / Graphiti, bitemporal) | Append-only-JSONL-Datei für Fakten mit `valid-from` und `valid-to`. Neue Fakten setzen überholte Einträge auf ungültig, statt sie zu löschen. Unterstützt Zeitpunkt-Abfragen (`--date 2026-11-01`), vollständige Historie, Suche sowie den Import datierter Aufzählungspunkte aus `Threads.md`. | `hafiza facts now\|history\|search\|add\|import` |
| 4 | **Vergessenskurve / Bewerteter Speicher** (Ebbinghaus; Generative Agents) | Bewertet jede Karte nach `0.45 · Aktualität` (14 Tage Halbwertszeit) + `0.25 · Nutzung` + `0.20 · offene Aufgaben` + `0.10 · angeheftet`. Eine Greedy-Auswahl packt die wertvollsten Karten in das Startbudget; verworfene Karten bleiben durchsuchbar. | `hafiza score [--budget N]` |
| 5 | **Progressive Offenlegung (Progressive Disclosure)** | Beim Sitzungsstart wird lediglich eine ~1,5k-Zeichen-Übersicht injiziert (Titel, Score, nächster Schritt). Vollständige Karten laden Agents – aus `Threads.md` oder Archiven – nur bei Bedarf nach. | `hafiza map`, `hafiza open "<title>"` |
| 6 | **Kontextbereinigung + Memory-Tool** | Der `PostToolUse`-Hook verfolgt die kumulierte Größe der Tool-Ausgaben pro Sitzung; bei 120k, 250k und 400k Zeichen fordert er den Agenten einmalig auf, Fakten zu persistieren und umfangreiche Lesevorgänge zu delegieren. `hafiza write` weist Einträge ohne Quellenangabe ab. | `hafiza write --topic T --text M --source S` |
| 7 | **Kontextisolation für Multi-Agent-Systeme** | Erstellt ein höchstens 1,5k Zeichen langes Aufgabenpaket, das nur relevante, aktuelle, mit Quelle belegte Fakten und aktive nächste Schritte enthält, statt die gesamte Sitzungshistorie an einen Subagenten weiterzureichen. | `hafiza handoff <agent> "<task>"` |
| 8 | **Parametrisches Gedächtnis** (Titans, TTT, LoRA) | Wird bewusst **nicht** in Modellgewichte eintrainiert (katastrophales Vergessen, Irreversibilität). Stattdessen werden verifizierte, geheimnisfreie aktive Fakten als JSONL im Chat-Format für spätere Experimente exportiert. | `hafiza export-weights [path]` |
| 9 | **Provenienz / Quellenangabe** | Jeder gespeicherte Fakt trägt Quelle, Autor und den Status `verified` vs. `claim`; Zitate lauten sinngemäß „laut X, am Datum Y“. Prüft Markdown-Dateien auf undatierte oder quellenlose Aufzählungszeilen. | `hafiza sources audit [paths...]` |
| 10 | **Evals / Regressionstests** | `evals/calistir.py` prüft Skill-Routing-Fälle, Instruktions-Invarianten, `SKILL.md`-Frontmatter und Unit-Tests gegen eine Baseline und meldet Regressionen (kann Desktop-Benachrichtigungen über eine systemd-Path-Unit auslösen). Hat beim ersten Lauf 3 echte Router-Bugs gefunden und eine durch den Fix entstandene Regression abgefangen. | `hafiza eval [--notify] [--update-baseline]` |

### Agent-Infrastruktur

Über die Speicherschicht hinaus bringt dieselbe CLI sechs operative Werkzeuge für den täglichen Multi-Agent-Einsatz mit:

- **Isolierte Arbeitsbereiche (`hafiza workspace`)** — Ein Git-Worktree und ein Branch pro Agenten-Spur. `close --merge` verweigert den Merge bei ungesicherten Änderungen und löscht den Branch niemals.
- **Lokale Observability (`hafiza observe`)** — Stündlicher Scan von Claude-Code-, Codex- und Antigravity-Sitzungslogs in eine lokale SQLite-Datenbank: Tokens pro Agent/Modell/Skill, Cache-Reads/-Writes, Tool-Fehlerraten sowie Claude-API-äquivalente Kosten aus den Client-Kostendaten. Auf realen Logs gemessen: 18.548 Aufrufe in 7,5 s indiziert.
- **Morgen-Agent (`hafiza morning`)** — Ein Timer um 07:30 Uhr prüft GitHub-CI-Fehler und offene Issues über kürzlich gepushte Repositories, Eval-Regressionen, den nächtlichen Sleep-Bericht und Lektionskandidaten; diagnostiziert fehlgeschlagene CI-Logs optional per LLM, legt über den konfigurierten Befehl Aufgaben an und sendet eine Zusammenfassung ans Smartphone. Strikt schreibgeschützt gegenüber GitHub.
- **Selbstverbessernde Schleife (`hafiza lessons`, im Stil von Reflexion)** — Extrahiert Benutzerkorrekturen aus Transkripten (unter Herausfilterung injizierter Skill-Inhalte, Benachrichtigungen und Systemnotizen) sowie Tools mit ≥ 3 Fehlern und ≥ 30 % Fehlerquote als Lektionskandidaten. Die Anzahl offener Kandidaten erscheint beim Sitzungsstart; Agent oder Mensch können jeden Punkt annehmen (fügt eine belegte Regel hinzu) oder ablehnen.
- **Token-sparende Code-Karte (`hafiza code`)** — Symboldefinitionen, Gliederungen (Outlines) und ripgrep-gestützte Aufrufer-Suchen auf Basis von Python `ast` und Regex-Mustern für Kotlin, Rust, C/C++, JS/TS, Go und Shell, inklusive mtime-Caching.
- **Mehrkanal-Benachrichtigungen** — Der `Stop`-Hook benachrichtigt dein Smartphone, sobald ein Prompt ≥ 5 Minuten dauert: zuerst über KDE Connect, dann über `adb`-Android-Benachrichtigungen und schließlich per Desktop-`notify-send`.

---

## 30-Sekunden-Schnellstart

Teste die CLI direkt mit dem mitgelieferten fiktiven Vault ([demo/README.md](../../demo/README.md)), ohne echte Notizen anzurühren:

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza map
```

Weitere schreibgeschützte Befehle gegen den Demo-Vault ausprobieren:

```sh
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza ram
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza score
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza open "NotePulse"
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza sleep --dry-run
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza handoff worker "review backup"
```

---

## Installation

Voraussetzungen: Python 3.10+ (ausschließlich Standardbibliothek, null pip-Pakete).

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh --vault ~/notes [--systemd] [--claude-hooks]
```

- `--vault DIR` schreibt `HAFIZA_VAULT` in `~/.config/hafiza/env` (Vorlage: [env.example](../../env.example)).
- `--systemd` installiert und aktiviert Linux-User-Timer: nächtliche Konsolidierung (`04:10`), Morgenbericht (`07:30`) und stündlichen Observability-Scan.
- `--claude-hooks` trägt die Hooks `SessionStart`, `PostToolUse` und `Stop` in `~/.claude/settings.json` ein (und legt daneben ein Backup mit Zeitstempel ab).
- **Deinstallation:** `./install.sh --uninstall` entfernt Programmdateien, `~/.local/bin/hafiza` und systemd-Timer, behält aber deine Notizen, `~/.config/hafiza/env` und `~/.local/state/hafiza`.

**Plattformhinweise:** Die Timer zielen auf Linux `systemd --user`. Die CLI selbst läuft überall dort, wo Python 3.10+ läuft; unter macOS lassen sich `hafiza sleep --model`, `hafiza morning` und `hafiza observe scan` per `launchd` oder `cron` einplanen.

---

## Befehle

Jeder Befehl, jeder Unterbefehl und jedes Flag funktioniert sowohl auf Englisch als auch auf Türkisch.

| Englisch | Türkisch | Wichtige Unterbefehle & Flags | Zweck |
|---|---|---|---|
| `hafiza ram` | `hafiza ram` | `--drain`, `--dry-run`, `--threshold N` | Übergabe-RAM-Auslastung messen; älteste Sitzungskarten bei Vollstand auslagern |
| `hafiza write` | `hafiza yaz` | `--topic K --text M --source S [--verified] [--author A] [--date D] [--coexist]` | Belegten Fakt an den Temporalspeicher anhängen (lehnt Eingaben ohne Quelle ab) |
| `hafiza facts` | `hafiza zaman` | `now [topic] [--date D]`, `history <topic>`, `search <query>`, `add`, `import [paths]` | Bitemporale Fakten abfragen, prüfen oder importieren |
| `hafiza sources` | `hafiza kaynak` | `audit [paths...]` | Aufzählungszeilen ohne Datum oder Quelle aufspüren |
| `hafiza score` | `hafiza puan` | `[--budget N]` | Karten in `Threads.md` nach Vergessenskurven-Score sortieren |
| `hafiza map` | `hafiza acilis` | `[--hook claude\|duz] [--budget N]` | Progressive-Disclosure-Übersicht samt RAM- und Lektionshinweisen ausgeben |
| `hafiza open` | `hafiza ac` | `<title fragment>` | Vollständigen Kartentext aus `Threads.md` oder Archiven abrufen |
| `hafiza sleep` | `hafiza uyku` | `[--dry-run] [--model]` | `Threads.md` konsolidieren, überholte Punkte archivieren, Konfliktbericht schreiben |
| `hafiza handoff` | `hafiza pano` | `<agent> "<task>" [--save] [--budget N]` | Isoliertes Kontextpaket (≤ 1,5k Zeichen) für einen anderen Agenten erzeugen |
| `hafiza export-weights` | `hafiza agirlik-veri` | `[target]` | Verifizierte, geheimnisfreie aktive Fakten als Chat-JSONL exportieren (kein Training) |
| `hafiza observe` | `hafiza gozlem` | `scan`, `report [--days N] [--write]` | Claude-/Codex-/Antigravity-Logs in SQLite indizieren und Nutzungsbericht ausgeben |
| `hafiza workspace` | `hafiza isyeri` | `open <repo> <lane>`, `list`, `close <repo> <lane> [--merge]` | Isolierte Git-Worktrees pro Agent verwalten |
| `hafiza code` | `hafiza kod` | `def <name>`, `callers <name>`, `outline [path]` (`--root DIR`) | Token-sparende AST-/Regex-Symboldefinitionen, Aufrufer und Gliederungen |
| `hafiza lessons` | `hafiza ders` | `list`, `write`, `accept <id> --rule R [--target dersler\|kurallar]`, `reject <id>` | Extrahierte Korrektur- und Fehler-Lektionskandidaten prüfen und übernehmen |
| `hafiza morning` | `hafiza sabah` | `[--no-model]` | GitHub-CI/-Issues, Evals, Sleep-Bericht, Lektionen und Observability prüfen |
| `hafiza eval` | `hafiza eval` | `[--notify] [--update-baseline] [--json]` | Routing-, Instruktions-, Skill-Struktur- und Unit-Test-Evals ausführen |

---

## Benchmark

Wir haben denselben schreibgeschützten 10-Fragen-Test über die Antigravity CLI auf 10 Modellen ausgeführt:

- **Getestete Modelle:** Gemini 4 Hydrogen (low / medium / high), Neon (medium / high), Carbon (low / high), Orchestrator Argon, Claude Sonnet 5.5 und Claude Opus 5.5.
- **Ergebnis:** Jedes Modell erreichte **10/10** (**100/100** insgesamt), führte jeweils **10–17** `hafiza`-Befehle aus und nahm **null** Schreibzugriffe auf den Vault vor (verifiziert per Datei-Integritätsprüfung).

**Ehrliche Einschränkung:** Hierbei handelt es sich um Discovery-Fragen im Nachschlage-Stil, sodass 100/100 einen Deckeneffekt widerspiegeln. Der Test zeigt, dass Coding-Agents `hafiza` zuverlässig anhand seines `--help`-Texts und der Dokumentation entdecken und bedienen können; er beweist **nicht**, dass der Einsatz der Speicherschicht den Erfolg bei nachgelagerten Programmieraufgaben erhöht.

Die Fragen und der automatische Bewerter für den `demo/`-Vault liegen in [bench/README.md](../../bench/README.md). Ein anspruchsvollerer mehrstufiger Fragensatz mit einer Fangfrage befindet sich in [bench/hard-questions.md](../../bench/hard-questions.md); Ergebnisse werden nach dem Durchlauf veröffentlicht.

---

## Sicherheitsdesign

- **Kein Löschen.** Ausgelagerte Sitzungen, überholte Schritte, schlafende Karten und Originale vor der Verdichtung werden an Archivdateien angehängt; ersetzte Fakten werden mit einem `valid-to`-Zeitstempel als ungültig markiert statt gelöscht.
- **Atomares Schreiben mit Konflikterkennung.** Jede Aktualisierung einer Übergabedatei berechnet beim Lesen einen SHA-256-Hash, schreibt ein zeitgestempeltes Backup unter `~/.local/state/hafiza/yedek/`, prüft, ob die Datei nicht zwischenzeitlich verändert wurde, und ersetzt sie atomar per `os.replace`.
- **Geheimnis-Filterung.** Ein Musterfilter für Zugangsdaten-Zuweisungen (`password: ...`, `token=...`) und Schlüsselformate (`PRIVATE KEY`, `sk-...`, `ghp_...`, `AKIA...`, `xox...`) entfernt oder blockiert Geheimnisse in Fakten, Karten, Übergabepaketen, Berichten und Benachrichtigungen.
- **Fail-open-Hooks.** Sitzungs-Hooks beenden sich immer mit Exit-Code `0`, sodass ein Fehler im Memory-Tool niemals eine laufende Coding-Sitzung zum Absturz bringt.
- **Abgesicherte Konsolidierung.** LLM-Neufassungen von Karten werden verworfen, sofern das Ergebnis nicht kürzer ist und nicht jedes Datum, jedes `[[link]]`, jede URL, jeden `` `code` ``-Abschnitt sowie jede **fette Feldbezeichnung** erhält. Angeheftete Karten werden niemals verändert.
- **Schreibgeschützter Morgen-Agent.** `hafiza morning` inspiziert GitHub-CI-Läufe und Issues, ohne jemals Commits zu pushen, Pull Requests zu eröffnen oder Kommentare zu posten.

---

## Einschränkungen

- **Ausgabesprache der CLI:** Ausgegebene Meldungen und Berichtsüberschriften sind derzeit auf Türkisch (alle Befehle, Unterbefehle und Flags akzeptieren englische Aliase). Pull Requests zur Lokalisierung sind willkommen.
- **Flacher JSONL-Graph:** Temporale Fakten liegen in einer Append-only-JSONL-Datei und nicht in einer Graphdatenbank.
- **Kein LSP:** `hafiza code` erstellt eine gecachte Symbolkarte mittels Python `ast`, Sprach-Regexen und `ripgrep`; eine vollständige Typauflösung erfolgt nicht.
- **Vorerst nur Hooks für Claude Code:** Vorgefertigte Hook-Einbindung wird für Claude Code mitgeliefert (`./install.sh --claude-hooks`). Andere Agents (Codex, Gemini/Antigravity usw.) rufen die `hafiza`-CLI direkt gemäß den Anweisungen in `AGENTS.md` auf.
- **Linux-first-Zeitplanung:** Die mitgelieferten Timer nutzen `systemd --user`; unter macOS sind `launchd` oder `cron` nötig.

---

## Roadmap

- Lokalisierte CLI-Ausgaben (zuerst Englisch, danach weitere Sprachen).
- Hook-Vorlagen für weitere Agent-Harnesses über Claude Code hinaus.
- Benchmarks für nachgelagerte Aufgabenerledigung und Token-Effizienz über reine Discovery-Tests hinaus.
- Einsatzbereite macOS-`launchd`-Plist-Vorlagen für geplante Konsolidierung, Observability und Morgenberichte.

---

## Projektnotizen

In einer Nacht von einem einzelnen Entwickler gebaut, der ein kleines Team aus Coding-Agents orchestrierte (Claude als Lead für Tests und Code-Reviews, Gemini-Modelle für die parallele Implementierung der Module). Die Codebasis umfasst rund 6.000 Zeilen (inklusive Tests) reines Python 3.10+ aus der Standardbibliothek, aufgeteilt in kleine, klar abgegrenzte Module, abgesichert durch 70 Unit-Tests, die über GitHub Actions unter Python 3.10–3.13 laufen.

Beiträge sind willkommen — siehe [CONTRIBUTING.md](../../CONTRIBUTING.md) und [docs/ARCHITECTURE.md](../../docs/ARCHITECTURE.md). Lizenziert unter [MIT](../../LICENSE).
