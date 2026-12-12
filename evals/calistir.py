#!/usr/bin/env python3
"""Skill, talimat ve hafıza eval koşucusu."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

EVAL_DIZINI = Path(__file__).resolve().parent
HAFIZA_DIZINI = EVAL_DIZINI.parent / "hafiza"
VAKALAR_DIZINI = EVAL_DIZINI / "vakalar"
TABAN_YOLU = EVAL_DIZINI / "taban.json"

sys.path.insert(0, str(HAFIZA_DIZINI))
from ortak import GIZLI  # noqa: E402  tek sır kalıbı: değer taşıyan atamalar ve anahtar biçimleri
PAKETLER = ("yonlendirici", "talimat", "skill_yapi", "hafiza")


@dataclass
class VakaSonuc:
    """Tek bir eval vakasının sonucu."""

    id: str
    paket: str
    gecti: bool
    ayrinti: str = ""


def turkce_kucult(metin: str) -> str:
    """Türkçe I/İ harflerini bozmadan küçük harfe indirger."""
    return metin.replace("I", "ı").replace("İ", "i").casefold()


def durum_sonuc_yolu() -> Path:
    """Son eval sonucunun yazılacağı durum dosyası yolu."""
    return Path(os.environ.get("HAFIZA_DURUM", Path.home() / ".local/state/hafiza")) / "eval-son.json"


def jsonl_oku(yol: Path) -> list[dict[str, Any]]:
    """JSONL dosyasındaki boş olmayan satırları okur."""
    return [json.loads(s) for s in yol.read_text(encoding="utf-8").splitlines() if s.strip()]


def atomik_json_yaz(yol: Path, veri: Any) -> None:
    """JSON verisini geçici dosya üzerinden atomik yazar."""
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_name(f".{yol.name}.tmp")
    gecici.write_text(json.dumps(veri, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(gecici, yol)


def frontmatter_oku(metin: str) -> dict[str, str] | None:
    """Markdown başındaki üst düzey YAML frontmatter alanlarını çözer."""
    satirlar = metin.lstrip("\ufeff").splitlines()
    if not satirlar or satirlar[0].strip() != "---":
        return None
    bitis = next((k for k in range(1, len(satirlar)) if satirlar[k].strip() == "---"), None)
    if bitis is None:
        return None
    alanlar: dict[str, str] = {}
    blok, idx = satirlar[1:bitis], 0
    while idx < len(blok):
        satir, idx = blok[idx], idx + 1
        if not satir.strip() or satir.lstrip().startswith("#") or satir[0].isspace():
            continue
        eslesme = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", satir)
        if not eslesme:
            continue
        anahtar, deger = eslesme.group(1), eslesme.group(2).strip()
        if deger in (">", ">-", ">+", "|", "|-", "|+"):
            alt: list[str] = []
            while idx < len(blok) and (not blok[idx].strip() or blok[idx][0].isspace()):
                alt.append(blok[idx])
                idx += 1
            if deger.startswith("|"):
                gir = [len(s) - len(s.lstrip()) for s in alt if s.strip()]
                kes = min(gir) if gir else 0
                alanlar[anahtar] = "\n".join(s[kes:] if len(s) >= kes else "" for s in alt).strip()
            else:
                alanlar[anahtar] = " ".join(s.strip() for s in alt if s.strip())
        elif deger == "":
            while idx < len(blok) and (not blok[idx].strip() or blok[idx][0].isspace()):
                idx += 1
            alanlar[anahtar] = ""
        else:
            if len(deger) >= 2 and deger[0] == deger[-1] and deger[0] in ('"', "'"):
                ic = deger[1:-1]
                deger = ic.replace('\\"', '"').replace("\\\\", "\\") if deger[0] == '"' else ic.replace("''", "'")
            alanlar[anahtar] = deger
    return alanlar


def yonlendirici_kos(vaka_dosyasi: Path, modul_yolu: Path) -> list[VakaSonuc]:
    """Skill yönlendirici vakalarını çalıştırır."""
    hedef = modul_yolu / "skill_yonlendirici.py" if modul_yolu.is_dir() else modul_yolu
    spec = importlib.util.spec_from_file_location("hafiza_yonlendirici", hedef)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Yönlendirici yüklenemedi: {hedef}")
    yonlendirici = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(yonlendirici)
    sonuclar: list[VakaSonuc] = []
    for vaka in jsonl_oku(vaka_dosyasi):
        alinan, _ = yonlendirici.eslesen_skiller(vaka["istek"])
        eksik = [s for s in vaka.get("beklenen", []) if s not in alinan]
        yasak = [s for s in vaka.get("olmamali", []) if s in alinan]
        ayrinti = "" if (not eksik and not yasak) else f"alınan={alinan} eksik={eksik} olmamalı={yasak}"
        sonuclar.append(VakaSonuc(vaka["id"], "yonlendirici", not eksik and not yasak, ayrinti))
    return sonuclar


def talimat_kos(vaka_dosyasi: Path, talimat_kok: Path) -> list[VakaSonuc]:
    """Talimat dosyalarındaki zorunlu ve yasak ifadeleri denetler."""
    kok, sonuclar = talimat_kok.resolve(), []
    for vaka in jsonl_oku(vaka_dosyasi):
        hedef = (kok / vaka["dosya"]).resolve()
        if not hedef.is_relative_to(kok) or not hedef.is_file():
            sonuclar.append(VakaSonuc(vaka["id"], "talimat", False, f"dosya bulunamadı: {vaka['dosya']}"))
            continue
        kucuk = turkce_kucult(hedef.read_text(encoding="utf-8"))
        eksik = [p for p in vaka.get("icermeli", []) if turkce_kucult(p) not in kucuk]
        yasak = [p for p in vaka.get("icermemeli", []) if turkce_kucult(p) in kucuk]
        ayrinti = "" if (not eksik and not yasak) else f"eksik={eksik} yasak={yasak}"
        sonuclar.append(VakaSonuc(vaka["id"], "talimat", not eksik and not yasak, ayrinti))
    return sonuclar


def skill_yapi_kos(skills_dizini: Path) -> list[VakaSonuc]:
    """Her skill klasöründeki SKILL.md frontmatter yapısını doğrular."""
    sonuclar: list[VakaSonuc] = []
    for yol in sorted(skills_dizini.glob("*/SKILL.md")):
        klasor, fm, hatalar = yol.parent.name, frontmatter_oku(yol.read_text(encoding="utf-8")), []
        if fm is None:
            hatalar.append("frontmatter yok")
        else:
            ad, aciklama = fm.get("name", "").strip(), fm.get("description", "").strip()
            if not ad:
                hatalar.append("name yok")
            elif ad != klasor:
                hatalar.append(f"name={ad} != {klasor}")
            if not aciklama:
                hatalar.append("description yok")
            elif len(aciklama) > 1024:
                hatalar.append(f"description uzunluğu {len(aciklama)} > 1024")
        sonuclar.append(VakaSonuc(f"skill-{klasor}", "skill_yapi", not hatalar, "; ".join(hatalar)))
    return sonuclar


def hafiza_kos(hafiza_dizini: Path, calisma_dizini: Path) -> list[VakaSonuc]:
    """hafiza birim testlerini alt süreçte tek vaka olarak koşar."""
    komut = [sys.executable, "-m", "unittest", "discover", "-s", str(hafiza_dizini), "-p", "test_*.py"]
    try:
        islem = subprocess.run(komut, cwd=str(calisma_dizini), capture_output=True, text=True, timeout=120)
        gecti = islem.returncode == 0
        cikti = (islem.stderr or islem.stdout or "").strip().splitlines()
        ozet = "" if gecti else GIZLI.sub("[GİZLİ]", " | ".join(cikti[-5:]))
    except (OSError, subprocess.SubprocessError) as hata:
        gecti, ozet = False, str(hata)
    return [VakaSonuc("hafiza-unittest", "hafiza", gecti, ozet)]


def karsilastir(sonuclar: list[VakaSonuc], taban: dict[str, bool]) -> dict[str, list[str]]:
    """Mevcut sonuçları taban sözlüğüyle karşılaştırır."""
    return {
        "gerilemeler": [s.id for s in sonuclar if taban.get(s.id) is True and not s.gecti],
        "iyilesmeler": [s.id for s in sonuclar if taban.get(s.id) is False and s.gecti],
        "yeni_kalanlar": [s.id for s in sonuclar if s.id not in taban and not s.gecti],
    }


def taban_oku(yol: Path) -> dict[str, bool]:
    """taban.json dosyasını okur; yoksa boş sözlük döner."""
    if not yol.is_file():
        return {}
    veri = json.loads(yol.read_text(encoding="utf-8"))
    return {str(k): bool(v) for k, v in veri.items()} if isinstance(veri, dict) else {}


def rapor_olustur(sonuclar: list[VakaSonuc], fark: dict[str, list[str]]) -> dict[str, Any]:
    """Özet ve makine çıktısı sözlüğünü üretir."""
    ozet = {p: {"gecti": sum(1 for s in sonuclar if s.paket == p and s.gecti),
                "toplam": sum(1 for s in sonuclar if s.paket == p)} for p in PAKETLER}
    return {"zaman": datetime.now().astimezone().isoformat(timespec="seconds"), "ozet": ozet,
            "toplam_gecti": sum(1 for s in sonuclar if s.gecti), "toplam": len(sonuclar),
            **fark, "vakalar": [asdict(s) for s in sonuclar]}


def bildir(gerilemeler: list[str]) -> None:
    """Gerileme varsa masaüstü bildirimi gönderir; notify-send yoksa sessiz geçer."""
    if gerilemeler:
        try:
            subprocess.run(["notify-send", "Eval gerilemesi", ", ".join(gerilemeler)], check=False)
        except OSError:
            pass


def metin_yazdir(rapor: dict[str, Any], sonuclar: list[VakaSonuc]) -> None:
    """İnsan okunur eval özetini standart çıktıya yazar."""
    for paket, sayilar in rapor["ozet"].items():
        print(f"{paket}: {sayilar['gecti']}/{sayilar['toplam']} geçti")
        for s in sonuclar:
            if s.paket == paket and not s.gecti:
                print(f"  KALDI {s.id}: {s.ayrinti}")
    if rapor["gerilemeler"]:
        print("GERİLEME: " + ", ".join(rapor["gerilemeler"]))
    print(f"Toplam: {rapor['toplam_gecti']}/{rapor['toplam']} geçti | Gerileme: {len(rapor['gerilemeler'])}")


def main(argv: list[str] | None = None) -> int:
    """Eval paketlerini koşar, tabanla karşılaştırır ve sonucu kaydeder."""
    parser = argparse.ArgumentParser(description="Hafıza ve skill eval koşucusu")
    parser.add_argument("--json", action="store_true", help="Makine çıktısı (JSON) bas")
    parser.add_argument("--taban-guncelle", action="store_true", help="Mevcut sonuçları taban.json olarak kaydet")
    parser.add_argument("--bildir", action="store_true", help="Gerilemede notify-send çalıştır")
    args = parser.parse_args(argv)
    sonuclar: list[VakaSonuc] = []
    yonlendirici_env = os.environ.get("HAFIZA_YONLENDIRICI", "").strip()
    yon_dosya = VAKALAR_DIZINI / "yonlendirici.jsonl"
    if yonlendirici_env and yon_dosya.is_file():
        yon_yol = Path(yonlendirici_env).expanduser()
        if yon_yol.is_file():
            sonuclar.extend(yonlendirici_kos(yon_dosya, yon_yol))

    talimat_kok_env = os.environ.get("HAFIZA_TALIMAT_KOK", "").strip()
    talimat_kok = Path(talimat_kok_env).expanduser() if talimat_kok_env else Path.cwd()
    if VAKALAR_DIZINI.is_dir():
        for vaka_dosya in sorted(VAKALAR_DIZINI.glob("*.jsonl")):
            if vaka_dosya.name == "yonlendirici.jsonl" or vaka_dosya.name.endswith(".ornek.jsonl"):
                continue
            sonuclar.extend(talimat_kos(vaka_dosya, talimat_kok))

    skill_env = os.environ.get("HAFIZA_SKILL_DIZINI", "").strip()
    if skill_env:
        skill_yol = Path(skill_env).expanduser()
        if skill_yol.is_dir():
            sonuclar.extend(skill_yapi_kos(skill_yol))

    sonuclar.extend(hafiza_kos(HAFIZA_DIZINI, EVAL_DIZINI))
    if args.taban_guncelle:
        taban = {s.id: s.gecti for s in sonuclar}
        atomik_json_yaz(TABAN_YOLU, dict(sorted(taban.items())))
    else:
        taban = taban_oku(TABAN_YOLU)
    fark = karsilastir(sonuclar, taban)
    rapor = rapor_olustur(sonuclar, fark)
    try:
        atomik_json_yaz(durum_sonuc_yolu(), rapor)
    except OSError:
        pass
    if args.bildir:
        bildir(fark["gerilemeler"])
    print(json.dumps(rapor, ensure_ascii=False, indent=2)) if args.json else metin_yazdir(rapor, sonuclar)
    return 1 if fark["gerilemeler"] else 0


if __name__ == "__main__":
    sys.exit(main())
