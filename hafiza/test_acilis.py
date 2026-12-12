"""acilis.py birim testleri."""
from __future__ import annotations

import contextlib
import importlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_DIZIN = str(Path(__file__).resolve().parent)
if _DIZIN not in sys.path:
    sys.path.insert(0, _DIZIN)

import acilis
import ortak
import puan
import ram


class TestAcilis(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        kok = Path(self._tmp.name)
        self._eski_vault = os.environ.get("HAFIZA_VAULT")
        self._eski_durum = os.environ.get("HAFIZA_DURUM")
        os.environ["HAFIZA_VAULT"] = str(kok / "vault")
        os.environ["HAFIZA_DURUM"] = str(kok / "durum")
        self._fake_home = kok / "home"
        self._fake_home.mkdir(parents=True, exist_ok=True)
        self._home_patch = mock.patch.object(Path, "home", return_value=self._fake_home)
        self._home_patch.start()

        importlib.reload(ortak)
        importlib.reload(puan)
        importlib.reload(ram)
        importlib.reload(acilis)
        ortak.COMPANION.mkdir(parents=True, exist_ok=True)
        ortak.ARSIV.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        self._home_patch.stop()
        if self._eski_vault is None:
            os.environ.pop("HAFIZA_VAULT", None)
        else:
            os.environ["HAFIZA_VAULT"] = self._eski_vault
        if self._eski_durum is None:
            os.environ.pop("HAFIZA_DURUM", None)
        else:
            os.environ["HAFIZA_DURUM"] = self._eski_durum
        importlib.reload(ortak)
        importlib.reload(puan)
        importlib.reload(ram)
        importlib.reload(acilis)
        self._tmp.cleanup()

    def test_harita_butce_icinde(self) -> None:
        uzun = "x" * 180
        ortak.THREADS.write_text(
            "# Threads\n\n## Active Threads\n"
            f"### Kart Bir\n- **Durum (2026-12-11):** Başladı. **Açık:** {uzun}. İkinci cümle.\n"
            "### Kart İki\n- **Sonraki adım:** Testleri çalıştır. Ek bilgi.\n"
            "### Kart Üç\n- **Durum:** Beklemede.\n"
            "### Kart Dört\n- ilk satır\n"
            "### Kart Beş\n- başka satır\n",
            encoding="utf-8",
        )
        kisa = acilis.harita(butce=320)
        self.assertLessEqual(len(kisa), 320)
        self.assertTrue(kisa.startswith("Hafıza haritası"))
        self.assertNotIn("**", kisa)

        tam = acilis.harita(butce=1400)
        self.assertLessEqual(len(tam), 1400)
        self.assertIn("→", tam)
        self.assertIn("Testleri çalıştır.", tam)
        self.assertIn("...", tam)

    def test_ac_eslesme_ve_arsiv_aramasi(self) -> None:
        ortak.THREADS.write_text(
            "# Threads\n\n## Active Threads\n"
            "### Proje İzci (WASM)\n- 2026-12-09: yayında\n",
            encoding="utf-8",
        )
        (ortak.ARSIV / "Threads-uyku.md").write_text(
            "# Threads-uyku\n\n"
            "## 2026-12-10 uyku · Eski Konu\n- Arşivlenmiş adım.\n",
            encoding="utf-8",
        )
        self.assertIn("yayında", acilis.ac("izci"))
        self.assertIn("Arşivlenmiş adım.", acilis.ac("eski konu"))
        self.assertEqual(acilis.ac("olmayan"), "bulunamadı")

    def test_hook_json_gecerli_ve_ram_uyarisi(self) -> None:
        ortak.THREADS.write_text(
            "# Threads\n\n## Active Threads\n"
            "### Büyük Kart\n- **Sonraki adım:** " + ("a" * 7100) + "\n",
            encoding="utf-8",
        )
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            kod = acilis.main(["--hook", "claude"])
        self.assertEqual(kod, 0)
        veri = json.loads(buf.getvalue())
        hook_out = veri["hookSpecificOutput"]
        self.assertEqual(hook_out["hookEventName"], "SessionStart")
        self.assertIn("Hafıza haritası", hook_out["additionalContext"])
        self.assertIn("RAM uyarısı:", hook_out["additionalContext"])


if __name__ == "__main__":
    unittest.main()
