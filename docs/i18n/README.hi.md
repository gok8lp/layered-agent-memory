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
  <a href="README.ko.md">한국어</a> ·
  <a href="README.ar.md">العربية</a> ·
  <strong>हिन्दी</strong>
</p>

# layered-agent-memory

[![Tests](https://github.com/gok8lp/layered-agent-memory/actions/workflows/test.yml/badge.svg)](https://github.com/gok8lp/layered-agent-memory/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](../../LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](../../docs/ARCHITECTURE.md)

CLI कोडिंग एजेंटों के लिए सादे Markdown फ़ाइलों पर आधारित एक लोकल, बिना किसी बाहरी डिपेंडेंसी वाली मेमोरी और इन्फ्रास्ट्रक्चर लेयर।

यह Claude Code, Codex, Gemini/Antigravity, या Markdown वॉल्ट (जैसे Obsidian) को पढ़ने और लिखने वाले किसी भी CLI एजेंट के साथ काम करता है। इसका CLI कमांड `hafiza` है (तुर्की में इसका अर्थ "स्मृति" होता है); हर कमांड, सबकमांड और फ़्लैग के लिए अंग्रेज़ी उपनाम (alias) उपलब्ध हैं।

---

## इसकी आवश्यकता क्यों है

वास्तविक प्रोजेक्ट्स पर हफ़्तों तक काम करने पर कोडिंग एजेंटों में तीन समस्याएँ बार-बार सामने आती हैं:

1. **एजेंट भूल जाते हैं।** जब तक कोई उन्हें पिछले निर्णय, खुले थ्रेड्स और सीमाएँ न बताए, हर नया सेशन बिल्कुल शून्य से शुरू होता है।
2. **कॉन्टेक्स्ट विंडो भर जाती है।** टूल आउटपुट और लंबी हैंड-ऑफ़ फ़ाइलें टोकन बजट को खपाती रहती हैं, जिससे मॉडल असल काम की दिशा खो बैठता है।
3. **नोट्स पुराने और बेकार हो जाते हैं।** Markdown वॉल्ट में पुराने हो चुके चरण, परस्पर विरोधी तथ्य और बिना स्रोत वाले दावे जमा हो जाते हैं, जिन पर न तो इंसान और न ही एजेंट भरोसा कर सकते हैं।

`layered-agent-memory` दो छोटी Markdown हैंड-ऑफ़ फ़ाइलों—`Threads.md` (`## Active Threads` के अंतर्गत `### Title` कार्ड के रूप में सक्रिय विषय) और `Last-Session.md` (`## YYYY-MM-DD HH:MM · label · id` के रूप में सेशन कार्ड)—को सीमित वर्किंग मेमोरी ("RAM") की तरह संभालता है, जबकि इतिहास को आर्काइव करने, बाइ-टेम्पोरल तथ्यों को ट्रैक करने, प्रासंगिकता स्कोर करने और सब-एजेंट कॉन्टेक्स्ट को अलग रखने का काम डिस्क पर करता है।

---

## आर्किटेक्चर का अवलोकन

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

मॉड्यूल और डेटा फ़ाइलों के विस्तृत विवरण के लिए [docs/ARCHITECTURE.md](../../docs/ARCHITECTURE.md) देखें।

---

## मेमोरी के दस लागू किए गए विचार

| # | विचार / शोध शब्दावली | कार्यान्वयन | कमांड |
|---|---|---|---|
| 1 | **हायरार्किकल मेमोरी / वर्चुअल कॉन्टेक्स्ट** (MemGPT, Letta) | कॉन्टेक्स्ट = RAM, वॉल्ट = डिस्क। हैंड-ऑफ़ दबाव मापता है; 85% से ऊपर जाने पर सेशन-स्टार्ट हुक एजेंट को खाली करने (drain) का निर्देश देता है। सबसे पुराने `Last-Session.md` कार्ड हूबहू मासिक आर्काइव फ़ाइलों में भेज दिए जाते हैं। मापी गई कमी: 95% → 76%। | `hafiza ram [--drain]` |
| 2 | **स्लीप-टाइम कंप्यूट / मेमोरी कंसोलिडेशन** | 04:10 का टाइमर पुराने हो चुके चरणों को आर्काइव करता है और किसी भी CLI LLM (`HAFIZA_MODEL_KOMUT`) की मदद से लंबे कार्ड्स को संक्षिप्त करता है। गार्डरेल केवल तभी बदलाव स्वीकार करता है जब नया रूप छोटा हो और हर तारीख, `[[link]]`, URL, `` `code` `` स्पैन और **बोल्ड फ़ील्ड लेबल** सुरक्षित रहें; अन्यथा मूल पाठ बना रहता है। पिन किए गए कार्ड कभी नहीं बदले जाते; मूल प्रतियाँ `Arşiv/Threads-uyku.md` में जाती हैं। | `hafiza sleep [--dry-run] [--model]` |
| 3 | **टेम्पोरल नॉलेज ग्राफ़** (Zep / Graphiti, बाइ-टेम्पोरल) | `valid-from` और `valid-to` के साथ तथ्यों की append-only JSONL फ़ाइल। नए तथ्य पुराने तथ्यों को हटाने के बजाय उन्हें अमान्य (invalidate) चिह्नित करते हैं। किसी विशेष समय की क्वेरी (`--date 2026-11-01`), पूरा इतिहास, खोज और `Threads.md` से तारीख वाले बुलेट्स इम्पोर्ट करने की सुविधा देता है। | `hafiza facts now\|history\|search\|add\|import` |
| 4 | **फ़ॉरगेटिंग कर्व / स्कोर्ड मेमोरी** (Ebbinghaus; Generative Agents) | प्रत्येक कार्ड को `0.45 · ताज़गी` (14-दिन की हाफ़-लाइफ़) + `0.25 · उपयोग` + `0.20 · खुला कार्य` + `0.10 · पिन` के आधार पर स्कोर किया जाता है। ग्रीडी चयन शुरुआती बजट में सबसे उपयोगी कार्ड्स को रखता है; बाहर छूटे कार्ड भी खोजे जा सकते हैं। | `hafiza score [--budget N]` |
| 5 | **प्रोग्रेसिव डिस्क्लोज़र** | सेशन की शुरुआत में केवल ~1.5k अक्षरों का मानचित्र (शीर्षक, स्कोर, अगला चरण) दिया जाता है। एजेंट ज़रूरत पड़ने पर ही `Threads.md` या आर्काइव से पूरा कार्ड खींचते हैं। | `hafiza map`, `hafiza open "<title>"` |
| 6 | **कॉन्टेक्स्ट एडिटिंग + मेमोरी टूल** | `PostToolUse` हुक प्रति सेशन कुल टूल-आउटपुट आकार ट्रैक करता है; 120k, 250k और 400k अक्षरों पर यह एजेंट को तथ्य सहेजने और भारी रीड्स को सौंपने के लिए एक बार सचेत करता है। `hafiza write` बिना स्रोत वाली प्रविष्टियों को अस्वीकार कर देता है। | `hafiza write --topic T --text M --source S` |
| 7 | **मल्टी-एजेंट के लिए कॉन्टेक्स्ट आइसोलेशन** | किसी सब-एजेंट को पूरा सेशन इतिहास भेजने के बजाय केवल प्रासंगिक वर्तमान स्रोत-आधारित तथ्यों और सक्रिय अगले चरणों वाला ≤1.5k अक्षरों का टास्क पैकेट तैयार करता है। | `hafiza handoff <agent> "<task>"` |
| 8 | **पैरामेट्रिक मेमोरी** (Titans, TTT, LoRA) | कैटास्ट्रॉफ़िक फ़ॉरगेटिंग और अपरिवर्तनीयता से बचने के लिए जानबूझकर वेट्स में ट्रेन **नहीं** किया जाता। इसके बजाय, भविष्य के प्रयोगों के लिए सत्यापित और सीक्रेट-मुक्त सक्रिय तथ्यों को चैट-फ़ॉर्मेट JSONL के रूप में एक्सपोर्ट करता है। | `hafiza export-weights [path]` |
| 9 | **प्रोवेनेंस / श्रेय (Attribution)** | हर सहेजे गए तथ्य के साथ स्रोत, लेखक और `verified` बनाम `claim` स्थिति दर्ज होती है; संदर्भ "X के अनुसार, तारीख Y को" के रूप में पढ़े जाते हैं। बिना तारीख या स्रोत वाले बुलेट्स के लिए Markdown फ़ाइलों का ऑडिट करता है। | `hafiza sources audit [paths...]` |
| 10 | **इवैल्स / रिग्रेशन टेस्टिंग** | `evals/calistir.py` स्किल-राउटिंग मामलों, निर्देशों के इनवैरिएंट्स, `SKILL.md` फ्रंटमैटर और यूनिट टेस्ट्स को बेसलाइन के विरुद्ध जाँचता है और रिग्रेशन रिपोर्ट करता है (systemd path यूनिट के ज़रिए डेस्कटॉप अलर्ट ट्रिगर कर सकता है)। पहले ही रन में 3 वास्तविक राउटर बग मिले और सुधार से आए एक रिग्रेशन को भी पकड़ा। | `hafiza eval [--notify] [--update-baseline]` |

### एजेंट इन्फ्रास्ट्रक्चर

मेमोरी लेयर के अलावा, यही CLI मल्टी-एजेंट दैनिक कार्यों के लिए छह ऑपरेशनल टूल्स भी प्रदान करता है:

- **आइसोलेटेड वर्कस्पेस (`hafiza workspace`)** — प्रति एजेंट लेन एक git worktree और ब्रांच। यदि वर्कस्पेस डर्टी हो तो `close --merge` मर्ज करने से मना कर देता है और ब्रांच को कभी डिलीट नहीं करता।
- **लोकल ऑब्ज़र्वेबिलिटी (`hafiza observe`)** — Claude Code, Codex और Antigravity सेशन लॉग्स का हर घंटे लोकल SQLite में स्कैन: प्रति एजेंट/मॉडल/स्किल टोकन, कैश रीड/राइट, टूल एरर दरें और क्लाइंट कॉस्ट रिकॉर्ड से Claude API के समतुल्य लागत। वास्तविक लॉग्स पर बेंचमार्क: 18,548 कॉल्स 7.5 सेकंड में इंडेक्स हुईं।
- **मॉर्निंग एजेंट (`hafiza morning`)** — 07:30 का टाइमर हाल ही में पुश किए गए रेपोज़ में GitHub CI विफलताओं और खुले इश्यूज़, इवैल रिग्रेशन, रात्रिकालीन स्लीप रिपोर्ट और लेसन उम्मीदवारों को स्कैन करता है; वैकल्पिक LLM से विफल CI लॉग्स का विश्लेषण करता है, आपके कॉन्फ़िगर किए गए कमांड से टास्क बनाता है और फ़ोन पर सारांश भेजता है। GitHub के प्रति पूरी तरह रीड-ओनली।
- **सेल्फ़-इम्प्रूविंग लूप (`hafiza lessons`, Reflexion शैली)** — ट्रांसक्रिप्ट्स से उपयोगकर्ता के सुधार (इंजेक्ट किए गए स्किल बॉडी, नोटिफ़िकेशन और सिस्टम नोट्स को फ़िल्टर करके) तथा ≥3 त्रुटियों और ≥30% त्रुटि दर वाले टूल्स को लेसन उम्मीदवारों के रूप में निकालता है। सेशन की शुरुआत में लंबित संख्या दिखती है; एजेंट या व्यक्ति प्रत्येक आइटम को स्वीकार (स्रोत-सहित नियम जोड़ता है) या अस्वीकार कर सकता है।
- **लो-टोकन कोड मैप (`hafiza code`)** — Python `ast` तथा Kotlin, Rust, C/C++, JS/TS, Go और शेल के लिए regex पैटर्न का उपयोग करते हुए ripgrep और mtime कैशिंग के साथ सिंबल डेफ़िनिशन, आउटलाइन और कॉलर्स दिखाता है।
- **मल्टी-चैनल नोटिफ़िकेशन** — जब कोई प्रॉम्प्ट ≥5 मिनट लेता है, तो `Stop` हुक क्रमशः KDE Connect, फिर `adb` Android नोटिफ़िकेशन और फिर डेस्कटॉप `notify-send` आज़माकर आपके फ़ोन को सूचित करता है।

---

## 30-सेकंड क्विकस्टार्ट

किसी भी वास्तविक नोट को छुए बिना साथ दिए गए काल्पनिक वॉल्ट ([demo/README.md](../../demo/README.md)) पर CLI आज़माएँ:

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza map
```

डेमो वॉल्ट पर कुछ और रीड-ओनली कमांड आज़माएँ:

```sh
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza ram
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza score
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza open "NotePulse"
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza sleep --dry-run
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza handoff worker "review backup"
```

---

## इंस्टॉलेशन

आवश्यकताएँ: Python 3.10+ (केवल स्टैंडर्ड लाइब्रेरी, कोई pip पैकेज नहीं)।

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh --vault ~/notes [--systemd] [--claude-hooks]
```

- `--vault DIR` `~/.config/hafiza/env` में `HAFIZA_VAULT` लिखता है (टेम्प्लेट: [env.example](../../env.example))।
- `--systemd` Linux यूज़र टाइमर्स इंस्टॉल और सक्षम करता है: रात्रिकालीन कंसोलिडेशन (`04:10`), मॉर्निंग ब्रीफ़ (`07:30`), और प्रति घंटा ऑब्ज़र्वेबिलिटी स्कैन।
- `--claude-hooks` `~/.claude/settings.json` में `SessionStart`, `PostToolUse` और `Stop` हुक्स जोड़ता है (साथ में टाइमस्टैम्प वाला बैकअप भी सहेजता है)।
- **अनइंस्टॉल:** `./install.sh --uninstall` आपके नोट्स, `~/.config/hafiza/env` और `~/.local/state/hafiza` को सुरक्षित रखते हुए प्रोग्राम फ़ाइलें, `~/.local/bin/hafiza` और systemd टाइमर्स हटा देता है।

**प्लेटफ़ॉर्म नोट्स:** टाइमर्स Linux `systemd --user` के लिए बने हैं। CLI स्वयं कहीं भी चलता है जहाँ Python 3.10+ चलता है; macOS पर `hafiza sleep --model`, `hafiza morning` और `hafiza observe scan` को `launchd` या `cron` से शेड्यूल करें।

---

## कमांड्स

हर कमांड, सबकमांड और फ़्लैग अंग्रेज़ी और तुर्की दोनों में काम करता है।

| अंग्रेज़ी | तुर्की | मुख्य सबकमांड और फ़्लैग | उद्देश्य |
|---|---|---|---|
| `hafiza ram` | `hafiza ram` | `--drain`, `--dry-run`, `--threshold N` | हैंड-ऑफ़ RAM दबाव मापना; भरने पर सबसे पुराने सेशन कार्ड्स को पेज आउट करना |
| `hafiza write` | `hafiza yaz` | `--topic K --text M --source S [--verified] [--author A] [--date D] [--coexist]` | टेम्पोरल स्टोर में स्रोत-सहित तथ्य जोड़ना (बिना स्रोत वाला इनपुट अस्वीकार) |
| `hafiza facts` | `hafiza zaman` | `now [topic] [--date D]`, `history <topic>`, `search <query>`, `add`, `import [paths]` | बाइ-टेम्पोरल तथ्यों की क्वेरी, निरीक्षण या इम्पोर्ट करना |
| `hafiza sources` | `hafiza kaynak` | `audit [paths...]` | बिना तारीख या स्रोत वाली बुलेट पंक्तियाँ ढूँढना |
| `hafiza score` | `hafiza puan` | `[--budget N]` | फ़ॉरगेटिंग-कर्व स्कोर के आधार पर `Threads.md` कार्ड्स को रैंक करना |
| `hafiza map` | `hafiza acilis` | `[--hook claude\|duz] [--budget N]` | RAM और लेसन सूचनाओं के साथ प्रोग्रेसिव-डिस्क्लोज़र मैप प्रिंट करना |
| `hafiza open` | `hafiza ac` | `<title fragment>` | `Threads.md` या आर्काइव से पूरा कार्ड टेक्स्ट प्राप्त करना |
| `hafiza sleep` | `hafiza uyku` | `[--dry-run] [--model]` | `Threads.md` को समेकित करना, पुराने आइटम आर्काइव करना, कॉन्फ़्लिक्ट रिपोर्ट लिखना |
| `hafiza handoff` | `hafiza pano` | `<agent> "<task>" [--save] [--budget N]` | दूसरे एजेंट के लिए ≤1.5k अक्षरों का आइसोलेटेड कॉन्टेक्स्ट पैकेट बनाना |
| `hafiza export-weights` | `hafiza agirlik-veri` | `[target]` | सत्यापित, सीक्रेट-मुक्त सक्रिय तथ्यों को चैट JSONL के रूप में एक्सपोर्ट करना (कोई ट्रेनिंग नहीं) |
| `hafiza observe` | `hafiza gozlem` | `scan`, `report [--days N] [--write]` | Claude/Codex/Antigravity लॉग्स को SQLite में इंडेक्स करना और उपयोग रिपोर्ट प्रिंट करना |
| `hafiza workspace` | `hafiza isyeri` | `open <repo> <lane>`, `list`, `close <repo> <lane> [--merge]` | प्रति एजेंट आइसोलेटेड git worktrees प्रबंधित करना |
| `hafiza code` | `hafiza kod` | `def <name>`, `callers <name>`, `outline [path]` (`--root DIR`) | लो-टोकन AST/regex सिंबल डेफ़िनिशन, कॉलर्स और आउटलाइन्स |
| `hafiza lessons` | `hafiza ders` | `list`, `write`, `accept <id> --rule R [--target dersler\|kurallar]`, `reject <id>` | निकाले गए सुधार/त्रुटि लेसन उम्मीदवारों की समीक्षा करना और उन्हें नियम बनाना |
| `hafiza morning` | `hafiza sabah` | `[--no-model]` | GitHub CI/इश्यूज़, इवैल्स, स्लीप रिपोर्ट, लेसन्स और ऑब्ज़र्वेबिलिटी स्कैन करना |
| `hafiza eval` | `hafiza eval` | `[--notify] [--update-baseline] [--json]` | राउटिंग, निर्देश, स्किल-स्ट्रक्चर और यूनिट-टेस्ट इवैल्स चलाना |

---

## बेंचमार्क

हमने Antigravity CLI के माध्यम से 10 मॉडलों पर एक ही 10-प्रश्नों वाली रीड-ओनली परीक्षा चलाई:

- **परीक्षित मॉडल:** Gemini 4 Hydrogen (low / medium / high), Neon (medium / high), Carbon (low / high), Orchestrator Argon, Claude Sonnet 5.5, और Claude Opus 5.5।
- **परिणाम:** हर मॉडल ने **10/10** अंक प्राप्त किए (कुल **100/100**), प्रत्येक ने **10–17** `hafiza` कमांड चलाए और वॉल्ट में **शून्य** लेखन किया (फ़ाइल अखंडता जाँच द्वारा सत्यापित)।

**ईमानदार टिप्पणी:** ये लुकअप-शैली के CLI डिस्कवरी प्रश्न हैं, इसलिए 100/100 सीलिंग इफ़ेक्ट को दर्शाता है। यह परीक्षा दिखाती है कि कोडिंग एजेंट केवल `--help` टेक्स्ट और दस्तावेज़ों से `hafiza` को विश्वसनीय रूप से खोज और चला सकते हैं; यह यह साबित **नहीं** करती कि मेमोरी लेयर का उपयोग करने से आगे के कोडिंग कार्यों की सफलता बढ़ती है।

`demo/` वॉल्ट के लिए प्रश्न और स्वचालित ग्रेडर [bench/README.md](../../bench/README.md) में हैं। एक ट्रैप प्रश्न वाला अधिक कठिन मल्टी-स्टेप सेट [bench/hard-questions.md](../../bench/hard-questions.md) में है; इसे चलाने के बाद परिणाम प्रकाशित किए जाएँगे।

---

## सुरक्षा डिज़ाइन

- **कोई विलोपन नहीं।** पेज-आउट किए गए सेशन, पुराने चरण, स्लीपिंग कार्ड और संक्षिप्तीकरण से पहले के मूल पाठ आर्काइव फ़ाइलों में जोड़े जाते हैं; बदले गए तथ्यों को हटाने के बजाय `valid-to` टाइमस्टैम्प से अमान्य किया जाता है।
- **कॉन्फ़्लिक्ट डिटेक्शन के साथ एटॉमिक राइट्स।** हैंड-ऑफ़ फ़ाइल को हर बार फिर से लिखते समय पढ़ने पर SHA-256 हैश निकाला जाता है, `~/.local/state/hafiza/yedek/` के अंतर्गत टाइमस्टैम्प वाला बैकअप लिखा जाता है, यह जाँचा जाता है कि फ़ाइल समानांतर रूप से बदली तो नहीं गई, और फिर `os.replace` के ज़रिए एटॉमिक रूप से बदला जाता है।
- **सीक्रेट फ़िल्टरिंग।** क्रेडेंशियल असाइनमेंट (`password: ...`, `token=...`) और कुंजी फ़ॉर्मेट (`PRIVATE KEY`, `sk-...`, `ghp_...`, `AKIA...`, `xox...`) से मेल खाने वाला एक पैटर्न फ़िल्टर तथ्यों, मानचित्रों, हैंडऑफ़ पैकेट्स, रिपोर्ट्स और नोटिफ़िकेशनों से सीक्रेट्स को हटा या अस्वीकार कर देता है।
- **फ़ेल-ओपन हुक्स।** सेशन हुक हमेशा `0` के साथ बाहर निकलते हैं ताकि मेमोरी टूल में कोई त्रुटि कभी भी सक्रिय कोडिंग सेशन को क्रैश न करे।
- **गार्डरेल्ड कंसोलिडेशन।** LLM द्वारा कार्ड के पुनर्लेखन तब तक अस्वीकार कर दिए जाते हैं जब तक कि परिणाम छोटा न हो और हर तारीख, `[[link]]`, URL, `` `code` `` स्पैन और **बोल्ड फ़ील्ड लेबल** सुरक्षित न रहें। पिन किए गए कार्ड कभी संशोधित नहीं किए जाते।
- **रीड-ओनली मॉर्निंग एजेंट।** `hafiza morning` कभी कमिट पुश किए बिना, पुल रिक्वेस्ट खोले बिना या टिप्पणी किए बिना GitHub CI रन और इश्यूज़ का निरीक्षण करता है।

---

## सीमाएँ

- **CLI आउटपुट भाषा:** प्रिंट किए गए संदेश और रिपोर्ट हेडर वर्तमान में तुर्की भाषा में हैं (सभी कमांड, सबकमांड और फ़्लैग अंग्रेज़ी उपनाम स्वीकार करते हैं)। लोकलाइज़ेशन PRs का स्वागत है।
- **फ़्लैट JSONL ग्राफ़:** टेम्पोरल तथ्य किसी ग्राफ़ डेटाबेस के बजाय एक append-only JSONL फ़ाइल में रहते हैं।
- **कोई LSP नहीं:** `hafiza code` Python `ast`, भाषा-विशिष्ट regex और `ripgrep` का उपयोग करके कैश्ड सिंबल मैप बनाता है; यह पूर्ण टाइप रिज़ॉल्यूशन नहीं करता।
- **केवल Claude Code हुक्स:** तैयार हुक वायरिंग केवल Claude Code (`./install.sh --claude-hooks`) के लिए उपलब्ध है। अन्य एजेंट (Codex, Gemini/Antigravity आदि) `AGENTS.md` में दिए निर्देशों के ज़रिए सीधे `hafiza` CLI को कॉल करते हैं।
- **Linux-प्राथमिक शेड्यूलिंग:** साथ आने वाले टाइमर्स `systemd --user` का उपयोग करते हैं; macOS उपयोगकर्ताओं को `launchd` या `cron` की आवश्यकता होगी।

---

## रोडमैप

- स्थानीयकृत CLI आउटपुट संदेश (पहले अंग्रेज़ी, फिर अन्य भाषाएँ)।
- Claude Code के अलावा अन्य एजेंट हार्नेस के लिए हुक टेम्प्लेट।
- लुकअप डिस्कवरी से आगे बढ़कर डाउनस्ट्रीम टास्क-कम्प्लीशन और टोकन-दक्षता बेंचमार्क।
- शेड्यूल्ड कंसोलिडेशन, ऑब्ज़र्वेबिलिटी और मॉर्निंग ब्रीफ़ के लिए उपयोग के लिए तैयार macOS `launchd` plist टेम्प्लेट।

---

## प्रोजेक्ट नोट्स

एक डेवलपर द्वारा कोडिंग एजेंटों की एक छोटी टीम (टेस्ट लिखने और समीक्षा करने के लिए लीड के रूप में Claude, तथा समानांतर लेनों में मॉड्यूल लागू करने वाले Gemini मॉडल) का समन्वय करते हुए एक रात में निर्मित। यह कोडबेस छोटे एकल-उद्देश्यीय मॉड्यूल्स में शुद्ध Python 3.10+ स्टैंडर्ड लाइब्रेरी की लगभग 6,000 पंक्तियों (टेस्ट सहित) का है, जिसे GitHub Actions पर Python 3.10–3.13 पर चलने वाले 70 यूनिट टेस्ट कवर करते हैं।

योगदान का स्वागत है — [CONTRIBUTING.md](../../CONTRIBUTING.md) और [docs/ARCHITECTURE.md](../../docs/ARCHITECTURE.md) देखें। लाइसेंस: [MIT](../../LICENSE)।
