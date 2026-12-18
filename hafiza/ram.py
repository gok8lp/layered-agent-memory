"""Hafıza katmanları: hafıza klasörü dosyalarının doluluk ölçümü ve boşaltımı."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import ortak

KONU_SINIRI = 8000
OTURUM_SINIRI = 3000


def varsayilan_sinirlar() -> dict[str, int]:
    """Kullanılan düzendeki dosya adlarıyla (Topics.md/Sessions.md ya da eski adlar) varsayılan sınırlar."""
    return {ortak.TOPICS.name: KONU_SINIRI, ortak.SESSIONS.name: OTURUM_SINIRI}

# Açılış bütçesi: oturum başında okunan hafıza dosyalarının toplam karakter tavanı.
ACILIS_BUTCE = 9000
LS_TAVAN = 2550  # oturum dosyası tetiği: 0.85 x 3000
HISTEREZIS = 600
HEDEF_ALT = 2000
SABIT_KAYNAKLAR = ("Rules.md", "Profile.md", "Log.md", "Core.md", "Kurallar.md", "Journal.md")


def _sinir_oku(veri: object) -> dict[str, int] | None:
    """JSON sözlüğünden geçerli pozitif dosya sınırlarını ayıklar.

    Anahtar yeni ya da eski dosya adı olabilir ("Topics.md" ya da "Threads.md" aynı dosyayı sınırlar).
    """
    if not isinstance(veri, dict):
        return None
    kaynak = veri.get("limits") if isinstance(veri.get("limits"), dict) else veri
    sonuc = varsayilan_sinirlar()
    degisti = False
    for ad in list(sonuc):
        for anahtar in ortak.ad_esdegerleri(ad):
            deger = kaynak.get(anahtar)
            if isinstance(deger, int) and not isinstance(deger, bool) and deger > 0:
                sonuc[ad] = deger
                degisti = True
                break
    return sonuc if degisti else None


def sinirlar() -> dict[str, int]:
    """HAFIZA_SINIRLAR_DOSYASI JSON dosyasından sınırları okur; yoksa varsayılanları döndürür."""
    yol_str = os.environ.get("HAFIZA_SINIRLAR_DOSYASI", "").strip()
    if yol_str:
        yol = Path(yol_str).expanduser()
        if yol.is_file():
            try:
                veri = json.loads(yol.read_text(encoding="utf-8"))
                okunan = _sinir_oku(veri)
                if okunan is not None:
                    return okunan
            except (OSError, json.JSONDecodeError, UnicodeDecodeError):
                pass
    return varsayilan_sinirlar()


def _ortam_sayi(ad: str) -> int | None:
    try:
        deger = int(os.environ.get(ad, "").strip())
    except ValueError:
        return None
    return deger if deger > 0 else None


def threads_esikleri() -> tuple[int, int]:
    """Konu dosyası (Topics.md) için (tetik, hedef) karakter eşiği.

    Kural: açılıştaki kaynakların toplamı 9000'i aşmasın. Bu yüzden
    tetik = ACILIS - (Rules + Profile + Log) - LS_TAVAN, hedef = tetik - 600;
    Sabit dosyalar (Rules, Profile, Log) büyürse konu hedefi kendiliğinden küçülür. Hedef en az 2000, en çok
    0.7 x konu sınırı. HAFIZA_KONU_HEDEF (eski adı HAFIZA_THREADS_HEDEF) formülün yerine geçer,
    HAFIZA_ACILIS_BUTCE açılış bütçesini değiştirir. Tetik her zaman hedef + 600.
    """
    hedef = _ortam_sayi("HAFIZA_KONU_HEDEF") or _ortam_sayi("HAFIZA_THREADS_HEDEF")
    if hedef is None:
        acilis = _ortam_sayi("HAFIZA_ACILIS_BUTCE") or ACILIS_BUTCE
        sabit = 0
        for ad in SABIT_KAYNAKLAR:
            yol = ortak.MEMORY / ad
            if yol.is_file():
                sabit += len(yol.read_text(encoding="utf-8"))
        hedef = acilis - sabit - LS_TAVAN - HISTEREZIS
        hedef = max(HEDEF_ALT, min(hedef, int(0.7 * sinirlar()[ortak.TOPICS.name])))
    return hedef + HISTEREZIS, hedef


def _son_uyku_asimi() -> bool:
    """Son uyku raporu yalnız sabit/sır içeren kartlar kaldığı için hedefe inemediğini söylüyor mu?"""
    yol = ortak.VAULT / "knowledge" / "uyku-raporu.md"
    try:
        return "- Aşım: 1" in yol.read_text(encoding="utf-8")
    except OSError:
        return False


def _asanlar(esik: int) -> dict[str, dict[str, object]]:
    """Boşaltılması gereken dosyalar: oturum dosyası yüzde eşiğiyle, konu dosyası açılış tetiğiyle."""
    tetik, _ = threads_esikleri()
    sonuc: dict[str, dict[str, object]] = {}
    for d in durum():
        if d["ad"] == ortak.TOPICS.name:
            if int(d["boyut"]) >= tetik:
                sonuc[str(d["ad"])] = d
        elif float(d["yuzde"]) >= esik:
            sonuc[str(d["ad"])] = d
    return sonuc


def durum() -> list[dict[str, object]]:
    """Her izlenen hafıza dosyası için ad, boyut, sınır ve yüzde döndürür."""
    sonuc: list[dict[str, object]] = []
    for ad, sinir in sinirlar().items():
        yol = ortak.MEMORY / ad
        boyut = len(yol.read_text(encoding="utf-8")) if yol.is_file() else 0
        yuzde = round((boyut * 100) / sinir, 1) if sinir > 0 else 0.0
        sonuc.append({"ad": ad, "boyut": boyut, "sinir": sinir, "yuzde": yuzde})
    return sonuc


def uyari(esik: int = 85) -> str:
    """Eşiği aşan dosya varsa tek satır RAM uyarısı döndürür, yoksa boş dize.

    Yazıcı olmayan makinede (HAFIZA_YAZICI_MAKINE) boşaltma reddedilir; orada uyarı
    uygulanamayan bir talimat olur, bu yüzden boş döner. Yazıcı makine kendisi boşaltır.
    """
    if not ortak.yazici_makine_mi()[0]:
        return ""
    asanlar = list(_asanlar(esik).values())
    if not asanlar:
        return ""
    parcalar = [
        f"{d['ad']} %{int(round(float(d['yuzde'])))} ({d['boyut']}/{d['sinir']})"
        for d in asanlar
    ]
    ek = ""
    if any(d["ad"] == ortak.TOPICS.name for d in asanlar) and _son_uyku_asimi():
        ek = " Son uyku hedefe inemedi (yalnız sabit/sır içeren kartlar kaldı): konu dosyasını elle kısalt."
    return f"RAM uyarısı: {', '.join(parcalar)}. İş bitmeden `hafiza ram --bosalt` çalıştır.{ek}"


def bosalt(kuru: bool = False, esik: int = 85) -> str:
    """Eşik üstündeki hafıza dosyalarını uygun sıkıştırıcı ile boşaltır.

    Konu dosyası açılış tetiğinde (threads_esikleri) tek bir modelsiz uyku koşusuyla hedefe
    iner; bütçeyi kart sayfalaması garanti eder. Model yalnız gece servisinde çalışır.
    """
    izinli, neden = ortak.yazici_makine_mi()
    if not izinli and not kuru:
        return neden
    asanlar = _asanlar(esik)
    if not asanlar:
        return "Eşik üstünde dosya yok; boşaltma gerekmedi."

    rapor: list[str] = []
    etiket = " (kuru)" if kuru else ""
    sinir = sinirlar()
    konu, oturum = ortak.TOPICS.name, ortak.SESSIONS.name
    if oturum in asanlar:
        import sayfala

        hedef = int(sinir[oturum] * 0.7)
        adet, boyut = sayfala.sayfala(hedef, kuru=kuru)
        rapor.append(f"{oturum}{etiket}: {adet} eski kart arşive sayfalandı, yeni boyut {boyut}")

    if konu in asanlar:
        try:
            import uyku
        except ImportError:
            rapor.append(f"{konu}: uyku.py yok")
        else:
            _, hedef = threads_esikleri()
            s = uyku.calistir(kuru=kuru, model=None, hedef=hedef)
            rapor.append(
                f"{ortak.TOPICS.name}{etiket}: {s['once']} → {s['sonra']} karakter (hedef {hedef}), "
                f"taşınan={s['tasinan_satir']}, uyuyan={s['uyuyan_kart']}, "
                f"aşım={s.get('asim', 0)}, çakışma={s.get('cakisma', 0)}"
            )

    return "\n".join(rapor)


def main(argv: list[str] | None = None) -> int:
    """ram CLI giriş noktası."""
    parser = argparse.ArgumentParser(prog="hafiza ram")
    parser.add_argument("--bosalt", action="store_true")
    parser.add_argument("--kuru", action="store_true")
    parser.add_argument("--esik", type=int, default=85)
    args = parser.parse_args(argv)

    if args.bosalt:
        print(bosalt(kuru=args.kuru, esik=args.esik))
        return 0

    for d in durum():
        print(f"{d['ad']:<16} {int(d['boyut']):>6}/{int(d['sinir']):<6} (%{float(d['yuzde']):.1f})")
    not_satiri = uyari(esik=args.esik)
    if not_satiri:
        print(not_satiri)
    return 0


if __name__ == "__main__":
    sys.exit(main())
