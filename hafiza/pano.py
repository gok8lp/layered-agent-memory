"""Ajanlar arası yalnız gereken bilgi paketi üreticisi."""
from __future__ import annotations

import argparse
import dataclasses
import re
import sys

import acilis
import ortak
import zaman

_GIZLI = ortak.GIZLI
_BASLIK_NOTU = "Alt ajana yalnız bu paketi ver; bütün geçmişi yollama."


def _kucult(metin: str) -> str:
    """Türkçe 'İ'.casefold() birleşik noktasını temizler."""
    return metin.casefold().replace("\u0307", "")


def _kelimeler(metin: str) -> list[str]:
    """Metindeki 4+ harfli tekil kelimeleri sırayla çıkarır."""
    return list(dict.fromkeys(re.findall(r"[^\W\d_]{4,}", _kucult(metin))))


def _gizli_temizle(metin: str) -> str:
    return "\n".join(s for s in metin.splitlines() if not _GIZLI.search(s)).strip()


def _ilgili_olgular(kelimeler: list[str], limit: int = 3) -> list[str]:
    if not kelimeler:
        return []
    eslesen: dict[str, tuple[int, zaman.Olgu]] = {}
    for kelime in kelimeler:
        for olgu in zaman.ara(kelime):
            if olgu.bitis is not None:
                continue
            if _GIZLI.search(olgu.konu) or _GIZLI.search(olgu.metin) or _GIZLI.search(olgu.kaynak):
                continue
            icerik = _kucult(f"{olgu.konu}\n{olgu.metin}")
            skor = sum(1 for k in kelimeler if k in icerik)
            eslesen[olgu.id] = (skor, olgu)
    sirali = sorted(
        eslesen.values(),
        key=lambda x: (-x[0], x[1].dogrulama != "dogrulandi", _ters_tarih(x[1].baslangic)),
    )
    return [f"- {zaman.alinti(_kisalt(o))}" for _, o in sirali[:limit]]


def _ters_tarih(tarih: str) -> int:
    """Yeni tarih önce gelsin diye YYYY-MM-DD'yi negatif sayıya çevirir."""
    return -int(tarih.replace("-", "")[:8] or 0)


def _kisalt(o: zaman.Olgu, en_cok: int = 180) -> zaman.Olgu:
    """Paket kısa kalsın: metni kırpar, kaynak/tarih bilgisini korur."""
    if len(o.metin) <= en_cok:
        return o
    return dataclasses.replace(o, metin=o.metin[: en_cok - 3].rstrip() + "...")


def _ilgili_kartlar(kelimeler: list[str], en_cok: int = 3) -> tuple[list[str], str | None]:
    """Görev kelimelerini başlıkta (2 puan) ya da gövdede (1 puan) taşıyan en ilgili kartlar."""
    if not kelimeler or not ortak.TOPICS.is_file():
        return [], None
    kelime_kumesi = set(kelimeler)
    _, kartlar, _ = ortak.kartlari_ayir(ortak.TOPICS.read_text(encoding="utf-8"))
    puanli: list[tuple[int, ortak.Kart]] = []
    for kart in kartlar:
        if _GIZLI.search(kart.baslik):
            continue
        baslikta = len(kelime_kumesi & set(_kelimeler(kart.baslik)))
        govdede = len(kelime_kumesi & set(_kelimeler(kart.govde)))
        if baslikta or govdede:
            puanli.append((2 * baslikta + govdede, kart))
    puanli.sort(key=lambda x: -x[0])
    satirlar: list[str] = []
    for _, kart in puanli[:en_cok]:
        adim = acilis._siradaki_adim(kart.govde)
        satir = f"- {kart.baslik} → {adim}" if adim else f"- {kart.baslik}"
        if not _GIZLI.search(satir):
            satirlar.append(satir)
    ilk_baslik = puanli[0][1].baslik if puanli else None
    return satirlar, ilk_baslik


def paket(gorev: str, alici: str, butce: int = 1500) -> str:
    """Alıcıya görev için gerekli olgular ve ilgili konu kartı adımlarından oluşan kısa paket üretir."""
    if butce <= 0:
        return ""
    temiz_gorev = _gizli_temizle(gorev)
    temiz_alici = _gizli_temizle(alici) or "alici"
    kelimeler = _kelimeler(temiz_gorev)

    olgu_satirlari = _ilgili_olgular(kelimeler, limit=3)
    kart_satirlari, ilk_baslik = _ilgili_kartlar(kelimeler)
    ipucu = ilk_baslik or (kelimeler[0] if kelimeler else "konu")
    ayrinti_satiri = f'Ayrıntı: `hafiza ac "{ipucu}"`, `hafiza zaman ara "{ipucu}"`'

    temel = [
        _BASLIK_NOTU,
        f"Alıcı: {temiz_alici}",
        f"Görev: {temiz_gorev}",
    ]
    cikti_satirlari = list(temel)
    toplam = len("\n".join(cikti_satirlari))
    alt_rezerv = len(ayrinti_satiri) + 1
    if toplam + alt_rezerv > butce:
        alt_rezerv = 0

    def _bolum_ekle(baslik: str, maddeler: list[str]) -> None:
        nonlocal toplam
        if not maddeler:
            return
        baslik_ek = len(baslik) + 2
        if toplam + baslik_ek + len(maddeler[0]) + 1 + alt_rezerv > butce:
            return
        cikti_satirlari.append("")
        cikti_satirlari.append(baslik)
        toplam += baslik_ek
        for madde in maddeler:
            ek = len(madde) + 1
            if toplam + ek + alt_rezerv <= butce:
                cikti_satirlari.append(madde)
                toplam += ek
            else:
                break

    _bolum_ekle("## İlgili güncel olgular", olgu_satirlari)
    _bolum_ekle("## İlgili aktif konular", kart_satirlari)

    if toplam + len(ayrinti_satiri) + 2 <= butce:
        cikti_satirlari.append("")
        cikti_satirlari.append(ayrinti_satiri)
    elif toplam + len(ayrinti_satiri) + 1 <= butce:
        cikti_satirlari.append(ayrinti_satiri)

    metin = "\n".join(cikti_satirlari)
    return metin[:butce] if len(metin) > butce else metin


def main(argv: list[str] | None = None) -> int:
    """pano CLI giriş noktası."""
    parser = argparse.ArgumentParser(prog="hafiza pano")
    parser.add_argument("alici")
    parser.add_argument("gorev", nargs="+")
    parser.add_argument("--kaydet", action="store_true")
    parser.add_argument("--butce", type=int, default=1500)
    args = parser.parse_args(argv)

    metin = paket(" ".join(args.gorev), args.alici, butce=args.butce)
    if args.kaydet:
        guvenli_alici = re.sub(r"[^a-zA-Z0-9._-]+", "-", args.alici).strip("-") or "alici"
        hedef = ortak.DURUM / "pano" / f"{ortak.simdi():%Y%m%d-%H%M%S}-{guvenli_alici}.md"
        hedef.parent.mkdir(parents=True, exist_ok=True)
        ortak.atomik_yaz(hedef, metin + "\n")
    print(metin)
    return 0


if __name__ == "__main__":
    sys.exit(main())
