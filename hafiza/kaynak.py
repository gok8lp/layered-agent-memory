"""Markdown madde satırlarında tarih ve kaynak varlığını denetleyen araç."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import ortak
import zaman

_WIKI_BAG_RE = re.compile(r"\[\[[^\]\n]+\]\]")
_HTTP_RE = re.compile(r"https?://", re.IGNORECASE)
_KOD_YOL_RE = re.compile(r"`[^`\n]*/[^`\n]*`")
_KAYNAK_KELIME_RE = re.compile(r"(?i)\bkaynak:")
_VARSAYILANLAR = ("knowledge/kararlar.md", "knowledge/dersler.md")


def _kaynak_var_mi(satir: str) -> bool:
    return bool(
        _WIKI_BAG_RE.search(satir)
        or _HTTP_RE.search(satir)
        or _KOD_YOL_RE.search(satir)
        or _KAYNAK_KELIME_RE.search(satir)
    )


def _kisalt(metin: str, sinir: int = 120) -> str:
    temiz = " ".join(metin.split())
    return temiz if len(temiz) <= sinir else temiz[: sinir - 3].rstrip() + "..."


def _yol_coz(yol: str | Path) -> Path:
    p = Path(yol)
    if p.is_absolute() or p.exists():
        return p
    return ortak.VAULT / p


def denetle(yol: str | Path) -> list[tuple[int, str]]:
    """Dosyadaki tarih veya kaynak içermeyen `- ` madde satırlarını döndürür."""
    hedef = _yol_coz(yol)
    eksikler: list[tuple[int, str]] = []
    for no, satir in enumerate(hedef.read_text(encoding="utf-8").splitlines(), start=1):
        if not satir.lstrip().startswith("- "):
            continue
        if zaman.GIZLI.search(satir):
            continue
        tarih_var = bool(ortak.tarihler(satir))
        kaynak_var = _kaynak_var_mi(satir)
        if not (tarih_var and kaynak_var):
            eksikler.append((no, _kisalt(satir)))
    return eksikler


def main(argv: list[str] | None = None) -> int:
    """kaynak CLI giriş noktası (yalnız tavsiye raporu, daima exit 0)."""
    parser = argparse.ArgumentParser(prog="hafiza kaynak")
    args_list = list(sys.argv[1:] if argv is None else argv)
    if args_list and args_list[0] == "denetle":
        args_list = args_list[1:]
    parser.add_argument("yollar", nargs="*")
    args = parser.parse_args(args_list)
    hedefler = args.yollar or list(_VARSAYILANLAR)
    toplam = 0
    for yol in hedefler:
        cozulen = _yol_coz(yol)
        if not cozulen.exists():
            print(f"{yol}: bulunamadı", file=sys.stderr)
            continue
        eksikler = denetle(cozulen)
        toplam += len(eksikler)
        print(f"{yol}: {len(eksikler)} eksik")
        for no, ozet in eksikler:
            print(f"  L{no}: {ozet}")
    print(f"Toplam {toplam} tarih veya kaynak eksiği.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
