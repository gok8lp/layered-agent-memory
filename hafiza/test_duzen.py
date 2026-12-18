"""Hafıza klasörü düzeni: yeni düzen (memory/Topics.md/Sessions.md) ve eski düzen uyumluluğu."""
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

import acilis
import ortak
import puan
import ram
import sayfala
import uyku
import zaman

ESKI_KONU = (
    "# Threads\n\n## Active Threads\n"
    "### Ağ Bakımı\n"
    "- **Sonraki adım:** 2026-12-10 portu kapat. (Eski adım: 2026-11-05 duvarı incele)\n"
)
YENI_KONU = ESKI_KONU.replace("# Threads", "# Topics").replace("Active Threads", "Active Topics")


def _oturum_metni(adet: int, govde: int = 500) -> str:
    kartlar = [f"## 2026-11-{20 - i:02d} 10:00 · is{i} · abcd1234\n" + "x" * govde + "\n" for i in range(adet)]
    return "# Sessions\n\n" + "\n".join(kartlar)


class _DuzenTabani(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        kok = Path(self._tmp.name)
        self.vault = kok / "vault"
        self.vault.mkdir()
        self.sinir_dosyasi = kok / "sinirlar.json"
        self._env = mock.patch.dict(
            os.environ,
            {
                "HAFIZA_VAULT": str(self.vault),
                "HAFIZA_DURUM": str(kok / "durum"),
                "HAFIZA_SINIRLAR_DOSYASI": str(self.sinir_dosyasi),
            },
        )
        self._env.start()
        for anahtar in ("HAFIZA_MEMORY_DIR", "HAFIZA_COMPANION", "HAFIZA_YAZICI_MAKINE", "HAFIZA_MODEL_KOMUT"):
            os.environ.pop(anahtar, None)
        self._home = mock.patch.object(Path, "home", return_value=kok / "home")
        self._home.start()

    def tearDown(self) -> None:
        self._home.stop()
        self._env.stop()
        self._yukle()
        self._tmp.cleanup()

    def _yukle(self) -> None:
        for modul in (ortak, zaman, puan, ram, acilis, sayfala, uyku):
            importlib.reload(modul)


class TestYeniDuzen(_DuzenTabani):
    def test_bos_vault_yeni_adlari_kullanir(self) -> None:
        self._yukle()
        self.assertEqual(ortak.MEMORY, self.vault / "memory")
        self.assertEqual(ortak.TOPICS, self.vault / "memory" / "Topics.md")
        self.assertEqual(ortak.SESSIONS, self.vault / "memory" / "Sessions.md")
        self.assertEqual(ortak.oturum_arsiv_yolu("2026-11").name, "Sessions-2026-11.md")
        self.assertEqual(ortak.uyku_arsiv_adi(), "Topics-uyku.md")
        self.assertEqual([d["ad"] for d in ram.durum()], ["Topics.md", "Sessions.md"])

    def test_yeni_duzende_yazim_yeni_adlarla(self) -> None:
        self._yukle()
        ortak.MEMORY.mkdir()
        ortak.TOPICS.write_text(YENI_KONU, encoding="utf-8")
        ortak.SESSIONS.write_text(_oturum_metni(6), encoding="utf-8")
        uyku.calistir(kuru=False, model=None, hedef=1)
        sayfala.sayfala(hedef=2100)
        self.assertIn("## Active Topics", ortak.TOPICS.read_text(encoding="utf-8"))
        self.assertTrue((ortak.ARSIV / "Topics-uyku.md").is_file())
        self.assertTrue((ortak.ARSIV / "Sessions-2026-11.md").is_file())
        adlar = sorted(p.name for p in ortak.MEMORY.rglob("*.md"))
        self.assertFalse([a for a in adlar if a.startswith(("Threads", "Last-Session"))], adlar)

    def test_memory_klasoru_companion_klasorunden_once_gelir(self) -> None:
        (self.vault / "memory").mkdir()
        (self.vault / "Companion").mkdir()
        self._yukle()
        self.assertEqual(ortak.MEMORY, self.vault / "memory")


class TestEskiDuzen(_DuzenTabani):
    """Eski düzen (Companion/Threads.md/Last-Session.md) ayar değişmeden okunur ve eski adlarla yazılır."""

    def setUp(self) -> None:
        super().setUp()
        eski = self.vault / "Companion"
        (eski / "Arşiv").mkdir(parents=True)
        (eski / "Threads.md").write_text(ESKI_KONU, encoding="utf-8")
        (eski / "Last-Session.md").write_text(_oturum_metni(6), encoding="utf-8")
        self._yukle()

    def test_eski_klasor_ve_dosyalar_bulunur(self) -> None:
        self.assertEqual(ortak.MEMORY, self.vault / "Companion")
        self.assertEqual(ortak.TOPICS.name, "Threads.md")
        self.assertEqual(ortak.SESSIONS.name, "Last-Session.md")
        self.assertEqual([d["ad"] for d in ram.durum()], ["Threads.md", "Last-Session.md"])
        self.assertIn("Ağ Bakımı", acilis.harita())
        self.assertIn("portu kapat", acilis.ac("ağ bakımı"))

    def test_eski_duzende_yazim_eski_adlarla(self) -> None:
        uyku.calistir(kuru=False, model=None, hedef=1)
        sayfala.sayfala(hedef=2100)
        konu = (self.vault / "Companion" / "Threads.md").read_text(encoding="utf-8")
        self.assertIn("## Active Threads", konu)
        self.assertNotIn("## Active Topics", konu)
        self.assertNotIn("Eski adım:", konu)
        arsiv = self.vault / "Companion" / "Arşiv"
        self.assertTrue((arsiv / "Threads-uyku.md").is_file())
        self.assertIn("# Last-Session arşivi 2026-11", (arsiv / "Last-Session-2026-11.md").read_text(encoding="utf-8"))
        self.assertFalse((self.vault / "memory").exists())
        yeni_adlar = [p.name for p in (self.vault / "Companion").rglob("*.md") if p.name.startswith(("Topics", "Sessions"))]
        self.assertEqual(yeni_adlar, [])

    def test_eski_sinir_anahtari_gecerli(self) -> None:
        self.sinir_dosyasi.write_text(json.dumps({"Threads.md": 100, "Last-Session.md": 200}), encoding="utf-8")
        self.assertEqual(ram.sinirlar(), {"Threads.md": 100, "Last-Session.md": 200})

    def test_iki_arsiv_ailesi_de_okunur(self) -> None:
        arsiv = self.vault / "Companion" / "Arşiv"
        (arsiv / "Last-Session-2026-10.md").write_text("# a\n", encoding="utf-8")
        (arsiv / "Sessions-2026-12.md").write_text("# b\n", encoding="utf-8")
        (arsiv / "Threads-uyku.md").write_text("# c\n", encoding="utf-8")
        (arsiv / "Topics-uyku.md").write_text("# d\n", encoding="utf-8")
        self.assertEqual([p.name for p in ortak.oturum_arsivleri()], ["Last-Session-2026-10.md", "Sessions-2026-12.md"])
        self.assertEqual([p.name for p in ortak.konu_arsivleri()], ["Threads-uyku.md", "Topics-uyku.md"])

    def test_memory_klasorunde_eski_dosya_adlari(self) -> None:
        (self.vault / "Companion").rename(self.vault / "memory")
        self._yukle()
        self.assertEqual(ortak.TOPICS, self.vault / "memory" / "Threads.md")
        self.assertEqual(ortak.SESSIONS, self.vault / "memory" / "Last-Session.md")


class TestEnvGecersizKilma(_DuzenTabani):
    def setUp(self) -> None:
        super().setUp()
        (self.vault / "memory").mkdir()
        (self.vault / "Companion").mkdir()

    def test_memory_dir_her_seyi_gecer(self) -> None:
        os.environ["HAFIZA_MEMORY_DIR"] = "Ozel"
        os.environ["HAFIZA_COMPANION"] = "Companion"
        self._yukle()
        self.assertEqual(ortak.MEMORY, self.vault / "Ozel")
        self.assertEqual(ortak.TOPICS.name, "Topics.md")

    def test_eski_companion_env_var_olan_memoryden_once(self) -> None:
        os.environ["HAFIZA_COMPANION"] = "Companion"
        self._yukle()
        self.assertEqual(ortak.MEMORY, self.vault / "Companion")


if __name__ == "__main__":
    unittest.main()
