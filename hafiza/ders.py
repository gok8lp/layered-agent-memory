"""Kendini geliştiren döngü: düzeltmelerden ve tekrar eden hatalardan ders adayları çıkarır."""
from __future__ import annotations

import argparse
import hashlib
import os
import json
import re
import sqlite3
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import ortak

DUZELTME_RE = re.compile(
    r"(?i)\b(hayır|hayir|yanlış|yanlis|hatalı|hatali|öyle değil|öyle olmaz|onu değil|bunu yapma|sakın|sakin|"
    r"bir daha|bundan sonra|her zaman|asla|hep (şöyle|böyle)|demiştim|söylemiştim|dedim ya|kaç kere|kaç kez|"
    r"olmamış|olmadı|beğenmedim|anlamadın|neden .* yaptın|niye .* yaptın|geri al|"
    r"no,|wrong|don't do|stop doing|i told you|from now on|never do)\b"
)


@dataclass
class Aday:
    """Kullanıcı düzeltmesi veya tekrar eden araç hatasından türeyen ders adayı."""

    id: str
    tur: str
    tarih: str
    oturum: str
    alinti: str


def _durum_yolu() -> Path:
    return ortak.DURUM / "ders-durum.json"


def _durum_oku() -> dict[str, Any]:
    yol = _durum_yolu()
    varsayilan: dict[str, Any] = {"islendi": [], "reddedildi": [], "adaylar": {}}
    if not yol.is_file():
        return varsayilan
    try:
        veri = json.loads(yol.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return varsayilan
    if not isinstance(veri, dict):
        return varsayilan
    return {
        "islendi": [str(x) for x in veri.get("islendi", []) if isinstance(x, str)],
        "reddedildi": [str(x) for x in veri.get("reddedildi", []) if isinstance(x, str)],
        "adaylar": veri.get("adaylar", {}) if isinstance(veri.get("adaylar"), dict) else {},
    }


def _durum_yaz(durum: dict[str, Any]) -> None:
    yol = _durum_yolu()
    yol.parent.mkdir(parents=True, exist_ok=True)
    ortak.atomik_yaz(yol, json.dumps(durum, ensure_ascii=False, indent=2) + "\n")


# Kullanıcı rolüyle gelen ama insan yazmamış içerik: skill gövdesi, bildirim, sistem notu, lane brifi.
_ENJEKTE = ("Base directory for this skill", "<task-notification>", "<system-reminder>", "<command-",
            "<local-command", "# LANE", "Caveat:", "[Request interrupted", "<side-sessions-event>",
            "<ci-monitor-event>", "This session is being continued", "<pasted_content",
            "Background (from the session", "<user-prompt-submit-hook>")
_INSAN_EN_COK = 1200  # daha uzunsa büyük olasılıkla yapıştırılmış belge


def insan_mesaji_mi(kayit: dict[str, Any], metin: str) -> bool:
    """Yalnız insanın yazdığı kısa mesajlar ders adayı olabilir."""
    if kayit.get("isMeta") or kayit.get("isSidechain") or kayit.get("userType") not in (None, "external"):
        return False
    temiz = metin.lstrip()
    return bool(temiz) and not temiz.startswith(_ENJEKTE)


def taranacak_kisim(metin: str) -> str:
    """Uzun mesajda insanın yazdığı kısım genelde baştaki ve sondaki satırlardır; ortadaki yapıştırılmış
    belge düzeltme sanılmasın diye yalnız ilk 600 ve son 400 karakter taranır."""
    return metin if len(metin) <= _INSAN_EN_COK else metin[:600] + "\n" + metin[-400:]


def _duz_metin_al(kayit: dict[str, Any]) -> str:
    if kayit.get("type") != "user":
        return ""
    mesaj = kayit.get("message")
    icerik = mesaj.get("content") if isinstance(mesaj, dict) else kayit.get("content")
    if isinstance(icerik, str):
        return icerik.strip()
    if isinstance(icerik, list):
        if any(isinstance(p, dict) and p.get("type") == "tool_result" for p in icerik):
            return ""
        parcalar = [
            str(p.get("text", "")).strip()
            for p in icerik
            if isinstance(p, dict) and p.get("type") == "text"
        ]
        return " ".join(p for p in parcalar if p).strip()
    return ""


def _tarih_al(deger: object, mtime: float) -> str:
    if isinstance(deger, str) and len(deger) >= 10 and ortak.TARIH.match(deger[:10]):
        return deger[:10]
    return datetime.fromtimestamp(mtime).astimezone().date().isoformat()


def _claude_kokleri() -> list[Path]:
    """gozlem.py ile aynı ayar: HAFIZA_CLAUDE_DIZINLERI="yol:ad,yol:ad" (varsayılan ~/.claude)."""
    ham = os.environ.get("HAFIZA_CLAUDE_DIZINLERI", "").strip() or "~/.claude:claude"
    kokler = []
    for parca in ham.split(","):
        yol = parca.rsplit(":", 1)[0].strip()
        if yol:
            tam = Path.home() / yol[2:] if yol.startswith("~/") else Path(yol)
            kokler.append(tam / "projects")
    return [k for k in kokler if k.is_dir()]


def _claude_adaylari(gun: int) -> list[Aday]:
    esik = time.time() - gun * 86400
    sonuc: list[Aday] = []
    dosyalar = [d for kok in _claude_kokleri() for d in sorted(kok.glob("*/*.jsonl"))]
    for dosya in dosyalar:
        try:
            mtime = dosya.stat().st_mtime
        except OSError:
            continue
        if mtime < esik:
            continue
        try:
            satirlar = dosya.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for idx, satir in enumerate(satirlar, start=1):
            if not satir.strip():
                continue
            try:
                kayit = json.loads(satir)
            except json.JSONDecodeError:
                continue
            if not isinstance(kayit, dict):
                continue
            mesaj = _duz_metin_al(kayit)
            if not mesaj or not insan_mesaji_mi(kayit, mesaj) or not DUZELTME_RE.search(taranacak_kisim(mesaj)):
                continue
            oturum = str(kayit.get("sessionId") or dosya.stem)
            uid = str(kayit.get("uuid") or f"satir-{idx}")
            aday_id = hashlib.sha1(f"{oturum}{uid}".encode("utf-8")).hexdigest()[:10]
            tarih = _tarih_al(kayit.get("timestamp"), mtime)
            # Dosya yakın zamanda değişmiş olabilir ama mesajın kendisi pencere dışındaysa alma.
            if tarih < datetime.fromtimestamp(esik).astimezone().date().isoformat():
                continue
            if ortak.GIZLI.search(mesaj):
                alinti = "[gizli]"
            else:
                alinti = " ".join(mesaj.split())[:80]
            sonuc.append(Aday(id=aday_id, tur="duzeltme", tarih=tarih, oturum=oturum[:8], alinti=alinti))
    return sonuc


def _zaman_tarihi(deger: object) -> str | None:
    if isinstance(deger, (int, float)):
        return datetime.fromtimestamp(float(deger)).astimezone().date().isoformat()
    if isinstance(deger, str) and len(deger) >= 10 and ortak.TARIH.match(deger[:10]):
        return deger[:10]
    return None


def _gozlem_adaylari(gun: int) -> list[Aday]:
    db_yol = ortak.DURUM / "gozlem.db"
    if not db_yol.is_file():
        return []
    sinir = (ortak.simdi().date() - timedelta(days=gun)).isoformat()
    gruplar: dict[tuple[str, str], tuple[int, str]] = {}
    try:
        with sqlite3.connect(str(db_yol)) as bag:
            satirlar = bag.execute("SELECT ajan, arac, zaman, hata FROM arac").fetchall()
    except sqlite3.Error:
        return []
    toplamlar: dict[tuple[str, str], int] = {}
    for ajan, arac_adi, zaman_val, hata_val in satirlar:
        tarih = _zaman_tarihi(zaman_val)
        if tarih is None or tarih < sinir:
            continue
        anahtar = (str(ajan or "bilinmiyor"), str(arac_adi or "bilinmiyor"))
        toplamlar[anahtar] = toplamlar.get(anahtar, 0) + 1
        if not hata_val:
            continue
        onceki_sayi, onceki_tarih = gruplar.get(anahtar, (0, tarih))
        gruplar[anahtar] = (onceki_sayi + 1, max(onceki_tarih, tarih))

    sonuc: list[Aday] = []
    for (ajan, arac_adi), (sayi_val, son_tarih) in sorted(gruplar.items()):
        # Bash gibi sık araçta ara sıra çıkış kodu normaldir: en az 3 hata VE %30 oran gerekir.
        if sayi_val < 3 or sayi_val < 0.3 * toplamlar.get((ajan, arac_adi), sayi_val):
            continue
        aday_id = hashlib.sha1(f"tekrar-hata:{ajan}:{arac_adi}:{son_tarih}".encode("utf-8")).hexdigest()[:10]
        metin = f"{ajan} / {arac_adi}: son {gun} günde {sayi_val} hata"
        alinti = "[gizli]" if ortak.GIZLI.search(metin) else metin[:80]
        sonuc.append(Aday(id=aday_id, tur="tekrar-hata", tarih=son_tarih, oturum=ajan[:8], alinti=alinti))
    return sonuc


def _tum_adaylar(gun: int) -> list[Aday]:
    gorulen: set[str] = set()
    hepsi: list[Aday] = []
    for aday in [*_claude_adaylari(gun), *_gozlem_adaylari(gun)]:
        if aday.id not in gorulen:
            gorulen.add(aday.id)
            hepsi.append(aday)
    return hepsi


def adaylar(gun: int = 3) -> list[Aday]:
    """Son `gun` gündeki işlenmemiş/reddedilmemiş ders adaylarını döndürür."""
    durum = _durum_oku()
    kapali = set(durum["islendi"]) | set(durum["reddedildi"])
    return [a for a in _tum_adaylar(gun) if a.id not in kapali]


def sayi(gun: int = 3) -> int:
    """Bekleyen ders adayı sayısını döndürür."""
    return len(adaylar(gun=gun))


def yaz(gun: int = 3) -> Path:
    """Bekleyen ders adaylarını `knowledge/ders-adaylari.md` dosyasına yazar."""
    liste = adaylar(gun=gun)
    durum = _durum_oku()
    for a in liste:
        durum["adaylar"][a.id] = {"oturum": a.oturum, "tarih": a.tarih}
    _durum_yaz(durum)

    bugun = ortak.simdi().date().isoformat()
    satirlar = [
        f"# Ders adayları ({bugun})",
        "",
        "> Ajan: her adayı oku; gerçek kalıcı düzeltmeyse `hafiza ders kabul <id> --kural '<tek satır>'`, değilse `hafiza ders reddet <id>`",
        "",
    ]
    if not liste:
        satirlar.append("- Bekleyen ders adayı yok.")
    else:
        for a in liste:
            satirlar.append(f"- `{a.id}` · {a.tarih} · `{a.tur}` · oturum `{a.oturum}` · {a.alinti}")

    hedef = ortak.VAULT / "knowledge" / "ders-adaylari.md"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    ortak.atomik_yaz(hedef, "\n".join(satirlar) + "\n")
    return hedef


def kabul(aday_id: str, kural: str, hedef: str = "dersler") -> Path:
    """Adayı kalıcı ders/kural olarak dosyaya ekler ve islendi olarak işaretler."""
    temiz_kural = " ".join(kural.splitlines()).strip()
    if not temiz_kural:
        raise ValueError("Kural boş olamaz.")
    if ortak.GIZLI.search(temiz_kural):
        raise ValueError("Gizli bilgi içeren kural kaydedilemez.")
    if hedef == "dersler":
        dosya = ortak.VAULT / "knowledge" / "dersler.md"
        varsayilan_baslik = "# Dersler\n"
    elif hedef == "kurallar":
        dosya = ortak.COMPANION / "Kurallar.md"
        varsayilan_baslik = "# Kurallar\n"
    else:
        raise ValueError("hedef yalnız 'dersler' veya 'kurallar' olabilir.")

    durum = _durum_oku()
    oturum8 = next((a.oturum for a in _tum_adaylar(30) if a.id == aday_id), "")
    if not oturum8:
        oturum8 = str(durum["adaylar"].get(aday_id, {}).get("oturum") or "bilinmiyor")[:8]

    bugun = ortak.simdi().date().isoformat()
    satir = f"- {bugun} · {temiz_kural} (kaynak: oturum {oturum8}, ders adayı {aday_id})"
    dosya.parent.mkdir(parents=True, exist_ok=True)
    onceki = dosya.read_text(encoding="utf-8") if dosya.exists() else varsayilan_baslik
    ortak.atomik_yaz(dosya, onceki.rstrip("\n") + "\n" + satir + "\n")

    if aday_id not in durum["islendi"]:
        durum["islendi"].append(aday_id)
    _durum_yaz(durum)
    return dosya


def reddet(aday_id: str) -> None:
    """Adayı reddedildi olarak işaretler."""
    durum = _durum_oku()
    if aday_id not in durum["reddedildi"]:
        durum["reddedildi"].append(aday_id)
    _durum_yaz(durum)


def main(argv: list[str] | None = None) -> int:
    """ders CLI giriş noktası."""
    parser = argparse.ArgumentParser(prog="hafiza ders")
    sub = parser.add_subparsers(dest="komut", required=True)
    p_liste = sub.add_parser("liste")
    p_liste.add_argument("--gun", type=int, default=3)
    p_yaz = sub.add_parser("yaz")
    p_yaz.add_argument("--gun", type=int, default=3)
    p_kabul = sub.add_parser("kabul")
    p_kabul.add_argument("id")
    p_kabul.add_argument("--kural", required=True)
    p_kabul.add_argument("--hedef", choices=("dersler", "kurallar"), default="dersler")
    p_reddet = sub.add_parser("reddet")
    p_reddet.add_argument("id")
    args = parser.parse_args(argv)
    try:
        if args.komut == "liste":
            liste = adaylar(gun=args.gun)
            if not liste:
                print("Bekleyen ders adayı yok.")
            for a in liste:
                print(f"{a.id} [{a.tarih}] ({a.tur}, {a.oturum}) {a.alinti}")
        elif args.komut == "yaz":
            hedef = yaz(gun=args.gun)
            print(f"{hedef}: {sayi(gun=args.gun)} aday yazıldı.")
        elif args.komut == "kabul":
            hedef = kabul(args.id, args.kural, hedef=args.hedef)
            print(f"{args.id} kabul edildi -> {hedef}")
        elif args.komut == "reddet":
            reddet(args.id)
            print(f"{args.id} reddedildi.")
    except ValueError as hata:
        print(f"Hata: {hata}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
