<p align="center">
  <a href="../../README.md">English</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.es.md">Español</a> ·
  <strong>Français</strong> ·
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

Une couche de mémoire et d'infrastructure locale, sans aucune dépendance, destinée aux agents de développement en ligne de commande et adossée à de simples fichiers Markdown.

Fonctionne avec Claude Code, Codex, Gemini/Antigravity ou tout autre agent CLI capable de lire et d'écrire un coffre Markdown (tel qu'Obsidian). La commande CLI s'appelle `hafiza` (« mémoire » en turc) ; chaque commande, sous-commande et option possède un alias en anglais.

---

## Pourquoi

Utilisés pendant plusieurs semaines sur de vrais projets, les agents de développement présentent trois modes de défaillance récurrents :

1. **Les agents oublient.** Chaque nouvelle session démarre à froid, à moins qu'on ne lui fournisse les décisions antérieures, les fils en cours et les contraintes.
2. **Les fenêtres de contexte saturent.** Les sorties d'outils et les longs fichiers de relais consomment le budget de jetons jusqu'à ce que le modèle perde le fil de la tâche principale.
3. **Les notes se dégradent.** Les coffres Markdown accumulent des étapes obsolètes, des faits contradictoires et des affirmations non sourcées auxquels ni les humains ni les agents ne peuvent se fier.

`layered-agent-memory` traite deux petits fichiers de relais Markdown — `Threads.md` (sujets actifs sous forme de cartes `### Title` dans `## Active Threads`) et `Last-Session.md` (cartes de session au format `## YYYY-MM-DD HH:MM · label · id`) — comme une mémoire vive bornée (« RAM »), tout en archivant l'historique sur disque, en suivant des faits bitemporels, en calculant des scores de pertinence et en isolant le contexte des sous-agents.

---

## Vue d'ensemble de l'architecture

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

Pour un détail module par module et fichier par fichier, consultez [docs/ARCHITECTURE.md](../../docs/ARCHITECTURE.md).

---

## Dix concepts de mémoire, mis en œuvre

| # | Concept / Terme de référence | Implémentation | Commande |
|---|---|---|---|
| 1 | **Mémoire hiérarchique / contexte virtuel** (MemGPT, Letta) | Contexte = RAM, coffre = disque. Mesure la pression de la mémoire de relais ; au-delà de 85 %, le hook de démarrage demande à l'agent de purger. Les plus anciennes cartes de `Last-Session.md` sont déchargées mot pour mot vers des fichiers d'archives mensuels. Réduction mesurée : 95 % → 76 %. | `hafiza ram [--drain]` |
| 2 | **Calcul pendant le sommeil / consolidation mémorielle** | Une tâche planifiée à 04 h 10 archive les étapes obsolètes et condense les cartes longues à l'aide de n'importe quel LLM en CLI (`HAFIZA_MODEL_KOMUT`). Un garde-fou n'accepte une réécriture que si elle est plus courte et conserve chaque date, `[[link]]`, URL, bloc `` `code` `` et **libellé de champ en gras** ; sinon, l'original reste intact. Les cartes épinglées ne sont jamais réécrites ; les originaux vont dans `Arşiv/Threads-uyku.md`. | `hafiza sleep [--dry-run] [--model]` |
| 3 | **Graphe de connaissances temporel** (Zep / Graphiti, bitemporel) | Fichier JSONL en ajout seul stockant des faits avec `valid-from` et `valid-to`. Les nouveaux faits invalident ceux qu'ils remplacent au lieu de les supprimer. Prend en charge les requêtes à un instant T (`--date 2026-11-01`), l'historique complet, la recherche et l'import de puces datées depuis `Threads.md`. | `hafiza facts now\|history\|search\|add\|import` |
| 4 | **Courbe d'oubli / mémoire pondérée** (Ebbinghaus ; Generative Agents) | Attribue à chaque carte le score `0.45 · récence` (demi-vie de 14 jours) + `0.25 · utilisation` + `0.20 · travail ouvert` + `0.10 · épinglé`. Une sélection gloutonne place les cartes à plus forte valeur dans le budget d'ouverture ; les cartes écartées restent interrogeables. | `hafiza score [--budget N]` |
| 5 | **Divulgation progressive** | Le démarrage de session n'injecte qu'une carte synthétique d'environ 1,5k caractères (titre, score, prochaine étape). Les agents ne chargent les cartes complètes — depuis `Threads.md` ou les archives — qu'en cas de besoin. | `hafiza map`, `hafiza open "<title>"` |
| 6 | **Édition de contexte + outil de mémoire** | Le hook `PostToolUse` suit la taille cumulée des sorties d'outils par session ; à 120k, 250k et 400k caractères, il invite une fois l'agent à persister les faits et à déléguer les lectures lourdes. `hafiza write` refuse toute entrée dépourvue de source. | `hafiza write --topic T --text M --source S` |
| 7 | **Isolation du contexte pour le multi-agent** | Construit un paquet de tâche ≤ 1,5k caractères ne contenant que les faits sourcés actuels pertinents et les prochaines étapes actives, au lieu de transmettre tout l'historique de session à un sous-agent. | `hafiza handoff <agent> "<task>"` |
| 8 | **Mémoire paramétrique** (Titans, TTT, LoRA) | Volontairement **non** entraînée dans les poids du modèle (oubli catastrophique, irréversibilité). À la place, exporte les faits actifs vérifiés et exempts de secrets au format JSONL de type chat pour de futures expériences. | `hafiza export-weights [path]` |
| 9 | **Provenance / attribution** | Chaque fait stocké porte une source, un auteur et un statut `verified` ou `claim` ; les citations se lisent « selon X, à la date Y ». Audite les fichiers Markdown pour repérer les lignes à puces sans date ni source. | `hafiza sources audit [paths...]` |
| 10 | **Évaluations / tests de non-régression** | `evals/calistir.py` vérifie le routage des skills, les invariants d'instructions, le frontmatter `SKILL.md` et les tests unitaires par rapport à une référence, et signale les régressions (peut déclencher des alertes bureau via une unité systemd path). A permis de trouver 3 vrais bugs de routeur dès la première exécution et d'intercepter une régression introduite par le correctif. | `hafiza eval [--notify] [--update-baseline]` |

