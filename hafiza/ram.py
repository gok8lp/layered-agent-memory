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
    """Eşiği aşan dosya varsa tek satır RAM uyarısı döndürür, yoksa boş dize."""
    asanlar = [d for d in durum() if float(d["yuzde"]) >= esik]
    if not asanlar:
        return ""
    parcalar = [
        f"{d['ad']} %{int(round(float(d['yuzde'])))} ({d['boyut']}/{d['sinir']})"
        for d in asanlar
    ]
    return f"RAM uyarısı: {', '.join(parcalar)}. İş bitmeden `hafiza ram --bosalt` çalıştır."


def bosalt(kuru: bool = False, esik: int = 85) -> str:
    """Eşik üstündeki hafıza dosyalarını uygun sıkıştırıcı ile boşaltır."""
    izinli, neden = ortak.yazici_makine_mi()
    if not izinli and not kuru:
        return neden
    asanlar = {str(d["ad"]): d for d in durum() if float(d["yuzde"]) >= esik}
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
            sonuc_uyku = uyku.calistir(kuru=kuru, model=None)
            rapor.append(f"{konu}{etiket}: uyku (kuralla) -> {sonuc_uyku}")
            # Kural yetmediyse ve gerçek koşuysa modelle yoğunlaştır (koruma: tarih/bağlantı/kod kaybı yok).
            if not kuru and os.environ.get("HAFIZA_MODEL_KOMUT", "").strip() and sonuc_uyku["sonra"] * 100 >= esik * sinir[konu]:
                sonuc_model = uyku.calistir(kuru=False, model="evet", uzun_kart=700)
                rapor.append(f"{konu}: uyku (model) -> {sonuc_model}")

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
