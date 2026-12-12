"""baglam_bekci.py birim testleri."""
from __future__ import annotations

import contextlib
import importlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

_DIZIN = str(Path(__file__).resolve().parent)
if _DIZIN not in sys.path:
    sys.path.insert(0, _DIZIN)

import baglam_bekci
import ortak


class TestBaglamBekci(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        kok = Path(self._tmp.name)
        self._eski_vault = os.environ.get("HAFIZA_VAULT")
        self._eski_durum = os.environ.get("HAFIZA_DURUM")
        os.environ["HAFIZA_VAULT"] = str(kok / "vault")
        os.environ["HAFIZA_DURUM"] = str(kok / "durum")
        importlib.reload(ortak)
        importlib.reload(baglam_bekci)

    def tearDown(self) -> None:
        if self._eski_vault is None:
            os.environ.pop("HAFIZA_VAULT", None)
        else:
            os.environ["HAFIZA_VAULT"] = self._eski_vault
        if self._eski_durum is None:
            os.environ.pop("HAFIZA_DURUM", None)
        else:
            os.environ["HAFIZA_DURUM"] = self._eski_durum
        importlib.reload(ortak)
        importlib.reload(baglam_bekci)
        self._tmp.cleanup()

    def _calistir(self, girdi: str) -> tuple[int, str]:
        buf = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(girdi)):
            with contextlib.redirect_stdout(buf):
                kod = baglam_bekci.main([])
        return kod, buf.getvalue().strip()

    def test_esik_bir_kez_tetiklenir(self) -> None:
        kod, cikti = self._calistir(json.dumps({
            "session_id": "oturum-1",
            "tool_name": "Read",
            "tool_response": "a" * 50_000,
        }))
        self.assertEqual(kod, 0)
        self.assertEqual(cikti, "")

        kod, cikti = self._calistir(json.dumps({
            "session_id": "oturum-1",
            "tool_name": "Read",
            "tool_response": "b" * 75_000,
        }))
        self.assertEqual(kod, 0)
        veri = json.loads(cikti)
        self.assertEqual(veri["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertIn("~125k", veri["hookSpecificOutput"]["additionalContext"])

        kod, cikti = self._calistir(json.dumps({
            "session_id": "oturum-1",
            "tool_name": "Read",
            "tool_response": "c" * 10_000,
        }))
        self.assertEqual(kod, 0)
        self.assertEqual(cikti, "")

        kod, cikti = self._calistir(json.dumps({
            "session_id": "oturum-1",
            "tool_name": "Read",
            "tool_response": "d" * 120_000,
        }))
        self.assertEqual(kod, 0)
        veri2 = json.loads(cikti)
        self.assertIn("~255k", veri2["hookSpecificOutput"]["additionalContext"])

    def test_bozuk_girdi_exit_0(self) -> None:
        for bozuk in ("", "{gecersiz json", "[]", json.dumps({"tool_name": "Read"})):
            kod, cikti = self._calistir(bozuk)
            self.assertEqual(kod, 0)
            self.assertEqual(cikti, "")

    def test_yedi_gunden_eski_sayac_silinir(self) -> None:
        klasor = ortak.DURUM / "baglam"
        klasor.mkdir(parents=True, exist_ok=True)
        eski = klasor / "eski.json"
        eski.write_text('{"toplam": 100, "tetiklenen": []}', encoding="utf-8")
        eski_ts = time.time() - 8 * 86400
        os.utime(eski, (eski_ts, eski_ts))

        kod, _ = self._calistir(json.dumps({
            "session_id": "taze",
            "tool_name": "Read",
            "tool_response": "ok",
        }))
        self.assertEqual(kod, 0)
        self.assertFalse(eski.exists())
        self.assertTrue((klasor / "taze.json").is_file())


if __name__ == "__main__":
    unittest.main()
