"""pano.py birim testleri."""
from __future__ import annotations

import contextlib
import importlib
import io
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
import pano
import puan
import ram
import uyku
import zaman


class TestPano(unittest.TestCase):
    """pano.paket ve pano.main birim testleri."""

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
        self._modulleri_yukle()
        ortak.COMPANION.mkdir(parents=True, exist_ok=True)
        ortak.ARSIV.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        self._home_patch.stop()
        self._env.stop()
        self._modulleri_yukle()
        self._tmp.cleanup()

    def _modulleri_yukle(self) -> None:
        for modul in (ortak, zaman, puan, ram, acilis, uyku, pano):
            importlib.reload(modul)

    def test_paket_butce_ve_alinti_icerir(self) -> None:
        """Paket bütçeyi aşmaz; geçerli olgu alıntısı, ilgili kart adımı ve başlık notunu içerir."""
        zaman.ekle("Proje A/Sunucu", "Eski sunucu sunucu-v1.example", "proje-a.md", "claude", "iddia", "2026-10-01")
        guncel = zaman.ekle("Proje A/Sunucu", "Yeni sunucu sunucu-v2.example", "proje-a.md", "claude", "dogrulandi", "2026-12-01")
        zaman.ekle("Alakasız", "Başka konu bilgisi", "baska.md", "claude", "dogrulandi", "2026-12-05")

        ortak.THREADS.write_text(
            "# Threads\n\n## Active Threads\n"
            "### Proje A Uygulaması\n"
            "- **Sonraki adım:** Sunucu bağlantı testini çalıştır.\n"
            "### Yemek Tarifi\n"
            "- **Sonraki adım:** Makarna haşla.\n",
            encoding="utf-8",
        )

        sonuc = pano.paket("Proje A sunucu hatasını incele", "codex", butce=700)
        self.assertLessEqual(len(sonuc), 700)
        self.assertTrue(
            sonuc.startswith("Alt ajana yalnız bu paketi ver; bütün geçmişi yollama.")
        )
        self.assertIn(zaman.alinti(guncel), sonuc)
        self.assertNotIn("Eski sunucu sunucu-v1.example", sonuc)
        self.assertIn("Proje A Uygulaması → Sunucu bağlantı testini çalıştır.", sonuc)
        self.assertNotIn("Yemek Tarifi", sonuc)
        self.assertIn("`hafiza ac", sonuc)
        self.assertIn("`hafiza zaman ara", sonuc)

        dar = pano.paket("Proje A sunucu hatasını incele", "codex", butce=180)
        self.assertLessEqual(len(dar), 180)

    def test_gizli_icerik_dislanir(self) -> None:
        """Gizli kalıp içeren olgu veya görev satırı pakete girmez."""
        zaman._olay_yaz({
            "tur": "olgu",
            "id": "gizli1234567",
            "konu": "Sunucu",
            "metin": "token=abc123 gizli değer",
            "baslangic": "2026-12-10",
            "kaynak": "x.md",
            "yazan": "test",
            "dogrulama": "dogrulandi",
            "eklenme": "2026-12-10T10:00:00+03:00",
        })
        sonuc = pano.paket("Sunucu durumunu incele", "codex", butce=1500)
        self.assertNotIn("token=abc123", sonuc)

    def test_main_kaydet(self) -> None:
        """--kaydet bayrağı DURUM/pano/<zaman>-<alici>.md dosyası üretir."""
        zaman.ekle("Proje B", "WASM sürümü yayında", "proje-b.md", "claude", "dogrulandi", "2026-12-09")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            kod = pano.main(["codex", "Proje", "B", "WASM", "kontrolü", "--kaydet"])
        self.assertEqual(kod, 0)
        dosyalar = list((self.durum / "pano").glob("*-codex.md"))
        self.assertEqual(len(dosyalar), 1)
        self.assertEqual(dosyalar[0].read_text(encoding="utf-8").strip(), buf.getvalue().strip())


if __name__ == "__main__":
    unittest.main()