### Infrastructure pour agents

Au-delà de la couche de mémoire, la même CLI embarque six outils opérationnels conçus pour le travail quotidien multi-agent :

- **Espaces de travail isolés (`hafiza workspace`)** — Un git worktree et une branche par voie d'agent. `close --merge` refuse de fusionner en cas de modifications non validées et ne supprime jamais la branche.
- **Observabilité locale (`hafiza observe`)** — Analyse horaire des journaux de session Claude Code, Codex et Antigravity dans une base SQLite locale : jetons par agent/modèle/skill, lectures/écritures de cache, taux d'erreur des outils et coût équivalent API Claude issu des relevés clients. Mesuré sur des journaux réels : 18 548 appels indexés en 7,5 s.
- **Agent matinal (`hafiza morning`)** — Une tâche à 07 h 30 inspecte les échecs CI GitHub et les issues ouvertes sur les dépôts récemment poussés, les régressions d'évals, le rapport de sommeil nocturne et les candidats de leçons ; diagnostique les logs CI en échec à l'aide d'un LLM optionnel, crée des tâches via votre commande configurée et envoie un résumé sur téléphone. Strictement en lecture seule envers GitHub.
- **Boucle d'auto-amélioration (`hafiza lessons`, façon Reflexion)** — Extrait les corrections utilisateur depuis les transcriptions (en filtrant les corps de skills injectés, notifications et notes système) ainsi que les outils ayant ≥ 3 erreurs et ≥ 30 % de taux d'erreur en candidats de leçons. Le nombre en attente s'affiche au début de session ; l'agent ou l'humain accepte (ajoute une règle sourcée) ou rejette chaque élément.
- **Carte de code économe en jetons (`hafiza code`)** — Définitions de symboles, plans de fichiers (outlines) et appelants via ripgrep, en s'appuyant sur `ast` Python et des expressions régulières pour Kotlin, Rust, C/C++, JS/TS, Go et shell, avec mise en cache par mtime.
- **Notifications multicanaux** — Le hook `Stop` avertit votre téléphone lorsqu'un prompt dure ≥ 5 minutes, en essayant d'abord KDE Connect, puis les notifications Android via `adb`, puis `notify-send` sur le bureau.

---

## Démarrage rapide en 30 secondes

Essayez la CLI sur le coffre fictif fourni ([demo/README.md](../../demo/README.md)) sans toucher à aucune de vos vraies notes :

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza map
```

Explorez d'autres commandes en lecture seule sur le coffre de démonstration :

```sh
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza ram
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza score
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza open "NotePulse"
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza sleep --dry-run
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza handoff worker "review backup"
```

---

## Installation

Prérequis : Python 3.10+ (bibliothèque standard uniquement, aucun paquet pip).

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh --vault ~/notes [--systemd] [--claude-hooks]
```

