"""Unutma eğrisi: konu kartlarını yenilik, kullanım, açıklık ve sabitliğe göre puanlar."""
from __future__ import annotations

import argparse
import math
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import ortak

_GIZLI = ortak.GIZLI
_ACIK_RE = re.compile(
    r"açık:|sonraki adım|sıradaki|bekliyor|bekleniyor|karar:"
)


def _kucult(metin: str) -> str:
    """Türkçe 'İ'.casefold() -> 'i\\u0307' birleşik noktasını temizler."""
    return metin.casefold().replace("\u0307", "")


# Başlığı ayırt etmeyen sık sözcükler ve alan adı ekleri.
_DURAK = {"ve", "ile", "için", "icin", "the", "and", "for", "com", "net", "org", "www", "http", "https"}


def _anahtar_kelimeler(baslik: str) -> list[str]:
    """Başlıktan (parantez içi dahil) en ayırt edici iki sözcük: rakamlı olanlar (STM32) önce, sonra en uzunlar.

    Kısa ve genel sözcükler ("site") ilgisiz notlarda da geçip kullanımı şişirdiği için geri planda kalır.
    """
    adaylar = [k for k in re.findall(r"[^\W_]{3,}", _kucult(baslik))
               if any(h.isalpha() for h in k) and k not in _DURAK]
    tekil = list(dict.fromkeys(adaylar))
    tekil.sort(key=lambda k: (not any(h.isdigit() for h in k), -len(k)))
    return tekil[:2]


def _say(metin: str, kelime: str) -> int:
    """Sözcüğün yalnız sözcük başında başlayan geçişleri (Türkçe ek alabilir: "taramaları")."""
    return len(re.findall(r"(?<![^\W_])" + re.escape(kelime), metin))


def kullanim_say(basliklar: list[str], gun: int = 30) -> dict[str, int]:
    """Son `gun` günde değişmiş günlük/arşiv/receipt dosyalarında başlık geçişini sayar."""
    if not basliklar:
        return {}
    sinir_ts = (ortak.simdi() - timedelta(days=gun)).timestamp()
    adaylar: list[Path] = []
    if ortak.SESSIONS.is_file():
        adaylar.append(ortak.SESSIONS)
    adaylar.extend(ortak.oturum_arsivleri())
    receipts = ortak.VAULT / "receipts"
    if receipts.is_dir():
        adaylar.extend(sorted(receipts.glob("*.md")))

    metinler: list[str] = []
    for yol in adaylar:
        try:
            if yol.stat().st_mtime >= sinir_ts:
                metinler.append(_kucult(yol.read_text(encoding="utf-8", errors="ignore")))
        except OSError:
            continue

    sonuc: dict[str, int] = {}
    for baslik in basliklar:
        anahtarlar = _anahtar_kelimeler(baslik)
        sonuc[baslik] = sum(_say(m, k) for m in metinler for k in anahtarlar) if anahtarlar else 0
    return sonuc


def sabit_mi(kart: ortak.Kart) -> bool:
    """Kartın sabitlenmiş ([sabit], [pinned] veya HAFIZA_SABIT öneki) olup olmadığını döner."""
    baslik_k = _kucult(kart.baslik)
    govde_k = _kucult(kart.govde)
    if "[sabit]" in baslik_k or "[sabit]" in govde_k or "[pinned]" in baslik_k or "[pinned]" in govde_k:
        return True
    onekler = [
        _kucult(o.strip())
        for o in os.environ.get("HAFIZA_SABIT", "").split(",")
        if o.strip()
    ]
    temiz_baslik = baslik_k.lstrip()
    return any(temiz_baslik.startswith(onek) for onek in onekler)


_TR_AYLAR = ("oca", "şub", "mar", "nis", "may", "haz", "tem", "ağu", "eyl", "eki", "kas", "ara")
_TR_TARIH_RE = re.compile(r"\b(\d{1,2})\s+(" + "|".join(_TR_AYLAR) + ")")


def _tr_tarihler(metin: str, bugun: date) -> list[date]:
    """'25 Ara', '3 Oca' gibi yılsız Türkçe gün-ay tarihleri. Yıl bugünün yılı; 180 günden
    eski çıkarsa bir sonraki yıl (19 Ara'da "3 Oca" = gelecek Ocak). ortak.tarihler ISO kalır:
    model koruması ISO tarih bekler."""
    bulunan: list[date] = []
    for gun, ay in _TR_TARIH_RE.findall(_kucult(metin)):
        try:
            tarih = date(bugun.year, _TR_AYLAR.index(ay) + 1, int(gun))
            if (bugun - tarih).days > 180:
                tarih = date(bugun.year + 1, tarih.month, tarih.day)
        except ValueError:
            continue
        bulunan.append(tarih)
    return bulunan


