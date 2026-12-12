"""Az token ile kod anlama: AST/regex sembol haritası, tanım ve çağıran analizi."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import ortak

ATLANAN_DIZINLER = frozenset({".git", "node_modules", "build", "target", ".venv", "__pycache__"})
MAX_DOSYA_BOYUTU = 1024 * 1024  # 1 MB
_C_ANAHTAR = frozenset({"if", "else", "for", "while", "switch", "return", "sizeof", "catch", "typedef", "struct", "enum", "union", "class"})
_UZANTILAR = {
    ".py": "py", ".kt": "kt", ".kts": "kt", ".rs": "rs", ".go": "go",
    ".c": "c", ".h": "c", ".cpp": "c", ".cc": "c", ".cxx": "c", ".hpp": "c", ".hh": "c",
    ".js": "js", ".jsx": "js", ".mjs": "js", ".cjs": "js", ".ts": "js", ".tsx": "js",
    ".sh": "sh", ".bash": "sh", ".zsh": "sh",
}
_DESENLER: dict[str, list[tuple[re.Pattern[str], str | None]]] = {
    "kt": [(re.compile(
        r"^\s*(?:(?:public|private|protected|internal|open|abstract|final|sealed|data|inline|suspend|"
        r"override|operator|infix|tailrec|external|actual|expect|annotation|enum|inner|value|companion)\s+)*"
        r"(fun|class|object|interface)\s+(?:<[^>\n]+>\s+)?([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)"
    ), None)],
    "rs": [
        (re.compile(r"^\s*(?:pub(?:\s*\([^)\n]*\))?\s+)?(?:(?:async|unsafe|const|extern(?:\s+\"[^\"]*\")?)\s+)*(fn|struct|enum|trait)\s+([A-Za-z_][A-Za-z0-9_]*)"), None),
        (re.compile(r"^\s*(?:unsafe\s+)?impl(?:\s*<[^>\n]*>)?\s+(?:[A-Za-z_][A-Za-z0-9_:]*\s*(?:<[^>\n]*>)?\s+for\s+)?([A-Za-z_][A-Za-z0-9_:]*)"), "impl"),
    ],
    "c": [
        (re.compile(r"^\s*(?:typedef\s+)?(struct|enum|union|class)\s+([A-Za-z_][A-Za-z0-9_]*)\b"), None),
        (re.compile(r"^\s*(typedef)\s+.+?\b([A-Za-z_][A-Za-z0-9_]*)\s*;\s*$"), None),
        (re.compile(r"^(?:(?:static|inline|extern|virtual|constexpr|const|unsigned|signed|long|short|struct|enum)\s+)*[A-Za-z_][A-Za-z0-9_:<>*&\s]*?\s+\*?([A-Za-z_][A-Za-z0-9_:~]*)\s*\([^;]*$"), "func"),
    ],
    "js": [
        (re.compile(r"^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?(function)\s*\*?\s*([A-Za-z_$][A-Za-z0-9_$]*)\s*\("), None),
        (re.compile(r"^\s*(?:export\s+(?:default\s+)?)?(?:abstract\s+)?(class)\s+([A-Za-z_$][A-Za-z0-9_$]*)"), None),
        (re.compile(r"^\s*(?:export\s+)?(const)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*(?:async\s+)?\("), None),
    ],
    "go": [(re.compile(r"^\s*func\s+(?:\([^)\n]+\)\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*(?:\[[^\]\n]*\]\s*)?\("), "func")],
    "sh": [(re.compile(r"^\s*(?:function\s+)?([A-Za-z_][A-Za-z0-9_-]*)\s*\(\s*\)\s*(?:\{|$)"), "func")],
}


@dataclass
class Sembol:
    """Kaynak dosyadaki tek bir sembol tanımı."""

    ad: str
    tur: str
    dosya: str
    satir: int


def _py_semboller(metin: str, dosya: str) -> list[Sembol]:
    try:
        agac = ast.parse(metin)
    except SyntaxError:
        return []
    bulunan: list[Sembol] = []

    def gez(dugum: ast.AST, sinif: list[str]) -> None:
        for alt in ast.iter_child_nodes(dugum):
            if isinstance(alt, ast.ClassDef):
                bulunan.append(Sembol(".".join([*sinif, alt.name]), "class", dosya, alt.lineno))
                gez(alt, [*sinif, alt.name])
            elif isinstance(alt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                tur = "async def" if isinstance(alt, ast.AsyncFunctionDef) else "def"
                bulunan.append(Sembol(".".join([*sinif, alt.name]) if sinif else alt.name, tur, dosya, alt.lineno))
                gez(alt, [])
            else:
                gez(alt, sinif)

    gez(agac, [])
    return bulunan


def _dosyadan_semboller(yol: Path, goreli: str) -> list[Sembol]:
    dil = _UZANTILAR.get(yol.suffix.lower())
    try:
        metin = yol.read_text(encoding="utf-8", errors="replace") if dil else ""
    except OSError:
        return []
    if dil == "py":
        return _py_semboller(metin, goreli)
    bulunan: list[Sembol] = []
    for no, satir in enumerate(metin.splitlines(), 1):
        for desen, sabit_tur in _DESENLER.get(dil or "", ()):
            if m := desen.match(satir):
                ad, tur = (m.group(1), sabit_tur) if sabit_tur else (m.group(2), m.group(1))
                if not (dil == "c" and tur == "func" and ad in _C_ANAHTAR):
                    bulunan.append(Sembol(ad, tur, goreli, no))
                break
    return bulunan


def _dosyalari_gez(kok_yol: Path, yalniz_kod: bool = True) -> Iterator[tuple[Path, str, os.stat_result]]:
    for kok_dizin, dirs, files in os.walk(kok_yol):
        dirs[:] = sorted(d for d in dirs if d not in ATLANAN_DIZINLER)
        for dosya_adi in sorted(files):
            yol = Path(kok_dizin) / dosya_adi
            if yalniz_kod and yol.suffix.lower() not in _UZANTILAR:
                continue
            try:
                st = yol.stat()
            except OSError:
                continue
            if st.st_size <= MAX_DOSYA_BOYUTU:
                yield yol, yol.relative_to(kok_yol).as_posix(), st


def semboller(kok: str | Path = ".") -> list[Sembol]:
    """Kök altındaki kaynak dosyaların sembollerini döndürür; mtime önbelleğini kullanır."""
    kok_yol = Path(kok).resolve()
    if not kok_yol.is_dir():
        return _dosyadan_semboller(kok_yol, kok_yol.name) if kok_yol.is_file() else []
    ob_yol = ortak.DURUM / "kod-harita" / f"{hashlib.sha1(str(kok_yol).encode('utf-8')).hexdigest()}.json"
    try:
        veri = json.loads(ob_yol.read_text(encoding="utf-8")) if ob_yol.is_file() else {}
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        veri = {}
    eski = veri.get("dosyalar") if isinstance(veri, dict) and isinstance(veri.get("dosyalar"), dict) else {}
    yeni, degisti, sonuc = {}, False, []
    for yol, goreli, st in _dosyalari_gez(kok_yol, yalniz_kod=True):
        onceki = eski.get(goreli)
        if (isinstance(onceki, dict) and onceki.get("mtime_ns") == st.st_mtime_ns
                and onceki.get("boyut") == st.st_size and isinstance(onceki.get("semboller"), list)):
            kayitli = [Sembol(str(s["ad"]), str(s["tur"]), goreli, int(s["satir"])) for s in onceki["semboller"] if isinstance(s, dict)]
            yeni[goreli] = onceki
        else:
            kayitli = _dosyadan_semboller(yol, goreli)
            yeni[goreli] = {"mtime_ns": st.st_mtime_ns, "boyut": st.st_size, "semboller": [{"ad": s.ad, "tur": s.tur, "satir": s.satir} for s in kayitli]}
            degisti = True
        sonuc.extend(kayitli)
    if degisti or set(yeni) != set(eski):
        ob_yol.parent.mkdir(parents=True, exist_ok=True)
        ortak.atomik_yaz(ob_yol, json.dumps({"kok": str(kok_yol), "dosyalar": yeni}, ensure_ascii=False))
    return sorted(sonuc, key=lambda s: (s.dosya, s.satir))


def _ad_eslesir(sembol_adi: str, aranan: str) -> bool:
    return sembol_adi == aranan or sembol_adi.endswith(f".{aranan}")


def tanim(kok: str | Path, ad: str) -> list[Sembol]:
    """Adı (veya X.ad biçimi) eşleşen sembol tanımlarını döndürür."""
    return [s for s in semboller(kok) if _ad_eslesir(s.ad, ad)]


def _satir_ara_rg(kok_yol: Path, kelime: str) -> list[tuple[str, int, str]] | None:
    haric = [x for d in sorted(ATLANAN_DIZINLER) for x in ("--glob", f"!{d}/**", "--glob", f"!{d}")]
    try:
        sonuc = subprocess.run(["rg", "-n", "-w", "--no-heading", "--with-filename", "--max-filesize", "1M", *haric, kelime, str(kok_yol)], capture_output=True, text=True, check=False)
    except OSError:
        return None
    if sonuc.returncode not in (0, 1):
        return None
    bulunan: list[tuple[str, int, str]] = []
    for satir in sonuc.stdout.splitlines():
        p = satir.split(":", 2)
        if len(p) == 3 and p[1].isdigit():
            yol_p = Path(p[0])
            goreli = yol_p.resolve().relative_to(kok_yol).as_posix() if yol_p.is_absolute() and yol_p.resolve().is_relative_to(kok_yol) else yol_p.as_posix()
            bulunan.append((goreli, int(p[1]), p[2].strip()))
    return bulunan


def _satir_ara_python(kok_yol: Path, kelime: str) -> list[tuple[str, int, str]]:
    desen = re.compile(rf"\b{re.escape(kelime)}\b")
    sonuclar: list[tuple[str, int, str]] = []
    for yol, goreli, _ in _dosyalari_gez(kok_yol, yalniz_kod=False):
        try:
            ham = yol.read_bytes()
        except OSError:
            continue
        if b"\x00" not in ham[:4096]:
            sonuclar.extend((goreli, no, s.strip()) for no, s in enumerate(ham.decode("utf-8", errors="replace").splitlines(), 1) if desen.search(s))
    return sonuclar


def cagiranlar(kok: str | Path, ad: str) -> list[dict[str, object]]:
    """Sembolün tanım dışı geçtiği satırları, kapsayan sembol adıyla döndürür."""
    kok_yol = Path(kok).resolve()
    if not kok_yol.exists():
        return []
    kisa = ad.split(".")[-1]
    eslesmeler = _satir_ara_rg(kok_yol, kisa)
    if eslesmeler is None:
        eslesmeler = _satir_ara_python(kok_yol, kisa)
    tum = semboller(kok_yol)
    tanimlar = {(s.dosya, s.satir) for s in tum if _ad_eslesir(s.ad, ad) or _ad_eslesir(s.ad, kisa)}
    harita: dict[str, list[Sembol]] = {}
    for s in tum:
        harita.setdefault(s.dosya, []).append(s)
    return [
        {"dosya": d, "satir": no, "icinde": next((s.ad for s in reversed(harita.get(d, [])) if s.satir < no), "<modül>"), "metin": "[gizli]" if ortak.GIZLI.search(m) else m}
        for d, no, m in eslesmeler if (d, no) not in tanimlar
    ]


def ozet(kok_ya_da_dosya: str | Path = ".", en_cok: int = 200) -> str:
    """Klasör veya dosya için girintili sembol ana hattını döndürür."""
    hedef = Path(kok_ya_da_dosya).resolve()
    if not hedef.exists():
        return "Yol bulunamadı."
    kaynak = _dosyadan_semboller(hedef, hedef.name) if hedef.is_file() else semboller(hedef)
    if not kaynak:
        return "Sembol bulunamadı."
    satirlar, onceki = [], None
    for s in kaynak:
        if s.dosya != onceki:
            satirlar.append(s.dosya)
            onceki = s.dosya
        satirlar.append(f"{'    ' if '.' in s.ad and s.tur in ('def', 'async def') else '  '}L{s.satir}: {s.tur} {s.ad}")
    if en_cok > 0 and len(satirlar) > en_cok:
        satirlar = [*satirlar[: en_cok - 1], f"... (+{len(satirlar) - en_cok + 1} satır daha)"]
    return "\n".join(satirlar)


def main(argv: list[str] | None = None) -> int:
    """kod CLI giriş noktası."""
    parser = argparse.ArgumentParser(prog="hafiza kod")
    sub = parser.add_subparsers(dest="komut", required=True)
    for k in ("tanim", "cagiranlar"):
        p = sub.add_parser(k)
        p.add_argument("ad")
        p.add_argument("--kok", default=".")
    p_ozet = sub.add_parser("ozet")
    p_ozet.add_argument("yol", nargs="?", default=".")
    p_ozet.add_argument("--en-cok", type=int, default=200)
    args = parser.parse_args(argv)
    if args.komut == "tanim":
        print("\n".join(f"{s.dosya}:{s.satir}: [{s.tur}] {s.ad}" for s in tanim(args.kok, args.ad)) or "Tanım bulunamadı.")
    elif args.komut == "cagiranlar":
        print("\n".join(f"{c['dosya']}:{c['satir']} ({c['icinde']}): {c['metin']}" for c in cagiranlar(args.kok, args.ad)) or "Çağıran bulunamadı.")
    elif args.komut == "ozet":
        print(ozet(args.yol, en_cok=args.en_cok))
    return 0


if __name__ == "__main__":
    sys.exit(main())
