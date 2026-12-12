"""Telefon (KDE Connect) ve masaüstü (notify-send) bildirim yardımcısı."""
from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys

import ortak

MAX_MESAJ = 300


def _calistir(komut: list[str], sure: int = 10) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(komut, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=sure, check=False)
    except (OSError, subprocess.SubprocessError):
        return None


def _adb_bildir(baslik: str, metin: str) -> bool:
    """adb ile bağlı (USB ya da Wi-Fi) Android telefona bildirim koyar."""
    liste = _calistir(["adb", "devices"], 5)
    if liste is None or liste.returncode != 0:
        return False
    cihazlar = [s.split()[0] for s in liste.stdout.splitlines()[1:] if s.strip().endswith("device")]
    if not cihazlar:
        return False
    sonuc = _calistir(["adb", "-s", cihazlar[0], "shell", "cmd", "notification", "post", "-S", "bigtext",
                       "-t", shlex.quote(baslik), "hafiza", shlex.quote(metin)])
    return sonuc is not None and sonuc.returncode == 0 and "error" not in (sonuc.stdout + sonuc.stderr).lower()


def telefon(baslik: str, metin: str) -> bool:
    """İlk bağlı KDE Connect cihazına bildirim yollar; olmazsa notify-send dener.

    Hiç istisna fırlatmaz. Başarılı olursa True, aksi halde False döner.
    """
    if os.environ.get("HAFIZA_BILDIRIM", "1").strip() == "0":
        return False
    try:
        temiz_baslik = str(baslik or "").strip()
        temiz_metin = str(metin or "").strip()
        if not temiz_baslik and not temiz_metin:
            return False
        if ortak.GIZLI.search(f"{temiz_baslik}\n{temiz_metin}"):
            return False

        birlesik = f"{temiz_baslik}: {temiz_metin}" if temiz_baslik else temiz_metin
        mesaj = birlesik[:MAX_MESAJ]

        try:
            cihaz_sonuc = subprocess.run(
                ["kdeconnect-cli", "-a", "--id-only"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            cihazlar = [s.strip() for s in (cihaz_sonuc.stdout or "").splitlines() if s.strip()]
            if cihaz_sonuc.returncode == 0 and cihazlar:
                ping_sonuc = subprocess.run(
                    ["kdeconnect-cli", "-d", cihazlar[0], "--ping-msg", mesaj],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
                if ping_sonuc.returncode == 0:
                    return True
        except (OSError, subprocess.SubprocessError):
            pass

        if _adb_bildir(temiz_baslik or "Bildirim", temiz_metin[:MAX_MESAJ]):
            return True

        try:
            masaustu = subprocess.run(
                ["notify-send", (temiz_baslik or "Bildirim")[:100], temiz_metin[:MAX_MESAJ]],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            return masaustu.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False
    except Exception:
        return False


def main(argv: list[str] | None = None) -> int:
    """bildir CLI giriş noktası."""
    parser = argparse.ArgumentParser(prog="hafiza bildir")
    parser.add_argument("baslik", help="Bildirim başlığı")
    parser.add_argument("metin", help="Bildirim metni")
    args = parser.parse_args(argv)
    return 0 if telefon(args.baslik, args.metin) else 1


if __name__ == "__main__":
    sys.exit(main())
