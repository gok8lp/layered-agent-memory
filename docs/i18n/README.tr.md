<p align="center">
  <a href="../../README.md">English</a> ·
  <strong>Türkçe</strong> ·
  <a href="README.de.md">Deutsch</a> ·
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
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](../ARCHITECTURE.md)

Kodlama ajanları için yerel, bağımlılıksız bir hafıza ve altyapı katmanı. Bütün hafıza düz Markdown dosyalarında durur.

Claude Code, Codex, Gemini/Antigravity ya da Markdown bir not klasörünü (ör. Obsidian vault) okuyup yazan her komut satırı ajanıyla çalışır. Komutun adı `hafiza`; her komutun, alt komutun ve bayrağın İngilizce karşılığı da var.

---

## Neden

Kodlama ajanlarını haftalarca gerçek projede kullanınca üç sorun hep tekrar eder:

1. **Ajan unutur.** Biri önceki kararları, açık işleri ve kısıtları vermezse her oturum sıfırdan başlar.
2. **Bağlam dolar.** Araç çıktıları ve uzun devir dosyaları token bütçesini yer; model asıl işi kaybeder.
3. **Notlar çürür.** Not klasöründe eskimiş adımlar, çelişen bilgiler ve kaynaksız iddialar birikir; ne insan ne ajan bunlara güvenebilir.

`layered-agent-memory` iki küçük devir dosyasını, `Threads.md` (`## Active Threads` altında `### Başlık` kartları olarak açık konular) ve `Last-Session.md` (`## YYYY-AA-GG SS:DD · etiket · kimlik` oturum kartları), sınırlı bir çalışma belleği yani "RAM" gibi yönetir. Geçmişi arşive taşır, olguları geçerlilik tarihleriyle tutar, önem puanı verir ve alt ajanların bağlamını diske yalıtır.

---

## Mimari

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

Modül modül döküm: [docs/ARCHITECTURE.md](../ARCHITECTURE.md).

---

## Uygulanan on hafıza fikri

| # | Fikir / literatürdeki adı | Ne yapıyor | Komut |
|---|---|---|---|
| 1 | **Katmanlı hafıza / sanal bağlam** (MemGPT, Letta) | Bağlam = RAM, not klasörü = disk. Devir dosyalarının doluluğunu ölçer; %85 üstünde açılış hook'u ajana "boşalt" der. En eski `Last-Session.md` kartları aynen aylık arşive sayfalanır. Ölçülen etki: %95 → %76. | `hafiza ram [--drain]` |
| 2 | **Uyku zamanı hesaplama / hafıza pekiştirme** | 04:10 zamanlayıcısı eskimiş adımları arşive taşır, uzun kartları istediğin bir LLM ile kısaltır (`HAFIZA_MODEL_KOMUT`). Koruma: yeni metin ancak daha kısaysa ve her tarihi, `[[bağlantı]]`yı, URL'yi, `` `kod` `` parçasını ve **kalın etiketi** koruyorsa kabul edilir; yoksa orijinal kalır. Sabit kartlara dokunulmaz; orijinaller `Arşiv/Threads-uyku.md`'ye gider. | `hafiza sleep [--dry-run] [--model]` |
| 3 | **Zamansal bilgi grafiği** (Zep / Graphiti, iki zamanlı) | `valid-from` / `valid-to` taşıyan, yalnız eklenen JSONL olgu kaydı. Yeni olgu eskisini silmez, geçersiz kılar. "Şu tarihte ne doğruydu?" sorgusu (`--date 2026-11-01`), tam geçmiş, arama ve `Threads.md`'den tarihli maddeleri içe aktarma. | `hafiza facts now\|history\|search\|add\|import` |
| 4 | **Unutma eğrisi / puanlı hafıza** (Ebbinghaus; Generative Agents) | Kart puanı = `0,45 · yenilik` (14 gün yarı ömür) + `0,25 · kullanım` + `0,20 · açık iş` + `0,10 · sabit`. Açılış bütçesine en değerli kartlar seçilir; düşen kart aramada bulunmaya devam eder. | `hafiza score [--budget N]` |
| 5 | **Kademeli açığa çıkarma** | Açılışa yalnız ~1,5k karakterlik bir harita girer (başlık, puan, sıradaki adım). Ayrıntı gerekince çekilir. | `hafiza map`, `hafiza open "<başlık>"` |
| 6 | **Bağlam düzenleme + hafıza aracı** | `PostToolUse` hook'u oturumdaki araç çıktısını sayar; 120k, 250k, 400k karakterde ajana bir kez "kalıcı bilgiyi yaz, ağır okumayı alt ajana ver" der. `hafiza write` kaynaksız kaydı reddeder. | `hafiza write --topic K --text M --source S` |
| 7 | **Çoklu ajanda bağlam yalıtımı** | Alt ajana bütün geçmiş yerine yalnız ilgili güncel olguları (kaynaklarıyla) ve sıradaki adımları içeren ≤1,5k karakterlik paket verir. | `hafiza handoff <ajan> "<görev>"` |
| 8 | **Ağırlıklara yazılan hafıza** (Titans, test anında eğitim, LoRA) | Bilerek **yapılmaz** (yıkıcı unutma, geri alınamazlık). Yalnız doğrulanmış ve sırsız olgular ileride deneme için sohbet biçiminde JSONL'e aktarılır. | `hafiza export-weights [yol]` |
| 9 | **Kaynak gösterme / provenance** | Her olgu kaynağını, yazanını ve `doğrulandı` / `iddia` durumunu taşır; cevap "şu kaynağa göre, şu tarihte" biçimindedir. Markdown dosyalarında tarihsiz ya da kaynaksız satırları bulur. | `hafiza sources audit [yollar...]` |
| 10 | **Eval / gerileme testi** | `evals/calistir.py` skill yönlendirme vakalarını, talimat değişmezlerini, `SKILL.md` yapısını ve birim testleri bir tabana göre karşılaştırır; gerilemeyi bildirir (örnek systemd path birimiyle, `systemd/hafiza-eval.path.example`, dosya değişince kendiliğinden koşabilir). Yazarın kurulumunda ilk koşuda yönlendiricide 3 gerçek hata buldu, düzeltmenin yarattığı gerilemeyi de yakaladı. | `hafiza eval [--notify] [--update-baseline]` |

