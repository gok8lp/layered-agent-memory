"""Bağlam bekçisi: Claude PostToolUse hook'u için araç çıktı hacmi izleyici."""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import ortak

ESIKLER = (120_000, 250_000, 400_000)
YEDI_GUN_SN = 7 * 86400


def _eski_sayaclari_temizle(klasor: Path, simdi_ts: float) -> None:
    """7 günden eski oturum sayaç dosyalarını siler (yalnız sayaç, veri değil)."""
    sinir = simdi_ts - YEDI_GUN_SN
    for dosya in klasor.glob("*.json"):
        try:
            if dosya.is_file() and dosya.stat().st_mtime < sinir:
                dosya.unlink(missing_ok=True)
        except OSError:
            continue


def _guvenli_oturum_id(ham_id: object) -> str:
    if not isinstance(ham_id, str):
        return ""
    temiz = re.sub(r"[^A-Za-z0-9_.-]+", "_", ham_id).strip("._")
    return temiz[:120]


def isle(veri: dict[str, object]) -> dict[str, object] | None:
    """Tek bir PostToolUse JSON girdisini işler; eşik geçildiyse hook çıktısı döner."""
    oturum_id = _guvenli_oturum_id(veri.get("session_id"))
    if not oturum_id:
        return None

    tool_response = veri.get("tool_response", "")
    ek = len(json.dumps(tool_response, ensure_ascii=False))

    klasor = ortak.DURUM / "baglam"
    klasor.mkdir(parents=True, exist_ok=True)
    _eski_sayaclari_temizle(klasor, time.time())

    sayac_yolu = klasor / f"{oturum_id}.json"
    toplam = 0
    tetiklenen: set[int] = set()
    if sayac_yolu.is_file():
        try:
            mevcut = json.loads(sayac_yolu.read_text(encoding="utf-8"))
            if isinstance(mevcut, dict):
                toplam = int(mevcut.get("toplam", 0))
                tetiklenen = {
                    int(e) for e in mevcut.get("tetiklenen", [])
                    if isinstance(e, int) and not isinstance(e, bool)
                }
        except (OSError, ValueError, json.JSONDecodeError):
            toplam = 0
            tetiklenen = set()

    toplam += ek
    yeni_esikler = [e for e in ESIKLER if toplam >= e and e not in tetiklenen]
    tetiklenen.update(yeni_esikler)

    ortak.atomik_yaz(
        sayac_yolu,
        json.dumps({"toplam": toplam, "tetiklenen": sorted(tetiklenen)}, ensure_ascii=False),
    )

    if not yeni_esikler:
        return None

    k_deger = max(1, toplam // 1000)
    mesaj = (
        f"Bağlam bekçisi: araç çıktıları ~{k_deger}k karaktere ulaştı. "
        "Kalıcı bilgiyi şimdi `hafiza yaz` ile diske yaz, ağır okumayı alt ajana ver, "
        "büyük çıktıları tekrar okuma."
    )
    return {
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": mesaj,
        }
    }


def main(argv: list[str] | None = None) -> int:
    """PostToolUse hook giriş noktası; her hata yutulur, daima exit 0."""
    _ = argv
    try:
        ham = sys.stdin.read()
        if not ham.strip():
            return 0
        veri = json.loads(ham)
        if not isinstance(veri, dict):
            return 0
        cikti = isle(veri)
        if cikti is not None:
            print(json.dumps(cikti, ensure_ascii=False))
    except Exception:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
