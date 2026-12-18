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
        ortak.MEMORY.mkdir(parents=True, exist_ok=True)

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
        ortak.TOPICS.write_text("a" * 4000, encoding="utf-8")
        ortak.SESSIONS.write_text("b" * 1500, encoding="utf-8")
        kayitlar = {d["ad"]: d for d in ram.durum()}
        self.assertEqual(kayitlar["Topics.md"]["yuzde"], 50.0)
        self.assertEqual(kayitlar["Sessions.md"]["yuzde"], 50.0)
        self.assertEqual(ram.uyari(esik=85), "")

        ortak.TOPICS.write_text("a" * 7200, encoding="utf-8")
        uyari = ram.uyari(esik=85)
        self.assertIn("RAM uyarısı: Topics.md %90 (7200/8000)", uyari)
        self.assertIn("hafiza ram --bosalt", uyari)

    def test_ozel_sinirlar_dosyasi(self) -> None:
        hedef = self._fake_home / "sinirlar.json"
        hedef.write_text(json.dumps({"Topics.md": 1000, "Sessions.md": 500}), encoding="utf-8")
        with mock.patch.dict(os.environ, {"HAFIZA_SINIRLAR_DOSYASI": str(hedef)}):
            self.assertEqual(ram.sinirlar(), {"Topics.md": 1000, "Sessions.md": 500})

    def _last_session_yaz(self, kart_sayisi: int, govde: int = 500) -> str:
        kartlar = [f"## 2026-11-{30 - i:02d} 10:00 · is{i} · abcd1234\n- " + "x" * govde + "\n\n"
                   for i in range(kart_sayisi)]
        icerik = "".join(kartlar)
        ortak.SESSIONS.write_text(icerik, encoding="utf-8")
        return icerik

    def test_bosalt_kuru_modda_yazmaz(self) -> None:
        threads_icerik = "t" * 7200
        ortak.TOPICS.write_text(threads_icerik, encoding="utf-8")
        last_icerik = self._last_session_yaz(6)
        rapor = ram.bosalt(kuru=True, esik=85)
        self.assertEqual(ortak.TOPICS.read_text(encoding="utf-8"), threads_icerik)
        self.assertEqual(ortak.SESSIONS.read_text(encoding="utf-8"), last_icerik)
        self.assertIn("Sessions.md (kuru)", rapor)
        self.assertFalse(ortak.ARSIV.exists())

    def test_sayfala_en_eskiyi_arsive_tasir(self) -> None:
        import sayfala

        importlib.reload(sayfala)
        self._last_session_yaz(6)
        adet, boyut = sayfala.sayfala(hedef=2100)
        self.assertEqual(adet, 3)  # her kart ~540 karakter: 3 kart (1620) sığar
        kalan = ortak.SESSIONS.read_text(encoding="utf-8")
        self.assertIn("is0", kalan)  # en yeni kart RAM'de
        self.assertNotIn("is5", kalan)  # en eski kart diske indi
        arsiv = (ortak.ARSIV / "Sessions-2026-11.md").read_text(encoding="utf-8")
        self.assertLess(arsiv.index("is5"), arsiv.index("is4"))  # arşivde kronolojik
        self.assertLessEqual(len(kalan), 2100)

    def test_sayfala_en_az_iki_kart_birakir(self) -> None:
        import sayfala

        importlib.reload(sayfala)
        self._last_session_yaz(3, govde=2000)
        adet, _ = sayfala.sayfala(hedef=100)
        self.assertEqual(adet, 1)
        self.assertEqual(ortak.SESSIONS.read_text(encoding="utf-8").count("## 2026"), 2)

    def _yaz(self, ad: str, uzunluk: int) -> None:
        (ortak.MEMORY / ad).write_text("c" * uzunluk, encoding="utf-8")

    def test_threads_esik_formulu(self) -> None:
        """tetik = 9000 - (Core + Kurallar + Journal) - 2550; hedef = tetik - 600; sınırlar ve ortam."""
        self.assertEqual(ram.threads_esikleri(), (6200, 5600))  # dosya yok: üst sınır 0.7 x 8000
        self._yaz("Core.md", 1000)
        self._yaz("Kurallar.md", 500)
        self._yaz("Journal.md", 100)
        self.assertEqual(ram.threads_esikleri(), (4850, 4250))
        with mock.patch.dict(os.environ, {"HAFIZA_ACILIS_BUTCE": "10000"}):
            self.assertEqual(ram.threads_esikleri(), (5850, 5250))
        with mock.patch.dict(os.environ, {"HAFIZA_THREADS_HEDEF": "2700"}):
            self.assertEqual(ram.threads_esikleri(), (3300, 2700))
        self._yaz("Core.md", 5000)  # Core çok büyürse hedef 2000'in altına inmez
        self.assertEqual(ram.threads_esikleri(), (2600, 2000))

    def test_bosalt_threads_tetikte_tek_modelsiz_cagri(self) -> None:
        import uyku

        tetik, hedef = ram.threads_esikleri()
        donus = {"once": tetik, "sonra": hedef, "tasinan_satir": 0, "uyuyan_kart": 2, "model_kabul": 0,
                 "model_ret": 0, "celiski": 0, "asim": 0, "cakisma": 0, "hedef": hedef, "tetik": tetik}
        with mock.patch.object(ortak, "yazici_makine_mi", return_value=(True, "")):
            ortak.TOPICS.write_text("t" * (tetik - 1), encoding="utf-8")
            with mock.patch.object(uyku, "calistir", return_value=donus) as sahte:
                ram.bosalt(kuru=False)
            sahte.assert_not_called()
            ortak.TOPICS.write_text("t" * tetik, encoding="utf-8")
            with mock.patch.object(uyku, "calistir", return_value=donus) as sahte:
                rapor = ram.bosalt(kuru=False)
            sahte.assert_called_once_with(kuru=False, model=None, hedef=hedef)
        self.assertIn("uyuyan=2", rapor)

    def test_uyari_threads_tetik_kullanir(self) -> None:
        tetik, _ = ram.threads_esikleri()
        self.assertLess(tetik * 100, 85 * 8000)  # tetik %85'in altında: eski eşik uyarmazdı
        with mock.patch.object(ortak, "yazici_makine_mi", return_value=(True, "")):
            ortak.TOPICS.write_text("a" * tetik, encoding="utf-8")
            self.assertIn(ortak.TOPICS.name, ram.uyari(esik=85))
            ortak.TOPICS.write_text("a" * (tetik - 1), encoding="utf-8")
            self.assertEqual(ram.uyari(esik=85), "")

if __name__ == "__main__":
    unittest.main()