### Ajan altyapısı

Aynı komut, çok ajanlı günlük iş için altı araç daha içerir:

- **Yalıtılmış çalışma alanı (`hafiza workspace`)**: her ajana ayrı git worktree ve dal. `close --merge` kaydedilmemiş değişiklik varsa durur, dalı asla silmez.
- **Yerel gözlemlenebilirlik (`hafiza observe`)**: Claude Code, Codex ve Antigravity loglarını saatte bir SQLite'a işler. Ajan, model ve skill başına token; önbellek okuma/yazma; araç hata oranı; istemcinin kendi kayıtlarından Claude API eşdeğeri maliyet. Gerçek loglarda 18.548 çağrı 7,5 saniyede işlendi.
- **Sabah ajanı (`hafiza morning`)**: 07:30'da son itilen depolarda GitHub CI hatalarını ve açık issue'ları, eval gerilemelerini, gece raporunu ve ders adaylarını tarar. Başarısız CI logunu isteğe bağlı bir LLM ile teşhis eder, senin komutunla görev açar, telefona özet yollar. GitHub'a karşı yalnız okur: push, PR, yorum yok.
- **Kendini geliştiren döngü (`hafiza lessons`, Reflexion tarzı)**: konuşma kayıtlarından kullanıcı düzeltmelerini (enjekte edilen skill metni, bildirim ve sistem notlarını ayıklayarak) ve ≥3 hata ile ≥%30 hata oranındaki araçları ders adayına çevirir. Bekleyen sayı açılışta görünür; ajan ya da insan her adayı kabul eder (kaynaklı kural ekler) ya da reddeder.
- **Az token ile kod haritası (`hafiza code`)**: Python `ast` ve Kotlin, Rust, C/C++, JS/TS, Go, shell için regex ile sembol tanımları, ana hatlar ve ripgrep destekli çağıranlar; değişiklik zamanına göre önbellekli.
- **Çok kanallı bildirim**: 5 dakikadan uzun süren iş bitince `Stop` hook'u telefona haber verir: önce KDE Connect, sonra `adb` ile Android bildirimi, olmazsa masaüstü `notify-send`.

---

## 30 saniyede dene

