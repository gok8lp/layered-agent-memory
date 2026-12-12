"""Doğrulanmış güncel olgulardan ilerideki LoRA denemeleri için sohbet verisi hazırlar.

ÖNEMLİ: Bu modül model eğitimi yapmaz; yalnızca ileride yapılabilecek olası bir
LoRA ince ayar (fine-tuning) denemesi için temiz, kaynaklı JSONL verisi üretir.
Ağırlığa bilgi yazma riskleri:
- Unutma (catastrophic forgetting): genel yeteneklerin veya eski bilgilerin bozulması.
- Yanlış öğrenme: hatalı veya bağlamından kopmuş bilginin modele pekişmesi.
- Geri alınamama: ağırlıklara gömülen bilginin sonradan tekil olarak silinememesi.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import ortak
import zaman


def _hedef_yol(hedef: Path | str | None) -> Path:
    if hedef is not None:
        return Path(hedef)
    return ortak.DURUM / "agirlik-veri.jsonl"


def disa_aktar(hedef: Path | str | None = None) -> int:
    """Şu an geçerli ve doğrulanmış, gizli içermeyen olguları sohbet JSONL'ine yazar."""
    hedef_yol = _hedef_yol(hedef)
    satirlar: list[str] = []
    for olgu in zaman.gecerli():
        if olgu.dogrulama != "dogrulandi":
            continue
        if zaman.GIZLI.search(f"{olgu.konu}\n{olgu.metin}\n{olgu.kaynak}\n{olgu.yazan}"):
            continue
        kayit = {
            "messages": [
                {"role": "user", "content": f"{olgu.konu} hakkında güncel bilgi nedir?"},
                {"role": "assistant", "content": zaman.alinti(olgu)},
            ]
        }
        satirlar.append(json.dumps(kayit, ensure_ascii=False))
    hedef_yol.parent.mkdir(parents=True, exist_ok=True)
    icerik = "\n".join(satirlar) + ("\n" if satirlar else "")
    ortak.atomik_yaz(hedef_yol, icerik)
    return len(satirlar)


def main(argv: list[str] | None = None) -> int:
    """agirlik-veri CLI giriş noktası."""
    parser = argparse.ArgumentParser(prog="hafiza agirlik-veri")
    parser.add_argument("hedef", nargs="?")
    args = parser.parse_args(argv)
    hedef_yol = _hedef_yol(args.hedef)
    sayi = disa_aktar(hedef_yol)
    print(f"{sayi} doğrulanmış olgu dışa aktarıldı: {hedef_yol}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
