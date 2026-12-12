"""Ajan başına yalıtılmış git worktree yönetimi."""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

import ortak

_LANE_TEMIZ_RE = re.compile(r"[^a-z0-9-]")


def _kok() -> Path:
    return ortak.DURUM / "isyerleri"


def _temiz_lane(lane: str) -> str:
    """Lane adını yalnızca [a-z0-9-] karakterlerine indirger."""
    temiz = _LANE_TEMIZ_RE.sub("-", lane.lower()).strip("-")
    if not temiz:
        raise ValueError("Geçersiz lane adı.")
    return temiz


def _git(repo_yolu: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo_yolu), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _repo_koku(repo: str | Path) -> Path:
    yol = Path(repo).resolve()
    if not yol.exists():
        raise FileNotFoundError(f"Depo bulunamadı: {yol}")
    sonuc = _git(yol, "rev-parse", "--show-toplevel")
    if sonuc.returncode != 0 or not sonuc.stdout.strip():
        hata = sonuc.stderr.strip() or "git deposu değil"
        raise RuntimeError(f"Geçersiz git deposu ({yol}): {hata}")
    return Path(sonuc.stdout.strip()).resolve()


def _benzersiz_dal(repo_yol: Path, temiz: str) -> str:
    temel = f"ajan/{temiz}-{ortak.simdi():%Y%m%d-%H%M%S}"
    dal = temel
    sayac = 1
    while _git(repo_yol, "rev-parse", "--verify", f"refs/heads/{dal}").returncode == 0:
        sayac += 1
        dal = f"{temel}-{sayac}"
    return dal


def ac(repo: str | Path, lane: str, taban: str | None = None) -> Path:
    """Repo için DURUM/isyerleri/<repo>/<lane> altında yalıtılmış worktree açar."""
    repo_yol = _repo_koku(repo)
    temiz = _temiz_lane(lane)
    yol = _kok() / repo_yol.name / temiz
    if yol.exists():
        return yol
    yol.parent.mkdir(parents=True, exist_ok=True)
    dal = _benzersiz_dal(repo_yol, temiz)
    komut = ["worktree", "add", "-b", dal, str(yol)]
    if taban:
        komut.append(taban)
    sonuc = _git(repo_yol, *komut)
    if sonuc.returncode != 0:
        hata = sonuc.stderr.strip() or sonuc.stdout.strip()
        raise RuntimeError(f"İşyeri açılamadı: {hata}")
    return yol


def _porcelain_coz(cikti: str) -> list[dict[str, str]]:
    kayitlar: list[dict[str, str]] = []
    mevcut: dict[str, str] = {}
    for satir in cikti.splitlines():
        if not satir.strip():
            if "worktree" in mevcut:
                kayitlar.append(mevcut)
                mevcut = {}
            continue
        if satir.startswith("worktree "):
            mevcut["worktree"] = satir[9:].strip()
        elif satir.startswith("branch "):
            mevcut["branch"] = satir[7:].strip().removeprefix("refs/heads/")
        elif satir == "detached":
            mevcut["branch"] = "HEAD"
    if "worktree" in mevcut:
        kayitlar.append(mevcut)
    return kayitlar


def _kirli_mi(yol: Path) -> bool:
    sonuc = _git(yol, "status", "--porcelain")
    return sonuc.returncode != 0 or bool(sonuc.stdout.strip())


def liste() -> list[dict[str, object]]:
    """Kök altındaki tüm aktif ajan worktree'lerini listeler."""
    kok = _kok()
    if not kok.is_dir():
        return []
    kok_coz = kok.resolve()
    gorulen: set[Path] = set()
    sonuclar: list[dict[str, object]] = []
    for repo_dizin in sorted(kok_coz.iterdir()):
        if not repo_dizin.is_dir():
            continue
        for lane_dizin in sorted(repo_dizin.iterdir()):
            cozulen = lane_dizin.resolve()
            if not lane_dizin.is_dir() or cozulen in gorulen or not (lane_dizin / ".git").exists():
                continue
            porcelain = _git(lane_dizin, "worktree", "list", "--porcelain")
            if porcelain.returncode != 0:
                continue
            for kayit in _porcelain_coz(porcelain.stdout):
                wt_yol = Path(kayit["worktree"]).resolve()
                if wt_yol in gorulen or not wt_yol.is_relative_to(kok_coz):
                    continue
                parcalar = wt_yol.relative_to(kok_coz).parts
                if len(parcalar) != 2:
                    continue
                gorulen.add(wt_yol)
                sonuclar.append({
                    "repo": parcalar[0],
                    "lane": parcalar[1],
                    "dal": kayit.get("branch", ""),
                    "kirli": _kirli_mi(wt_yol),
                    "yol": str(wt_yol),
                })
    return sorted(sonuclar, key=lambda x: (str(x["repo"]), str(x["lane"])))


