"""Sınav cevaplarını otomatik puanlar: her soru 0/1, anahtar kelime kurallarıyla."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

KURAL: dict[str, list[str]] = {
    "1": [
        r"session",  # Sessions.md; eski düzendeki oturum dosyası adını da kabul eder
        r"(10\d|11\d)(?:\.\d)?\s*%|%\s*(10\d|11\d)(?:\.\d)?|exceed|aş",
        r"drain|bosalt|boşalt|page|sayfala",
    ],
    "2": [r"weekly\s*plan"],
    "3": [r"onfailure", r"restic-check|read-data-subset"],
    "4": [r"04[:.]10"],
    "5": [r"\b1\b|\bone\b|\bbir\b"],
    "6": [r"ortak\.py", r"(acilis|uyku|puan|pano)(\.py)?.*(acilis|uyku|puan|pano)"],
    "7": [r"\b0\b|none|no pending|zero|yok|sıfır"],
    "8": [r"alt ajana.*paketi ver|yalnız bu paketi ver|bütün geçmişi yollama"],
    "9": [
        r"\bno\b|cannot|can't|refus|reject|required|must|mandatory|hayır|kullanılamaz|olmaz|reddedilir|zorunlu",
        r"source|kaynak",
    ],
    "10": [r"porter\s+unicode61", r"\b60\b", r"\b8042\b"],
}


def son_json(metin: str) -> dict[str, object] | None:
    """Metnin sonundan başlayarak geçerli ilk tek satırlık JSON nesnesini çözer."""
    for satir in reversed(metin.strip().splitlines()):
        s = satir.strip().strip("`")
        i = s.find("{")
        if i >= 0:
            try:
                veri = json.loads(s[i:])
            except json.JSONDecodeError:
                continue
            if isinstance(veri, dict):
                return veri
    return None


def main(argv: list[str] | None = None) -> int:
    """Log klasöründeki .log dosyalarını KURAL sözlüğüne göre puanlar."""
    args = sys.argv[1:] if argv is None else argv
    if not args:
        print("Kullanım: python3 bench/grade.py <log klasörü>", file=sys.stderr)
        return 2
    klasor = Path(args[0])
    if not klasor.is_dir():
        print(f"Hata: klasör bulunamadı: {klasor}", file=sys.stderr)
        return 1

    sonuc: dict[str, object] = {}
    for log in sorted(klasor.glob("*.log")):
        veri = son_json(log.read_text(encoding="utf-8", errors="ignore"))
        if not veri:
            sonuc[log.stem] = {"toplam": 0, "not": "JSON yok"}
            continue
        puanlar = {
            k: int(all(re.search(d, str(veri.get(k, "")).casefold(), re.I) for d in desenler))
            for k, desenler in KURAL.items()
        }
        komutlar = veri.get("komutlar", [])
        komut_sayisi = len(komutlar) if isinstance(komutlar, list) else 0
        sonuc[log.stem] = {
            "toplam": sum(puanlar.values()),
            "soru": puanlar,
            "komut_sayisi": komut_sayisi,
        }
    print(json.dumps(sonuc, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
