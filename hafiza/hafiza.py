#!/usr/bin/env python3
"""hafiza: katmanlı hafıza araçlarının tek giriş noktası.

Kullanım: hafiza <komut> [argümanlar]
  ram [--bosalt] [--kuru]      Hafıza klasörü (RAM) doluluğu; doluysa ajan kendisi boşaltır
  yaz --konu K --metin M --kaynak S [--dogrulandi]
                               Kalıcı bilgiyi kaynaklı olarak diske yaz (hafıza aracı)
  zaman simdi|gecmis|ara|ekle|ice-aktar ...
                               Zamansal bilgi grafiği (geçerlilik aralıklı olgular)
  kaynak denetle [yol...]      Tarihsiz / kaynaksız madde satırlarını bul
  puan [--butce N]             Konu kartlarının önem puanı (unutma eğrisi)
  acilis [--hook claude|duz]   Kademeli açılış haritası (başlık + sıradaki adım)
  ac <başlık parçası>          Bir konunun tam metnini getir
  uyku [--kuru] [--model]       Gece yoğunlaştırma (eskiyi arşive, hiçbir şey silinmez)
  pano <alıcı> <görev>         Başka ajana yalnız gereken bilgiyle görev paketi
  agirlik-veri [hedef]         Doğrulanmış olgulardan ileride LoRA için veri (eğitim yok)
  gozlem tara|rapor [--gun N] [--yaz]   Token, maliyet, araç hatası izleme
  isyeri ac|liste|kapat ...    Ajan başına yalıtılmış git worktree
  kod tanim|cagiranlar|ozet    Az token ile kod anlama (sembol haritası)
  ders liste|yaz|kabul|reddet  Düzeltmelerden ders adayları (kendini geliştirme)
  sabah [--modelsiz]           Sabah ajanı: CI/issue/eval taraması, görev açar, telefona özet
  eval [--bildir]              Skill/talimat eval'lerini koş, gerilemeyi yakala
"""
from __future__ import annotations

import importlib
import subprocess
import sys
from pathlib import Path

KLASOR = Path(__file__).resolve().parent
sys.path.insert(0, str(KLASOR))

# komut -> (modül, modüle önden eklenecek argümanlar)
KOMUTLAR = {
    "ram": ("ram", []),
    "yaz": ("zaman", ["ekle"]),
    "zaman": ("zaman", []),
    "kaynak": ("kaynak", []),
    "puan": ("puan", []),
    "acilis": ("acilis", []),
    "ac": ("acilis", ["ac"]),
    "uyku": ("uyku", []),
    "pano": ("pano", []),
    "agirlik-veri": ("agirlik_veri", []),
    "gozlem": ("gozlem", []),
    "isyeri": ("isyeri", []),
    "kod": ("kod_harita", []),
    "ders": ("ders", []),
    "sabah": ("sabah", []),
}


# English aliases: every Turkish command, subcommand and flag also works in English.
INGILIZCE = {
    "write": "yaz", "facts": "zaman", "sources": "kaynak", "score": "puan", "map": "acilis",
    "open": "ac", "sleep": "uyku", "handoff": "pano", "export-weights": "agirlik-veri",
    "observe": "gozlem", "workspace": "isyeri", "code": "kod", "lessons": "ders", "morning": "sabah",
    "now": "simdi", "history": "gecmis", "search": "ara", "add": "ekle", "import": "ice-aktar",
    "audit": "denetle", "scan": "tara", "report": "rapor", "close": "kapat", "list": "liste",
    "def": "tanim", "callers": "cagiranlar", "outline": "ozet", "accept": "kabul", "reject": "reddet",
    "--topic": "--konu", "--text": "--metin", "--source": "--kaynak", "--author": "--yazan",
    "--verified": "--dogrulandi", "--date": "--tarih", "--coexist": "--ust-uste", "--drain": "--bosalt",
    "--dry-run": "--kuru", "--threshold": "--esik", "--budget": "--butce", "--days": "--gun",
    "--write": "--yaz", "--save": "--kaydet", "--merge": "--birlestir", "--root": "--kok",
    "--rule": "--kural", "--target": "--hedef", "--no-model": "--modelsiz", "--notify": "--bildir",
    "--update-baseline": "--taban-guncelle", "--base": "--taban", "--max": "--en-cok",
}


def cevir(argv: list[str]) -> list[str]:
    """İngilizce takma adları Türkçe karşılığına çevirir; bilinmeyen sözcüğe dokunmaz."""
    # Yalnız komut, alt komutu olan komutlarda alt komut ve bayraklar çevrilir; serbest metin
    # ("--text now", "hafiza open list") olduğu gibi kalır. "--flag=değer" biçimi de desteklenir.
    sonuc = []
    for i, a in enumerate(argv):
        if a.startswith("--") and "=" in a:
            bayrak, deger = a.split("=", 1)
            sonuc.append(f"{INGILIZCE.get(bayrak, bayrak)}={deger}")
        elif i == 0 or a.startswith("--") or (i == 1 and sonuc[0] in ALT_KOMUTLU):
            sonuc.append(INGILIZCE.get(a, a))
        else:
            sonuc.append(a)
    return sonuc


ALT_KOMUTLU = {"zaman", "kaynak", "gozlem", "isyeri", "kod", "ders"}


def eval_kos(argv: list[str]) -> int:
    betik = KLASOR.parent / "evals" / "calistir.py"
    return subprocess.call([sys.executable, str(betik), *argv])


def main(argv: list[str] | None = None) -> int:
    argv = cevir(list(sys.argv[1:] if argv is None else argv))
    if not argv or argv[0] in ("-h", "--help", "yardim"):
        print(__doc__)
        return 0
    komut, geri = argv[0], argv[1:]
    if komut == "eval":
        return eval_kos(geri)
    if komut not in KOMUTLAR:
        print(f"bilinmeyen komut: {komut}\n{__doc__}", file=sys.stderr)
        return 2
    modul_adi, onek = KOMUTLAR[komut]
    modul = importlib.import_module(modul_adi)
    return int(modul.main(onek + geri) or 0)


if __name__ == "__main__":
    sys.exit(main())
