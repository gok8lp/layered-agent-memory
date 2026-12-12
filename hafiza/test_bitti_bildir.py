"""bildir.py ve bitti_bildir.py birim testleri."""
from __future__ import annotations

import contextlib
import importlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

_DIZIN = str(Path(__file__).resolve().parent)
if _DIZIN not in sys.path:
    sys.path.insert(0, _DIZIN)

import bildir
import bitti_bildir
import ortak

TZ = timezone(timedelta(hours=3))


class TestBildirVeBittiBildir(unittest.TestCase):
    """bildir.telefon ve bitti_bildir Stop hook testleri."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        kok = Path(self._tmp.name)
        self.vault = kok / "vault"
        self.durum = kok / "durum"
        self.fake_home = kok / "home"
        self.vault.mkdir()
        self.durum.mkdir()
        self.fake_home.mkdir()
        self._env = mock.patch.dict(
            os.environ,
            {"HAFIZA_VAULT": str(self.vault), "HAFIZA_DURUM": str(self.durum)},
        )
        self._env.start()
        self._home_patch = mock.patch.object(Path, "home", return_value=self.fake_home)
        self._home_patch.start()
        for modul in (ortak, bildir, bitti_bildir):
            importlib.reload(modul)

    def tearDown(self) -> None:
        self._home_patch.stop()
        self._env.stop()
        for modul in (ortak, bildir, bitti_bildir):
            importlib.reload(modul)
        self._tmp.cleanup()

    def _transkript_yaz(self, ad: str, satirlar: list[dict[str, object]]) -> Path:
        yol = self.fake_home / ad
        yol.write_text("\n".join(json.dumps(s, ensure_ascii=False) for s in satirlar) + "\n", encoding="utf-8")
        return yol

    def _hook_calistir(self, girdi: str) -> tuple[int, str]:
        buf = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(girdi)):
            with contextlib.redirect_stdout(buf):
                kod = bitti_bildir.main([])
        return kod, buf.getvalue()

    def test_bildir_kdeconnect_ve_yedek_notify_send(self) -> None:
        """kdeconnect cihaz varsa ping atar; yoksa notify-send dener; ikisi de yoksa False."""
        cagrilar: list[list[str]] = []

        def sahte_run(cmd: list[str], **_: object) -> subprocess.CompletedProcess[str]:
            cagrilar.append(cmd)
            if cmd[:2] == ["kdeconnect-cli", "-a"]:
                return subprocess.CompletedProcess(cmd, 0, stdout="cihaz-1\n", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        with mock.patch.object(subprocess, "run", side_effect=sahte_run):
            self.assertTrue(bildir.telefon("Başlık", "x" * 400))
        ping_cmd = next(c for c in cagrilar if "--ping-msg" in c)
        self.assertLessEqual(len(ping_cmd[-1]), 300)

        def sahte_yedek(cmd: list[str], **_: object) -> subprocess.CompletedProcess[str]:
            if cmd[0] == "kdeconnect-cli":
                raise FileNotFoundError("kdeconnect yok")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        with mock.patch.object(subprocess, "run", side_effect=sahte_yedek):
            self.assertTrue(bildir.telefon("Başlık", "Deneme"))

        with mock.patch.object(subprocess, "run", side_effect=FileNotFoundError("yok")):
            self.assertFalse(bildir.telefon("Başlık", "Deneme"))
        self.assertFalse(bildir.telefon("Sır", "token=sk-1234567890abcdef123456"))

    def test_sure_esigi_ve_tek_bildirim(self) -> None:
        """300 sn altı bildirmez; 300+ sn aynı istem için yalnız bir kez bildirir."""
        simdi_dt = datetime(2026, 12, 12, 10, 0, 0, tzinfo=TZ)
        yakin = self._transkript_yaz(
            "kisa.jsonl",
            [
                {
                    "type": "user",
                    "uuid": "u-kisa",
                    "timestamp": (simdi_dt - timedelta(seconds=240)).isoformat(),
                    "message": {"role": "user", "content": "Kısa bir iş"},
                }
            ],
        )
        with mock.patch.object(ortak, "simdi", return_value=simdi_dt), mock.patch.object(
            bildir, "telefon", return_value=True
        ) as m_tel:
            kod, cikti = self._hook_calistir(
                json.dumps({"session_id": "s1", "transcript_path": str(yakin), "cwd": "/tmp/ornek-proje"})
            )
            self.assertEqual((kod, cikti), (0, ""))
            m_tel.assert_not_called()

        uzun = self._transkript_yaz(
            "uzun.jsonl",
            [
                {
                    "type": "user",
                    "uuid": "u-uzun-1",
                    "timestamp": (simdi_dt - timedelta(seconds=360)).isoformat(),
                    "message": {"role": "user", "content": "Büyük refaktör"},
                },
                {
                    "type": "user",
                    "uuid": "u-tool-1",
                    "timestamp": (simdi_dt - timedelta(seconds=10)).isoformat(),
                    "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]},
                },
            ],
        )
        girdi = json.dumps({"session_id": "s2", "transcript_path": str(uzun), "cwd": "/tmp/ornek-proje"})
        with mock.patch.object(ortak, "simdi", return_value=simdi_dt), mock.patch.object(
            bildir, "telefon", return_value=True
        ) as m_tel:
            kod1, cikti1 = self._hook_calistir(girdi)
            kod2, cikti2 = self._hook_calistir(girdi)
            self.assertEqual((kod1, cikti1), (0, ""))
            self.assertEqual((kod2, cikti2), (0, ""))
            m_tel.assert_called_once_with("Claude bitti", "ornek-proje: 6 dk süren iş tamamlandı")

    def test_devre_disi_ve_bozuk_girdi_exit_0(self) -> None:
        """HAFIZA_BILDIRIM=0 veya bozuk JSON hiçbir şey basmadan exit 0 döner."""
        simdi_dt = datetime(2026, 12, 12, 10, 0, 0, tzinfo=TZ)
        uzun = self._transkript_yaz(
            "kapali.jsonl",
            [
                {
                    "type": "user",
                    "uuid": "u-1",
                    "timestamp": (simdi_dt - timedelta(seconds=500)).isoformat(),
                    "message": {"role": "user", "content": "İş"},
                }
            ],
        )
        with mock.patch.dict(os.environ, {"HAFIZA_BILDIRIM": "0"}), mock.patch.object(
            ortak, "simdi", return_value=simdi_dt
        ), mock.patch.object(bildir, "telefon") as m_tel:
            kod, cikti = self._hook_calistir(
                json.dumps({"session_id": "s3", "transcript_path": str(uzun), "cwd": "/tmp/proje"})
            )
            self.assertEqual((kod, cikti), (0, ""))
            m_tel.assert_not_called()

        for bozuk in ("", "{bozuk", "[]", json.dumps({"session_id": "x", "transcript_path": "/yok/dosya.jsonl"})):
            kod, cikti = self._hook_calistir(bozuk)
            self.assertEqual((kod, cikti), (0, ""))


if __name__ == "__main__":
    unittest.main()
