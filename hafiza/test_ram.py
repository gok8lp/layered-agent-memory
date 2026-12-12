"""ram.py birim testleri."""
from __future__ import annotations

import importlib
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

import ortak
import ram


class TestRam(unittest.TestCase):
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
        importlib.reload(ram)
        ortak.COMPANION.mkdir(parents=True, exist_ok=True)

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
        importlib.reload(ram)
        self._tmp.cleanup()

    def test_durum_yuzde_ve_uyari_esigi(self) -> None:
        ortak.THREADS.write_text("a" * 4000, encoding="utf-8")
        ortak.LAST_SESSION.write_text("b" * 1500, encoding="utf-8")
        kayitlar = {d["ad"]: d for d in ram.durum()}
        self.assertEqual(kayitlar["Threads.md"]["yuzde"], 50.0)
        self.assertEqual(kayitlar["Last-Session.md"]["yuzde"], 50.0)
        self.assertEqual(ram.uyari(esik=85), "")

        ortak.THREADS.write_text("a" * 7200, encoding="utf-8")
        uyari = ram.uyari(esik=85)
        self.assertIn("RAM uyarısı: Threads.md %90 (7200/8000)", uyari)
        self.assertIn("hafiza ram --bosalt", uyari)

    def test_ozel_sinirlar_dosyasi(self) -> None:
        hedef = self._fake_home / "sinirlar.json"
        hedef.write_text(json.dumps({"Threads.md": 1000, "Last-Session.md": 500}), encoding="utf-8")
        with mock.patch.dict(os.environ, {"HAFIZA_SINIRLAR_DOSYASI": str(hedef)}):
            self.assertEqual(ram.sinirlar(), {"Threads.md": 1000, "Last-Session.md": 500})

    def _last_session_yaz(self, kart_sayisi: int, govde: int = 500) -> str:
        kartlar = [f"## 2026-11-{30 - i:02d} 10:00 · is{i} · abcd1234\n- " + "x" * govde + "\n\n"
                   for i in range(kart_sayisi)]
        icerik = "".join(kartlar)
        ortak.LAST_SESSION.write_text(icerik, encoding="utf-8")
        return icerik

    def test_bosalt_kuru_modda_yazmaz(self) -> None:
        threads_icerik = "t" * 7200
        ortak.THREADS.write_text(threads_icerik, encoding="utf-8")
        last_icerik = self._last_session_yaz(6)
        rapor = ram.bosalt(kuru=True, esik=85)
        self.assertEqual(ortak.THREADS.read_text(encoding="utf-8"), threads_icerik)
        self.assertEqual(ortak.LAST_SESSION.read_text(encoding="utf-8"), last_icerik)
        self.assertIn("Last-Session.md (kuru)", rapor)
        self.assertFalse(ortak.ARSIV.exists())

    def test_sayfala_en_eskiyi_arsive_tasir(self) -> None:
        import sayfala

        importlib.reload(sayfala)
        self._last_session_yaz(6)
        adet, boyut = sayfala.sayfala(hedef=2100)
        self.assertEqual(adet, 3)  # her kart ~540 karakter: 3 kart (1620) sığar
        kalan = ortak.LAST_SESSION.read_text(encoding="utf-8")
        self.assertIn("is0", kalan)  # en yeni kart RAM'de
        self.assertNotIn("is5", kalan)  # en eski kart diske indi
        arsiv = (ortak.ARSIV / "Last-Session-2026-11.md").read_text(encoding="utf-8")
        self.assertLess(arsiv.index("is5"), arsiv.index("is4"))  # arşivde kronolojik
        self.assertLessEqual(len(kalan), 2100)

    def test_sayfala_en_az_iki_kart_birakir(self) -> None:
        import sayfala

        importlib.reload(sayfala)
        self._last_session_yaz(3, govde=2000)
        adet, _ = sayfala.sayfala(hedef=100)
        self.assertEqual(adet, 1)
        self.assertEqual(ortak.LAST_SESSION.read_text(encoding="utf-8").count("## 2026"), 2)

if __name__ == "__main__":
    unittest.main()
