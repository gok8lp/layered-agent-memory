"""Last-Session sayfalama: RAM dolunca en eski oturum kartlarını aynen aylık arşive taşır.

İşletim sistemindeki sayfa değiştirme gibi: en yeni kartlar RAM'de (Last-Session.md) kalır,
eskiler diske (Arşiv/Last-Session-YYYY-MM.md) iner. Hiçbir satır silinmez; arşiv yalnız büyür.
Paralel oturumda başka kartı ezmemek için dosya okunduktan sonra değiştiyse yazmaz.
"""
from __future__ import annotations

import re

import ortak

KART_BASI = re.compile(r"^## (\d{4})-(\d{2})-\d{2}", re.MULTILINE)
EN_AZ_KART = 2  # en yeni iki kart her zaman RAM'de kalır


def kartlar(metin: str) -> tuple[str, list[str]]:
    """(ilk karttan önceki metin, kart metinleri) — kartlar dosyadaki sırada (yeni üstte)."""
    baslar = [m.start() for m in KART_BASI.finditer(metin)]
    if not baslar:
        return metin, []
    parcalar = [metin[b : baslar[i + 1] if i + 1 < len(baslar) else len(metin)] for i, b in enumerate(baslar)]
    return metin[: baslar[0]], parcalar


def sayfala(hedef: int, kuru: bool = False) -> tuple[int, int]:
    """Last-Session'ı hedef karakterin altına indirene kadar en alttaki (en eski) kartları taşır.

    Dönüş: (taşınan kart sayısı, yeni uzunluk).
    """
    yol = ortak.LAST_SESSION
    if not yol.is_file():
        return 0, 0
    metin = yol.read_text(encoding="utf-8")
    ilk_sha = ortak.sha(metin)
    onsoz, liste = kartlar(metin)
    tasinacak: list[str] = []
    while len(liste) > EN_AZ_KART and len(onsoz) + sum(map(len, liste)) > hedef:
        tasinacak.insert(0, liste.pop())
    yeni = onsoz + "".join(liste)
    if not tasinacak or kuru:
        return len(tasinacak), len(yeni)
    ortak.yedekle(yol)
    for kart in reversed(tasinacak):  # en eskiden yeniye, arşivde kronolojik kalsın
        _arsive_yaz(kart)
    ortak.atomik_yaz(yol, yeni.rstrip("\n") + "\n", beklenen_sha=ilk_sha)
    return len(tasinacak), len(yeni)


def _arsive_yaz(kart: str) -> None:
    eslesme = KART_BASI.match(kart)
    ay = f"{eslesme[1]}-{eslesme[2]}" if eslesme else f"{ortak.simdi():%Y-%m}"
    yol = ortak.ARSIV / f"Last-Session-{ay}.md"
    ortak.ARSIV.mkdir(parents=True, exist_ok=True)
    onceki = yol.read_text(encoding="utf-8") if yol.exists() else f"# Last-Session arşivi {ay}\n"
    yol.write_text(onceki.rstrip("\n") + "\n\n" + kart.strip("\n") + "\n", encoding="utf-8")