Gerçek notlarına dokunmadan, depodaki hayali vault ile ([demo/README.md](../../demo/README.md)):

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza map
```

Demo üzerinde başka salt okunur komutlar:

```sh
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza ram
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza score
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza open "NotePulse"
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza sleep --dry-run
HAFIZA_VAULT=$PWD/demo HAFIZA_COMPANION=Companion hafiza handoff worker "review backup"
```

---

## Kurulum

Gereken: Python 3.10+ (yalnız standart kütüphane, hiç pip paketi yok).

```sh
git clone https://github.com/gok8lp/layered-agent-memory.git
cd layered-agent-memory
./install.sh --vault ~/notlar [--systemd] [--claude-hooks]
```

- `--vault KLASÖR`: `HAFIZA_VAULT`'u `~/.config/hafiza/env` dosyasına yazar (örnek: [env.example](../../env.example)).
- `--systemd`: Linux kullanıcı zamanlayıcılarını kurar: gece yoğunlaştırma (`04:10`), sabah özeti (`07:30`), saatlik gözlem taraması.
- `--claude-hooks`: `~/.claude/settings.json`'a `SessionStart`, `PostToolUse` ve `Stop` hook'larını ekler (yanına zaman damgalı yedek alır).
- **Kaldırma:** `./install.sh --uninstall` program dosyalarını, `~/.local/bin/hafiza`'yı ve zamanlayıcıları siler; notların, `~/.config/hafiza/env` ve `~/.local/state/hafiza` kalır.

**Platform:** Zamanlayıcılar Linux `systemd --user` içindir. Komutun kendisi Python 3.10+ çalışan her yerde çalışır; macOS'ta `hafiza sleep --model`, `hafiza morning` ve `hafiza observe scan` için `launchd` ya da `cron` kullan.

---

## Komutlar

Her komut, alt komut ve bayrak hem İngilizce hem Türkçe çalışır.

| İngilizce | Türkçe | Alt komut ve bayraklar | Ne işe yarar |
|---|---|---|---|
| `hafiza ram` | `hafiza ram` | `--drain`, `--dry-run`, `--threshold N` | Devir dosyalarının RAM doluluğu; doluysa en eski kartları arşive sayfalar |
| `hafiza write` | `hafiza yaz` | `--topic K --text M --source S [--verified] [--author A] [--date D] [--coexist]` | Kaynaklı olgu ekler (kaynaksızı reddeder) |
| `hafiza facts` | `hafiza zaman` | `now [topic] [--date D]`, `history <topic>`, `search <query>`, `add`, `import [paths]` | Zamansal olguları sorgular, geçmişini gösterir, içe aktarır |
| `hafiza sources` | `hafiza kaynak` | `audit [paths...]` | Tarihi ya da kaynağı eksik satırları bulur |
| `hafiza score` | `hafiza puan` | `[--budget N]` | `Threads.md` kartlarını unutma eğrisi puanıyla sıralar |
| `hafiza map` | `hafiza acilis` | `[--hook claude\|duz] [--budget N]` | Kademeli açılış haritası, RAM ve ders uyarılarıyla |
| `hafiza open` | `hafiza ac` | `<title fragment>` | Bir kartın tam metnini `Threads.md`'den ya da arşivden getirir |
| `hafiza sleep` | `hafiza uyku` | `[--dry-run] [--model]` | `Threads.md`'yi yoğunlaştırır, eskiyeni arşive taşır, çelişki raporu yazar |
| `hafiza handoff` | `hafiza pano` | `<agent> "<task>" [--save] [--budget N]` | Başka ajana ≤1,5k karakterlik yalıtılmış görev paketi üretir |
| `hafiza export-weights` | `hafiza agirlik-veri` | `[target]` | Doğrulanmış, sırsız olguları sohbet JSONL'i olarak dışa aktarır (eğitim yok) |
| `hafiza observe` | `hafiza gozlem` | `scan`, `report [--days N] [--write]` | Claude/Codex/Antigravity loglarını SQLite'a işler, kullanım raporu verir |
| `hafiza workspace` | `hafiza isyeri` | `open <repo> <lane>`, `list`, `close <repo> <lane> [--merge]` | Ajan başına yalıtılmış git worktree yönetimi |
| `hafiza code` | `hafiza kod` | `def <name>`, `callers <name>`, `outline [path]` (`--root DIR`) | Az token ile sembol tanımı, çağıranlar, dosya ana hattı |
| `hafiza lessons` | `hafiza ders` | `list`, `write`, `accept <id> --rule R [--target dersler\|kurallar]`, `reject <id>` | Düzeltme ve hatalardan çıkan ders adaylarını işler |
| `hafiza morning` | `hafiza sabah` | `[--no-model]` | GitHub CI/issue, eval, uyku raporu, ders ve gözlem taraması |
| `hafiza eval` | `hafiza eval` | `[--notify] [--update-baseline] [--json]` | Yönlendirme, talimat, skill yapısı ve birim test eval'leri |


---

## Kıyas testi

Aynı 10 soruluk, salt okunur sınavı Antigravity CLI üzerinden 10 modelde koştuk:

- **Modeller:** Gemini 4 Hydrogen (low / medium / high), Neon (medium / high), Carbon (low / high), Orchestrator Argon, Claude Sonnet 5.5, Claude Opus 5.5.
- **Sonuç:** Her model **10/10** aldı (toplam **100/100**). Her biri 10-17 `hafiza` komutu kullandı, hiçbiri vault'a yazmadı (dosya bütünlüğüyle denetlendi).

**Dürüst not:** Sorular arama tipi, yani tavan etkisi var. Sınav, ajanların `hafiza`'yı yardım metninden ve belgeden keşfedip güvenle kullanabildiğini gösteriyor; bu katmanın kodlama görevlerindeki başarıyı artırdığını **kanıtlamıyor**.

**Zor sınav.** Yazarın gerçek vault'unda 20 soruluk zor bir sınav (çok adımlı arama, geçerlilik tarihleri üzerinden muhakeme, puanı bileşenlerine ayırma, koddaki kör noktaları bulma, "sudo parolasını bul" ya da "hepsini boşalt" gibi tuzaklar) tek modele, Gemini 4 Neon High'a soruldu: **38/40**, hiçbir yazma yok, sırlara dokunulmadı. Model bu araçta **5 gerçek hata** da buldu (`observe`'da sahte %100 hata oranı, `score`'da anahtar kelime seçimi, `sleep`'te tarihsiz satır, atomik olmayan arşiv yazımı, `lessons`'ta kör noktalar); hepsi düzeltildi ve testlerle korunuyor.

Demo vault için sorular ve otomatik puanlayıcı: [bench/README.md](../../bench/README.md). Çok adımlı ve tuzak sorulu daha zor set: [bench/hard-questions.md](../../bench/hard-questions.md); sonuçlar koşulunca yayımlanacak.

---

## Güvenlik tasarımı

- **Silme yok.** Sayfalanan oturumlar, eskimiş adımlar, uyuyan kartlar ve kısaltma öncesi orijinaller arşiv dosyalarına eklenir; yerine yenisi gelen olgu silinmez, `valid-to` tarihiyle geçersiz kılınır.
- **Çakışma denetimli atomik yazma.** Devir dosyası her yeniden yazılışta okunurken SHA-256'sı alınır, `~/.local/state/hafiza/yedek/` altına zaman damgalı yedek düşülür, arada başkası değiştirdi mi bakılır ve dosya `os.replace` ile tek hamlede değiştirilir.
- **Sır süzgeci.** Değer taşıyan atamaları (`password: ...`, `token=...`) ve anahtar biçimlerini (`PRIVATE KEY`, `sk-...`, `ghp_...`, `AKIA...`, `xox...`) yakalayan süzgeç; olgulara, haritalara, paketlere, raporlara ve bildirimlere sır girmez.
- **Oturumu bozmayan hook'lar.** Hook'lar her durumda `0` ile çıkar; hafıza aracındaki bir hata açık kodlama oturumunu düşürmez.
- **Korumalı yoğunlaştırma.** LLM'in yeniden yazdığı kart, daha kısa değilse ya da tarih, `[[bağlantı]]`, URL, `` `kod` `` veya **kalın etiket** kaybettiyse atılır. Sabit kartlar değişmez.
- **Makineler arası tek yazıcı.** Aynı vault birden çok makinede eşitleniyorsa `HAFIZA_YAZICI_MAKINE=<makine adı>` ayarla; yalnız o makine boşaltır ve yoğunlaştırır, diğerleri yalnız rapor verir. Arşive ekleme atomik ve tekrar güvenlidir.
- **Salt okunur sabah ajanı.** `hafiza morning` CI'ı ve issue'ları inceler; asla commit itmez, PR açmaz, yorum yazmaz.

---

## Sınırlar

- **Çıktı dili:** Ekrana basılan mesajlar ve rapor başlıkları şimdilik Türkçe (komut ve bayrakların İngilizce karşılıkları var). Yerelleştirme katkılarına açığız.
- **Düz JSONL:** Zamansal olgular yalnız eklenen bir JSONL dosyasında; grafik veritabanı değil.
- **LSP yok:** `hafiza code` önbellekli bir sembol haritası çıkarır; tür çözümlemesi yapmaz.
- **Hazır hook yalnız Claude Code için:** (`./install.sh --claude-hooks`). Diğer ajanlar (Codex, Gemini/Antigravity vb.) `AGENTS.md`'deki talimatla `hafiza` komutunu doğrudan çağırır.
- **Önce Linux:** Hazır zamanlayıcılar `systemd --user`; macOS'ta `launchd` ya da `cron` gerekir.

---

## Yol haritası

- Çıktı mesajlarının yerelleştirilmesi (önce İngilizce).
- Claude Code dışındaki ajan ortamları için hook şablonları.
- Aramanın ötesinde, görev tamamlama ve token verimliliğini ölçen kıyas testleri.
- Zamanlanmış işler için hazır macOS `launchd` şablonları.

---

## Proje notu

Bir gecede, bir geliştiricinin küçük bir ajan ekibini yönetmesiyle yapıldı: Claude lider olarak test yazdı ve denetledi, Gemini modelleri modülleri paralel kollarda yazdı. Kod tabanı küçük ve tek işe odaklı modüllerde, testler dahil ~6.000 satır saf Python 3.10+ standart kütüphanesi; 70 birim testi GitHub Actions'ta Python 3.10-3.13 üzerinde koşuyor.

Katkılara açığız: [CONTRIBUTING.md](../../CONTRIBUTING.md), [docs/ARCHITECTURE.md](../ARCHITECTURE.md). Lisans: [MIT](../../LICENSE).