def kapat(repo: str | Path, lane: str, birlestir: bool = False) -> str:
    """Temiz işyerini kapatır; istenirse ana repoya birleştirir. Dal silinmez."""
    repo_yol = _repo_koku(repo)
    temiz = _temiz_lane(lane)
    yol = (_kok() / repo_yol.name / temiz).resolve()
    if not yol.exists():
        raise FileNotFoundError(f"İşyeri bulunamadı: {yol}")

    durum_sonuc = _git(yol, "status", "--porcelain")
    if durum_sonuc.returncode != 0:
        raise RuntimeError(f"İşyeri durumu okunamadı: {durum_sonuc.stderr.strip()}")
    if durum_sonuc.stdout.strip():
        raise RuntimeError(f"İşyeri kirli (commit edilmemiş değişiklik var), kapatılmadı: {yol}")

    dal_sonuc = _git(yol, "rev-parse", "--abbrev-ref", "HEAD")
    dal = dal_sonuc.stdout.strip() if dal_sonuc.returncode == 0 else ""

    if birlestir:
        if not dal or dal == "HEAD":
            raise RuntimeError("Birleştirilecek dal bulunamadı (detached HEAD).")
        if _git(repo_yol, "status", "--porcelain").stdout.strip():
            raise RuntimeError(f"Ana repo kirli, birleştirme yapılmadı: {repo_yol}")
        birlestir_sonuc = _git(repo_yol, "merge", "--no-ff", "--no-edit", dal)
        if birlestir_sonuc.returncode != 0:
            _git(repo_yol, "merge", "--abort")
            detay = birlestir_sonuc.stderr.strip() or birlestir_sonuc.stdout.strip()
            raise RuntimeError(
                f"Birleştirme çakışması ({dal}); `git merge --abort` yapıldı, "
                f"işyeri açık bırakıldı: {detay}"
            )

    kaldir = _git(repo_yol, "worktree", "remove", str(yol))
    if kaldir.returncode != 0:
        hata = kaldir.stderr.strip() or kaldir.stdout.strip()
        raise RuntimeError(f"Worktree kaldırılamadı: {hata}")

    ozet = f"Birleştirildi ve kapatıldı: {yol}" if birlestir else f"Kapatıldı: {yol}"
    return f"{ozet} (dal korundu: {dal})"


def main(argv: list[str] | None = None) -> int:
    """isyeri CLI giriş noktası."""
    parser = argparse.ArgumentParser(prog="hafiza isyeri")
    sub = parser.add_subparsers(dest="komut", required=True)

    p_ac = sub.add_parser("ac")
    p_ac.add_argument("repo")
    p_ac.add_argument("lane")
    p_ac.add_argument("--taban")

    sub.add_parser("liste")

    p_kapat = sub.add_parser("kapat")
    p_kapat.add_argument("repo")
    p_kapat.add_argument("lane")
    p_kapat.add_argument("--birlestir", action="store_true")

    args = parser.parse_args(argv)
    try:
        if args.komut == "ac":
            print(ac(args.repo, args.lane, taban=args.taban))
        elif args.komut == "liste":
            kayitlar = liste()
            if not kayitlar:
                print("Açık işyeri yok.")
            for k in kayitlar:
                durum = "kirli" if k["kirli"] else "temiz"
                print(f"{k['repo']}/{k['lane']} [{durum}] {k['dal']} -> {k['yol']}")
        elif args.komut == "kapat":
            print(kapat(args.repo, args.lane, birlestir=args.birlestir))
    except (ValueError, FileNotFoundError, RuntimeError) as hata:
        print(f"Hata: {hata}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
