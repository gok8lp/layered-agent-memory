[English](../../README.md) · [Türkçe](README.tr.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Français](README.fr.md) · [Português](README.pt-BR.md) · [Русский](README.ru.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · **العربية** · [हिन्दी](README.hi.md)

# layered-agent-memory

[![Tests](https://github.com/gok8lp/layered-agent-memory/actions/workflows/test.yml/badge.svg)](https://github.com/gok8lp/layered-agent-memory/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](../../LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](../ARCHITECTURE.md)

طبقة ذاكرة وبنية تحتية محلية بلا أي اعتماديات خارجية لوكلاء البرمجة عبر سطر الأوامر (CLI)، مبنية بالكامل على ملفات Markdown نصية بسيطة.

تعمل مع Claude Code وCodex وGemini/Antigravity، أو أي وكيل سطر أوامر يقرأ ويكتب في مخزن Markdown (مثل Obsidian). أمر التشغيل الأساسي هو `hafiza` (وتعني «ذاكرة» بالتركية)، ولكل أمر وأمر فرعي وخيار اسم بديل باللغة الإنجليزية.

---

## لماذا هذه الأداة؟

تشترك وكلاء البرمجة في ثلاثة أنماط متكررة من الإخفاق عند استخدامها في مشاريع حقيقية تمتد لأسابيع:

1. **الوكلاء تنسى.** تبدأ كل جلسة جديدة من الصفر ما لم يزوّدها أحد بالقرارات السابقة، والمسارات المفتوحة، والقيود المعتمدة.
2. **نوافذ السياق تمتلئ.** تستهلك مخرجات الأدوات وملفات التسليم الطويلة ميزانية التوكنات حتى يفقد النموذج تركيزه على المهمة الفعلية.
3. **الملاحظات تتقادم وتفسد.** تتراكم في مخازن Markdown خطوات متجاوَزة، وحقائق متضاربة، وادعاءات بلا مصدر لا يمكن للبشر ولا للوكلاء الوثوق بها.

يتعامل `layered-agent-memory` مع ملفَّي تسليم صغيرين بصيغة Markdown — وهما `Threads.md` (المواضيع النشطة على هيئة بطاقات `### Title` تحت قسم `## Active Threads`) و`Last-Session.md` (بطاقات الجلسات بصيغة `## YYYY-MM-DD HH:MM · label · id`) — بوصفهما ذاكرة عمل محدودة السعة («RAM»)، بينما يتولى على القرص أرشفة السجل التاريخي، وتتبع الحقائق ثنائية الزمن، وتقييم الأهمية، وعزل سياق الوكلاء الفرعيين.

---

## نظرة عامة على البنية المعمارية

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

للاطلاع على تفصيل الوحدات البرمجية وملفات البيانات كلًّا على حدة، راجع [docs/ARCHITECTURE.md](../ARCHITECTURE.md).

---

## عشر أفكار للذاكرة، مُنفَّذة عملياً

| # | الفكرة / المصطلح في الأدبيات | التنفيذ | الأمر |
|---|---|---|---|
| 1 | **الذاكرة الهرمية / السياق الافتراضي** (MemGPT، Letta) | السياق = RAM، والمخزن = القرص. يقيس ضغط ملفات تسليم السياق؛ وعند تجاوز 85% ينبّه خطاف بدء الجلسة الوكيل إلى تفريغ الفائض. تُرحَّل أقدم بطاقات `Last-Session.md` حرفياً إلى ملفات أرشيف شهرية. الانخفاض الفعلي المسجَّل: من 95% إلى 76%. | `hafiza ram [--drain]` |
| 2 | **حوسبة وقت النوم / دمج الذاكرة** | مؤقِّت عند الساعة 04:10 يؤرشف الخطوات المتجاوَزة ويلخّص البطاقات الطويلة عبر أي نموذج لغوي يعمل من سطر الأوامر (`HAFIZA_MODEL_KOMUT`). لا يقبل صمّام الأمان الصياغة الجديدة إلا إذا كانت أقصر وحافظت على كل تاريخ، ورابط `[[link]]`، وعنوان URL، ومقطع `` `code` ``، و**تسمية حقل بخط عريض**؛ وإلا يبقى النص الأصلي كما هو. لا تُعاد صياغة البطاقات المثبَّتة أبداً، وتُحفَظ النسخ الأصلية في `Arşiv/Threads-uyku.md`. | `hafiza sleep [--dry-run] [--model]` |
| 3 | **مخطط المعرفة الزمني** (Zep / Graphiti، ثنائي الزمن) | ملف JSONL للإلحاق فقط يضم الحقائق مع حقلَي `valid-from` و`valid-to`. الحقائق الجديدة تُبطِل سريان الحقائق القديمة بدلاً من حذفها. يدعم الاستعلام عند نقطة زمنية محددة (`--date 2026-11-01`)، والسجل الكامل، والبحث، واستيراد النقاط المؤرَّخة من `Threads.md`. | `hafiza facts now\|history\|search\|add\|import` |
| 4 | **منحنى النسيان / الذاكرة الموزونة** (إبنغهاوس؛ Generative Agents) | يحسب درجة كل بطاقة وفق المعادلة `0.45 · recency` (نصف عمر 14 يوماً) + `0.25 · usage` + `0.20 · open work` + `0.10 · pinned`. يختار الانتقاء الجشع البطاقات الأعلى قيمة لملء ميزانية افتتاح الجلسة، بينما تظل البطاقات المستبعَدة قابلة للبحث. | `hafiza score [--budget N]` |
| 5 | **الكشف التدريجي (Progressive disclosure)** | يحقن بدء الجلسة خريطة موجزة لا تتجاوز ~1.5 ألف محرف (العنوان، والدرجة، والخطوة التالية). ولا يسحب الوكلاء البطاقات الكاملة — من `Threads.md` أو من الأرشيف — إلا عند الحاجة. | `hafiza map`, `hafiza open "<title>"` |
| 6 | **تحرير السياق + أداة الذاكرة** | يتتبع خطاف `PostToolUse` الحجم التراكمي لمخرجات الأدوات في الجلسة؛ وعند عتبات 120k و250k و400k محرف يذكّر الوكيل مرة واحدة بتوثيق الحقائق وتفويض عمليات القراءة الثقيلة. ويرفض الأمر `hafiza write` أي إدخال بلا مصدر. | `hafiza write --topic T --text M --source S` |
| 7 | **عزل السياق للأنظمة متعددة الوكلاء** | يبني حزمة مهمة موجزة (≤1.5 ألف محرف) تقتصر على الحقائق الحالية الموثَّقة ذات الصلة والخطوات التالية النشطة، بدلاً من تمرير سجل الجلسة الكامل إلى الوكيل الفرعي. | `hafiza handoff <agent> "<task>"` |
| 8 | **الذاكرة المعلمية (Parametric memory)** (Titans، TTT، LoRA) | **لا** تُدرَّب عمداً داخل أوزان النموذج (تفادياً للنسيان الكارثي واستحالة التراجع). بدلاً من ذلك، تُصدَّر الحقائق النشطة الموثَّقة والخالية من الأسرار بصيغة محادثات JSONL للتجارب المستقبلية. | `hafiza export-weights [path]` |
| 9 | **توثيق المصدر / الإسناد (Provenance)** | تحمل كل حقيقة مخزَّنة مصدرها وكاتبها وحالتها (`verified` مقابل `claim`)؛ وتُصاغ الإحالات بصورة «وفقاً لـ X، بتاريخ Y». ويفحص ملفات Markdown لرصد النقاط التي تفتقر إلى تاريخ أو مصدر. | `hafiza sources audit [paths...]` |
| 10 | **التقييمات / اختبارات التراجع (Evals)** | يفحص `evals/calistir.py` حالات توجيه المهارات، وثوابت التعليمات، والبيانات الأمامية في `SKILL.md`، والاختبارات الوحدوية مقارنةً بخط الأساس ويبلّغ عن أي تراجع (ويمكنه إطلاق تنبيهات سطح المكتب عبر وحدة مسار في systemd). اكتشف 3 أخطاء حقيقية في الموجِّه من أول تشغيل، ورصد تراجعاً ناتجاً عن الإصلاح نفسه. | `hafiza eval [--notify] [--update-baseline]` |

### البنية التحتية للوكلاء

إلى جانب طبقة الذاكرة، توفّر الأداة نفسها ست أدوات تشغيلية مصمَّمة للعمل اليومي متعدد الوكلاء:

- **مساحات عمل معزولة (`hafiza workspace`)** — شجرة عمل git مستقلة (worktree) وفرع خاص لكل مسار وكيل. يرفض `close --merge` الدمج إذا كانت هناك تعديلات غير محفوظة، ولا يحذف الفرع أبداً.
- **مراقبة محلية (`hafiza observe`)** — فحص كل ساعة لسجلات جلسات Claude Code وCodex وAntigravity وحفظها في قاعدة بيانات SQLite محلية: استهلاك التوكنات لكل وكيل/نموذج/مهارة، وقراءات وكتابات التخزين المؤقت، ومعدلات أخطاء الأدوات، والتكلفة المكافئة لواجهة Claude API استناداً إلى سجلات التكلفة لدى العميل. في قياس الأداء على سجلات حقيقية: فُهرِس 18,548 استدعاءً خلال 7.5 ثانية.
- **الوكيل الصباحي (`hafiza morning`)** — مؤقِّت عند الساعة 07:30 يفحص إخفاقات GitHub CI والقضايا المفتوحة في المستودعات التي دُفعت إليها تحديثات مؤخراً، وتراجعات التقييم، وتقرير الدمج الليلي، والمرشحين للدروس المستفادة؛ ويشخّص سجلات CI الفاشلة عبر نموذج لغوي اختياري، ويفتح مهام عبر الأمر الذي تضبطه، ويرسل ملخصاً إلى الهاتف. يعمل بصلاحية القراءة فقط تجاه GitHub دون أي استثناء.
- **حلقة التحسين الذاتي (`hafiza lessons`، على نهج Reflexion)** — يستخرج تصحيحات المستخدم من نصوص الجلسات (مع استبعاد نصوص المهارات المحقونة والتنبيهات والملاحظات النظامية)، إضافةً إلى الأدوات التي سجّلت ≥3 أخطاء وبمعدل فشل ≥30%، ليحوّلها إلى دروس مقترحة. يظهر عدد المقترحات المعلَّقة عند بدء الجلسة، ليقبلها الوكيل أو المستخدم (بإلحاق قاعدة موثَّقة بالمصدر) أو يرفضها.
- **خريطة شيفرة منخفضة التوكنات (`hafiza code`)** — استخراج تعريفات الرموز والملخصات الهيكلية ومواضع الاستدعاء (المدعومة بأداة ripgrep) باستخدام مكتبة `ast` في Python وتعبيرات نمطية للغات Kotlin وRust وC/C++ وJS/TS وGo وshell، مع تخزين مؤقت يعتمد على وقت التعديل (mtime).
- **تنبيهات متعددة القنوات** — يرسل الخطاف `Stop` إشعاراً إلى هاتفك عندما تستغرق المهمة ≥5 دقائق، مجرِّباً KDE Connect أولاً، ثم إشعارات أندرويد عبر `adb`، ثم `notify-send` على سطح المكتب.

---

## بدء سريع في 30 ثانية

جرِّب الأداة على المخزن التجريبي المرفق ([demo/README.md](../../demo/README.md)) دون المساس بأي من ملاحظاتك الحقيقية:

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza map
```

استكشف مزيداً من أوامر القراءة فقط على المخزن التجريبي:

```sh
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza ram
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza score
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza open "NotePulse"
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza sleep --dry-run
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza handoff worker "review backup"
```

---

## التثبيت

المتطلبات: Python 3.10+ (المكتبة القياسية فقط، دون أي حزم خارجية عبر pip).

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh --vault ~/notes [--systemd] [--claude-hooks]
```

- الخيار `--vault DIR` يكتب المتغير `HAFIZA_VAULT` في `~/.config/hafiza/env` (القالب: [env.example](../../env.example)).
- الخيار `--systemd` يثبّت ويفعّل مؤقِّتات المستخدم في Linux: الدمج الليلي (`04:10`)، والموجز الصباحي (`07:30`)، وفحص المراقبة كل ساعة.
- الخيار `--claude-hooks` يضيف خطافات `SessionStart` و`PostToolUse` و`Stop` إلى `~/.claude/settings.json` (مع حفظ نسخة احتياطية مؤرَّخة بجواره).
- **إلغاء التثبيت:** الأمر `./install.sh --uninstall` يزيل ملفات البرنامج و`~/.local/bin/hafiza` ومؤقِّتات systemd، مع الإبقاء على ملاحظاتك و`~/.config/hafiza/env` و`~/.local/state/hafiza`.

**ملاحظات المنصات:** تستهدف المؤقِّتات المدمجة خدمة `systemd --user` على Linux. أما أداة CLI نفسها فتعمل في أي بيئة يتوفر فيها Python 3.10+؛ وعلى نظام macOS يمكنك جدولة `hafiza sleep --model` و`hafiza morning` و`hafiza observe scan` باستخدام `launchd` أو `cron`.

---

## الأوامر

يعمل كل أمر وأمر فرعي وخيار باللغتين الإنجليزية والتركية.

| الإنجليزية | التركية | أبرز الأوامر الفرعية والخيارات | الوظيفة |
|---|---|---|---|
| `hafiza ram` | `hafiza ram` | `--drain`, `--dry-run`, `--threshold N` | قياس ضغط ذاكرة العمل (RAM) لملفات التسليم؛ وترحيل أقدم بطاقات الجلسات عند الامتلاء |
| `hafiza write` | `hafiza yaz` | `--topic K --text M --source S [--verified] [--author A] [--date D] [--coexist]` | إلحاق حقيقة موثَّقة بالمصدر في المخزن الزمني (يرفض المدخلات غير الموثَّقة) |
| `hafiza facts` | `hafiza zaman` | `now [topic] [--date D]`, `history <topic>`, `search <query>`, `add`, `import [paths]` | الاستعلام عن الحقائق ثنائية الزمن أو فحصها أو استيرادها |
| `hafiza sources` | `hafiza kaynak` | `audit [paths...]` | العثور على عناصر القوائم التي ينقصها التاريخ أو المصدر |
| `hafiza score` | `hafiza puan` | `[--budget N]` | ترتيب بطاقات `Threads.md` بحسب درجة منحنى النسيان |
| `hafiza map` | `hafiza acilis` | `[--hook claude\|duz] [--budget N]` | طباعة خريطة الكشف التدريجي مع تنبيهات ذاكرة العمل والدروس |
| `hafiza open` | `hafiza ac` | `<title fragment>` | جلب النص الكامل للبطاقة من `Threads.md` أو من الأرشيف |
| `hafiza sleep` | `hafiza uyku` | `[--dry-run] [--model]` | دمج `Threads.md`، وأرشفة العناصر المتجاوَزة، وكتابة تقرير التعارضات |
| `hafiza handoff` | `hafiza pano` | `<agent> "<task>" [--save] [--budget N]` | توليد حزمة سياق معزولة (≤1.5 ألف محرف) لوكيل آخر |
| `hafiza export-weights` | `hafiza agirlik-veri` | `[target]` | تصدير الحقائق النشطة الموثَّقة والخالية من الأسرار بصيغة محادثات JSONL (دون تدريب) |
| `hafiza observe` | `hafiza gozlem` | `scan`, `report [--days N] [--write]` | فهرسة سجلات Claude/Codex/Antigravity في SQLite وطباعة تقرير الاستخدام |
| `hafiza workspace` | `hafiza isyeri` | `open <repo> <lane>`, `list`, `close <repo> <lane> [--merge]` | إدارة أشجار عمل git المعزولة لكل وكيل |
| `hafiza code` | `hafiza kod` | `def <name>`, `callers <name>`, `outline [path]` (`--root DIR`) | استخراج تعريفات الرموز ومواضع الاستدعاء والهيكل العام بأقل استهلاك للتوكنات (AST/regex) |
| `hafiza lessons` | `hafiza ders` | `list`, `write`, `accept <id> --rule R [--target dersler\|kurallar]`, `reject <id>` | مراجعة واعتماد مقترحات الدروس المستخرجة من التصحيحات والأخطاء |
| `hafiza morning` | `hafiza sabah` | `[--no-model]` | فحص GitHub CI/القضايا، والتقييمات، وتقرير الدمج الليلي، والدروس، والمراقبة |
| `hafiza eval` | `hafiza eval` | `[--notify] [--update-baseline] [--json]` | تشغيل تقييمات التوجيه والتعليمات وبنية المهارات والاختبارات الوحدوية |

---

## الاختبار المعياري (Benchmark)

أجرينا الاختبار نفسه المكوَّن من 10 أسئلة للقراءة فقط على 10 نماذج عبر واجهة Antigravity CLI:

- **النماذج المختبَرة:** Gemini 4 Hydrogen (low / medium / high)، وNeon (medium / high)، وCarbon (low / high)، وOrchestrator Argon، وClaude Sonnet 5.5، وClaude Opus 5.5.
- **النتيجة:** حقق كل نموذج **10/10** (**100/100** في المجموع)، منفِّذاً ما بين **10–17** أمراً من أوامر `hafiza` لكل نموذج، مع **صفر** عمليات كتابة في المخزن (تم التحقق من ذلك عبر فحوصات سلامة الملفات).

**تنويه صريح:** هذه أسئلة استكشافية لاستخراج المعلومات عبر سطر الأوامر، لذا تعكس نتيجة 100/100 أثر السقف (ceiling effect). يُثبت هذا الاختبار أن وكلاء البرمجة قادرة على استكشاف أداة `hafiza` وتشغيلها بموثوقية اعتماداً على نص `--help` والتوثيق، لكنه **لا** يُثبت أن استخدام طبقة الذاكرة يحسّن بالضرورة معدل النجاح في مهام البرمجة اللاحقة.

توجد الأسئلة وأداة التصحيح الآلي الخاصة بمخزن `demo/` في [bench/README.md](../../bench/README.md). كما تتوفر مجموعة أصعب متعددة الخطوات تتضمن سؤالاً فخّياً في [bench/hard-questions.md](../../bench/hard-questions.md)، وستُنشر نتائجها فور تشغيلها.

---

## تصميم الأمان

- **لا حذف للبيانات.** تُلحَق الجلسات المرحَّلة، والخطوات المتجاوَزة، والبطاقات الخاملة، والنسخ الأصلية قبل التلخيص بملفات الأرشيف؛ أما الحقائق المستبدَلة فيُبطَل سريانها عبر طابع زمني في `valid-to` بدلاً من إزالتها.
- **كتابة ذرّية مع كشف التعارضات.** تحسب كل عملية إعادة كتابة لملف تسليم تجزئة SHA-256 عند القراءة، وتحفظ نسخة احتياطية مؤرَّخة في `~/.local/state/hafiza/yedek/`، وتتحقق من عدم تغيّر الملف بشكل متزامن، ثم تستبدله ذرّياً عبر `os.replace`.
- **تصفية الأسرار.** يقوم مرشِّح أنماط يطابق إسنادات بيانات الاعتماد (`password: ...`، `token=...`) وصيغ المفاتيح (`PRIVATE KEY`، `sk-...`، `ghp_...`، `AKIA...`، `xox...`) بإزالة الأسرار أو رفضها في الحقائق والخرائط وحزم التسليم والتقارير والتنبيهات.
- **خطافات آمنة عند الفشل (Fail-open).** تخرج خطافات الجلسات دائماً برمز الخروج `0` حتى لا يؤدي أي عطل في أداة الذاكرة إلى إسقاط جلسة برمجة نشطة.
- **دمج محكوم بضوابط أمان.** تُهمَل أي إعادة صياغة لبطاقة عبر النموذج اللغوي ما لم تكن النتيجة أقصر وتحافظ على كل تاريخ، ورابط `[[link]]`، وعنوان URL، ومقطع `` `code` ``، و**تسمية حقل بخط عريض**. ولا تُعدَّل البطاقات المثبَّتة أبداً.
- **وكيل صباحي للقراءة فقط.** يفحص الأمر `hafiza morning` تشغيلات GitHub CI والقضايا دون دفع أي التزامات (commits) أو فتح طلبات سحب أو نشر تعليقات إطلاقاً.

---

## القيود الحالية

- **لغة مخرجات CLI:** تُطبع الرسائل وترويسات التقارير حالياً باللغة التركية (بينما تقبل جميع الأوامر والأوامر الفرعية والخيارات أسماءً بديلة بالإنجليزية). نرحّب بطلبات السحب (PRs) الخاصة بالترجمة والتعريب.
- **تمثيل مسطَّح بصيغة JSONL:** تُخزَّن الحقائق الزمنية في ملف JSONL للإلحاق فقط، وليس في قاعدة بيانات بيانية (Graph DB).
- **بدون خادم لغة (LSP):** يبني الأمر `hafiza code` خريطة رموز مخزَّنة مؤقتاً بالاعتماد على `ast` في Python، والتعبيرات النمطية الخاصة بكل لغة، و`ripgrep`؛ ولا يجري تحليلاً كاملاً للأنواع.
- **خطافات جاهزة لـ Claude Code فقط:** يتوفر الربط الجاهز للخطافات لبيئة Claude Code (`./install.sh --claude-hooks`). أما الوكلاء الآخرون (Codex وGemini/Antigravity وغيرهم) فيستدعون أداة `hafiza` مباشرة عبر التعليمات الموجودة في `AGENTS.md`.
- **جدولة موجَّهة أولاً لنظام Linux:** تعتمد المؤقِّتات المدمجة على `systemd --user`؛ ويحتاج مستخدمو macOS إلى إعداد `launchd` أو `cron`.

---

## خارطة الطريق

- توطين رسائل مخرجات CLI (بدءاً بالإنجليزية ثم لغات إضافية).
- قوالب خطافات لبيئات وكلاء إضافية تتجاوز Claude Code.
- اختبارات معيارية تقيس إتمام المهام البرمجية الفعلية وكفاءة استهلاك التوكنات، تتجاوز اختبارات الاستكشاف المباشر.
- قوالب `launchd` بصيغة plist جاهزة للاستخدام على macOS لجدولة الدمج الليلي والمراقبة والموجز الصباحي.

---

## ملاحظات حول المشروع

بُني هذا المشروع في ليلة واحدة بواسطة مطوِّر واحد نسّق فريقاً صغيراً من وكلاء البرمجة (تولّى Claude دور القائد لكتابة الاختبارات والمراجعة، بينما نفّذت نماذج Gemini الوحدات البرمجية بالتوازي في مسارات مستقلة). تتكوّن الشيفرة المصدرية من نحو 6,000 سطر (بما في ذلك الاختبارات) بلغة Python 3.10+ خالصة باستخدام المكتبة القياسية فقط، موزَّعةً على وحدات صغيرة أحادية الغرض، ومغطّاة بـ 70 اختباراً وحدوياً تعمل عبر GitHub Actions على إصدارات Python من 3.10 إلى 3.13.

نرحّب بالمساهمات — راجع [CONTRIBUTING.md](../../CONTRIBUTING.md) و[docs/ARCHITECTURE.md](../ARCHITECTURE.md). مرخَّص بموجب رخصة [MIT](../../LICENSE).