def en_yeni_tarih(metin: str, bugun: date) -> date | None:
    """ISO ve Türkçe gün-ay tarihlerinin en yenisi."""
    hepsi = ortak.tarihler(metin) + _tr_tarihler(metin, bugun)
    return max(hepsi) if hepsi else None


def kart_puani(kart: ortak.Kart, bugun: date, kullanim: int) -> float:
    """Tek bir konu kartının unutma eğrisi puanını (0..2 arası) hesaplar."""
    en_yeni = en_yeni_tarih(kart.metin(), bugun)
    if en_yeni is None:
        yenilik = 0.2
    else:
        gun_farki = max(0, (bugun - en_yeni).days)
        yenilik = 0.5 ** (gun_farki / 14)

    kul = min(1.0, math.log1p(max(0, kullanim)) / math.log1p(100))
    govde_k = _kucult(kart.govde)
    acik = 1.0 if _ACIK_RE.search(govde_k) else 0.0
    sabit_durum = sabit_mi(kart)
    sabit = 1.0 if sabit_durum else 0.0

    puan = round(0.45 * yenilik + 0.25 * kul + 0.2 * acik + 0.1 * sabit, 3)
    if sabit_durum:
        puan = round(puan + 1.0, 3)
    return puan


def sec(
    kartlar: list[ortak.Kart], butce: int, bugun: date | None = None
) -> tuple[list[ortak.Kart], list[tuple[ortak.Kart, float]]]:
    """Bütçe içinde kalacak şekilde puan sırasıyla kart seçer; kaynak sırasını korur."""
    hedef_gun = bugun if bugun is not None else ortak.simdi().date()
    kullanimlar = kullanim_say([k.baslik for k in kartlar])
    puanli = [
        (idx, kart, kart_puani(kart, hedef_gun, kullanimlar.get(kart.baslik, 0)))
        for idx, kart in enumerate(kartlar)
    ]
    sirali = sorted(puanli, key=lambda x: (-x[2], x[0]))

    secilen_idx: set[int] = set()
    dusenler: list[tuple[ortak.Kart, float]] = []
    toplam = 0
    for idx, kart, puan in sirali:
        uzunluk = len(kart.metin()) + 1
        if toplam + uzunluk <= butce:
            toplam += uzunluk
            secilen_idx.add(idx)
        else:
            dusenler.append((kart, puan))

    secilenler = [k for idx, k in enumerate(kartlar) if idx in secilen_idx]
    return secilenler, dusenler


def main(argv: list[str] | None = None) -> int:
    """puan CLI giriş noktası."""
    parser = argparse.ArgumentParser(prog="hafiza puan")
    parser.add_argument("--butce", type=int, default=8000)
    args = parser.parse_args(argv)

    if not ortak.TOPICS.is_file():
        print(f"{ortak.TOPICS.name} bulunamadı.")
        return 0

    _, kartlar, _ = ortak.kartlari_ayir(ortak.TOPICS.read_text(encoding="utf-8"))
    bugun = ortak.simdi().date()
    kullanimlar = kullanim_say([k.baslik for k in kartlar])
    secilenler, _ = sec(kartlar, args.butce, bugun=bugun)
    secilen_id = {id(k) for k in secilenler}

    satirlar = [
        (
            kart_puani(k, bugun, kullanimlar.get(k.baslik, 0)),
            len(k.metin()) + 1,
            ortak.en_yeni_tarih(k.metin()),
            id(k) in secilen_id,
            k.baslik,
        )
        for k in kartlar
    ]
    satirlar.sort(key=lambda x: -x[0])

    print(f"{'PUAN':>6}  {'UZUN':>5}  {'TARİH':<10}  {'DURUM':<7}  BAŞLIK")
    for puan, uzunluk, tarih, tut, baslik in satirlar:
        if _GIZLI.search(baslik):
            continue
        tarih_str = tarih.isoformat() if tarih else "-"
        durum = "TUT" if tut else "DÜŞER"
        print(f"{puan:6.3f}  {uzunluk:5d}  {tarih_str:<10}  {durum:<7}  {baslik}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