- `--vault DIR` écrit `HAFIZA_VAULT` dans `~/.config/hafiza/env` (modèle : [env.example](../../env.example)).
- `--systemd` installe et active des timers utilisateur Linux : consolidation nocturne (`04:10`), briefing matinal (`07:30`) et analyse horaire d'observabilité.
- `--claude-hooks` ajoute les hooks `SessionStart`, `PostToolUse` et `Stop` à `~/.claude/settings.json` (en enregistrant une sauvegarde horodatée juste à côté).
- **Désinstallation :** `./install.sh --uninstall` supprime les fichiers du programme, `~/.local/bin/hafiza` et les timers systemd tout en conservant vos notes, `~/.config/hafiza/env` et `~/.local/state/hafiza`.

**Notes sur les plateformes :** Les timers ciblent `systemd --user` sous Linux. La CLI elle-même fonctionne partout où Python 3.10+ tourne ; sur macOS, planifiez `hafiza sleep --model`, `hafiza morning` et `hafiza observe scan` avec `launchd` ou `cron`.

---

## Commandes

Chaque commande, sous-commande et option fonctionne aussi bien en anglais qu'en turc.

| Anglais | Turc | Principales sous-commandes & options | Rôle |
|---|---|---|---|
| `hafiza ram` | `hafiza ram` | `--drain`, `--dry-run`, `--threshold N` | Mesurer la pression de la RAM de relais ; archiver les plus anciennes cartes si plein |
| `hafiza write` | `hafiza yaz` | `--topic K --text M --source S [--verified] [--author A] [--date D] [--coexist]` | Ajouter un fait sourcé au stockage temporel (refuse les entrées sans source) |
| `hafiza facts` | `hafiza zaman` | `now [topic] [--date D]`, `history <topic>`, `search <query>`, `add`, `import [paths]` | Interroger, inspecter ou importer des faits bitemporels |
| `hafiza sources` | `hafiza kaynak` | `audit [paths...]` | Trouver les puces dépourvues de date ou de source |
| `hafiza score` | `hafiza puan` | `[--budget N]` | Classer les cartes de `Threads.md` selon le score de la courbe d'oubli |
| `hafiza map` | `hafiza acilis` | `[--hook claude\|duz] [--budget N]` | Afficher la carte à divulgation progressive avec les alertes RAM et leçons |
| `hafiza open` | `hafiza ac` | `<title fragment>` | Récupérer le texte complet d'une carte depuis `Threads.md` ou les archives |
| `hafiza sleep` | `hafiza uyku` | `[--dry-run] [--model]` | Consolider `Threads.md`, archiver les éléments remplacés, rédiger le rapport de conflits |
| `hafiza handoff` | `hafiza pano` | `<agent> "<task>" [--save] [--budget N]` | Générer un paquet de contexte isolé ≤ 1,5k caractères pour un autre agent |
| `hafiza export-weights` | `hafiza agirlik-veri` | `[target]` | Exporter les faits actifs vérifiés et sans secrets en JSONL chat (sans entraînement) |
| `hafiza observe` | `hafiza gozlem` | `scan`, `report [--days N] [--write]` | Indexer les journaux Claude/Codex/Antigravity dans SQLite et afficher le rapport d'usage |
| `hafiza workspace` | `hafiza isyeri` | `open <repo> <lane>`, `list`, `close <repo> <lane> [--merge]` | Gérer des git worktrees isolés par agent |
| `hafiza code` | `hafiza kod` | `def <name>`, `callers <name>`, `outline [path]` (`--root DIR`) | Définitions de symboles, appelants et plans AST/regex économes en jetons |
| `hafiza lessons` | `hafiza ders` | `list`, `write`, `accept <id> --rule R [--target dersler\|kurallar]`, `reject <id>` | Examiner et promouvoir les candidats de leçons issus de corrections/erreurs |
| `hafiza morning` | `hafiza sabah` | `[--no-model]` | Analyser CI/issues GitHub, évals, rapport de sommeil, leçons et observabilité |
| `hafiza eval` | `hafiza eval` | `[--notify] [--update-baseline] [--json]` | Exécuter les évals de routage, instructions, structure des skills et tests unitaires |

---

## Benchmark

Nous avons exécuté le même examen de 10 questions en lecture seule sur 10 modèles via l'Antigravity CLI :

- **Modèles testés :** Gemini 4 Hydrogen (low / medium / high), Neon (medium / high), Carbon (low / high), Orchestrator Argon, Claude Sonnet 5.5 et Claude Opus 5.5.
- **Résultat :** Chaque modèle a obtenu **10/10** (**100/100** au total), en exécutant **10–17** commandes `hafiza` chacun, avec **zéro** écriture dans le coffre (vérifié par contrôles d'intégrité des fichiers).

**Mise en garde honnête :** Il s'agit de questions de découverte CLI de type consultation, de sorte que 100/100 reflète un effet plafond. L'examen montre que les agents de code savent découvrir et utiliser `hafiza` de manière fiable à partir de son texte `--help` et de sa documentation ; il ne prouve **pas** que l'utilisation de la couche mémoire améliore la réussite sur des tâches de développement en aval.

Les questions et l'évaluateur automatisé pour le coffre `demo/` se trouvent dans [bench/README.md](../../bench/README.md). Une série plus difficile en plusieurs étapes avec une question piège figure dans [bench/hard-questions.md](../../bench/hard-questions.md) ; les résultats seront publiés une fois exécutés.

---

## Conception axée sur la sécurité

- **Aucune suppression.** Les sessions déchargées, les étapes obsolètes, les cartes mises en sommeil et les originaux avant condensation sont ajoutés aux fichiers d'archives ; les faits remplacés sont invalidés par un horodatage `valid-to` plutôt que supprimés.
- **Écritures atomiques avec détection de conflits.** Chaque réécriture d'un fichier de relais calcule un condensat SHA-256 à la lecture, enregistre une sauvegarde horodatée sous `~/.local/state/hafiza/yedek/`, vérifie que le fichier n'a pas changé entre-temps, puis le remplace atomiquement via `os.replace`.
- **Filtrage des secrets.** Un filtre à motifs détectant les affectations d'identifiants (`password: ...`, `token=...`) et les formats de clés (`PRIVATE KEY`, `sk-...`, `ghp_...`, `AKIA...`, `xox...`) supprime ou rejette les secrets dans les faits, cartes, paquets de relais, rapports et notifications.
- **Hooks à tolérance de panne (fail-open).** Les hooks de session renvoient toujours le code de sortie `0` afin qu'une erreur de l'outil mémoire ne plante jamais une session de développement active.
- **Consolidation encadrée par garde-fous.** Les réécritures de cartes par LLM sont rejetées à moins que le résultat ne soit plus court et ne préserve chaque date, chaque `[[link]]`, chaque URL, chaque bloc `` `code` `` et chaque **libellé de champ en gras**. Les cartes épinglées ne sont jamais modifiées.
- **Agent matinal en lecture seule.** `hafiza morning` inspecte les exécutions CI et les issues GitHub sans jamais pousser de commits, ouvrir de pull requests ni publier de commentaires.

---

## Limites

- **Langue de sortie de la CLI :** Les messages affichés et les en-têtes de rapports sont actuellement en turc (toutes les commandes, sous-commandes et options acceptent des alias en anglais). Les PR de localisation sont les bienvenues.
- **Graphe JSONL plat :** Les faits temporels résident dans un fichier JSONL en ajout seul, et non dans une base de données graphe.
- **Pas de LSP :** `hafiza code` construit une carte de symboles mise en cache avec `ast` Python, des expressions régulières par langage et `ripgrep` ; il n'effectue pas de résolution complète des types.
- **Hooks Claude Code uniquement :** Le câblage prêt à l'emploi est fourni pour Claude Code (`./install.sh --claude-hooks`). Les autres agents (Codex, Gemini/Antigravity, etc.) appellent directement la CLI `hafiza` via les instructions de `AGENTS.md`.
- **Planification centrée sur Linux :** Les timers fournis utilisent `systemd --user` ; les utilisateurs macOS doivent recourir à `launchd` ou `cron`.

---

## Feuille de route

- Messages de sortie CLI localisés (d'abord en anglais, puis dans d'autres langues).
- Modèles de hooks pour d'autres harnais d'agents au-delà de Claude Code.
- Benchmarks d'accomplissement de tâches en aval et d'efficacité en jetons, au-delà de la simple découverte de commandes.
- Modèles de fichiers plist `launchd` prêts à l'emploi pour macOS afin de planifier consolidation, observabilité et briefings matinaux.

---

## Notes sur le projet

Construit en une nuit par un seul développeur orchestrant une petite équipe d'agents de développement (Claude en tant que lead écrivant les tests et assurant les revues, les modèles Gemini implémentant les modules en parallèle). La base de code compte environ 6 000 lignes (tests compris) en Python 3.10+ pur de la bibliothèque standard, réparties en petits modules à responsabilité unique et couvertes par 70 tests unitaires exécutés sur GitHub Actions sous Python 3.10–3.13.

Les contributions sont les bienvenues — voir [CONTRIBUTING.md](../../CONTRIBUTING.md) et [docs/ARCHITECTURE.md](../../docs/ARCHITECTURE.md). Sous licence [MIT](../../LICENSE).
