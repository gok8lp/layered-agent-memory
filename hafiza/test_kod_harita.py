"""kod_harita.py birim testleri."""
from __future__ import annotations

import contextlib
import hashlib
import importlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_DIZIN = str(Path(__file__).resolve().parent)
if _DIZIN not in sys.path:
    sys.path.insert(0, _DIZIN)

import kod_harita
import ortak


class TestKodHarita(unittest.TestCase):
    """AST/regex sembol çıkarımı, önbellek, tanım, çağıran ve özet testleri."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        kok = Path(self._tmp.name)
        self.vault = kok / "vault"
        self.durum = kok / "durum"
        self.home = kok / "home"
        self.proje = kok / "proje"
        for p in (self.vault, self.durum, self.home, self.proje):
            p.mkdir()
        self._env = mock.patch.dict(
            os.environ,
            {"HAFIZA_VAULT": str(self.vault), "HAFIZA_DURUM": str(self.durum)},
        )
        self._env.start()
        self._home_patch = mock.patch.object(Path, "home", return_value=self.home)
        self._home_patch.start()
        self._modulleri_yukle()
        self._ornek_proje_yaz()

    def tearDown(self) -> None:
        self._home_patch.stop()
        self._env.stop()
        self._modulleri_yukle()
        self._tmp.cleanup()

    def _modulleri_yukle(self) -> None:
        importlib.reload(ortak)
        importlib.reload(kod_harita)

    def _ornek_proje_yaz(self) -> None:
        (self.proje / "ornek.py").write_text(
            "class Hesap:\n"
            "    def topla(self, a, b):\n"
            "        return yardimci(a) + b\n\n"
            "    async def bekle(self):\n"
            "        return 1\n\n"
            "def yardimci(x):\n"
            "    return x + 1\n",
            encoding="utf-8",
        )
        (self.proje / "Servis.kt").write_text(
            "interface Akis\n"
            "data class Kayit(val x: Int)\n"
            "object Depo {\n"
            "    suspend fun calistir() {}\n"
            "}\n",
            encoding="utf-8",
        )
        (self.proje / "lib.rs").write_text(
            "pub struct Veri { pub x: i32 }\n"
            "enum Durum { Acik }\n"
            "pub trait Islem { fn uygula(&self); }\n"
            "impl Islem for Veri {\n"
            "    fn uygula(&self) {}\n"
            "}\n",
            encoding="utf-8",
        )
        (self.proje / "hesap.c").write_text(
            "struct Nokta { int x; };\n"
            "typedef unsigned long u64;\n"
            "int bildirim(int x);\n"
            "int carp(int a, int b) {\n"
            "    return a * b;\n"
            "}\n",
            encoding="utf-8",
        )
        (self.proje / ".git").mkdir()
        (self.proje / ".git" / "ic.py").write_text("def git_atlanmali():\n    pass\n", encoding="utf-8")
        (self.proje / "__pycache__").mkdir()
        (self.proje / "__pycache__" / "c.py").write_text("def cache_atlanmali():\n    pass\n", encoding="utf-8")
        (self.proje / "buyuk.py").write_text(
            "def buyuk_atlanmali():\n    pass\n" + ("# dolgu\n" * 150000),
            encoding="utf-8",
        )

    def test_coklu_dil_sembolleri_ve_filtreler(self) -> None:
        """py, kt, rs ve c dosyalarından sembolleri çıkarır; .git/pycache/1MB+ atlanır."""
        bulunan = {(s.ad, s.tur, s.dosya) for s in kod_harita.semboller(self.proje)}
        beklenen = {
            ("Hesap", "class", "ornek.py"),
            ("Hesap.topla", "def", "ornek.py"),
            ("Hesap.bekle", "async def", "ornek.py"),
            ("yardimci", "def", "ornek.py"),
            ("Akis", "interface", "Servis.kt"),
            ("Kayit", "class", "Servis.kt"),
            ("Depo", "object", "Servis.kt"),
            ("calistir", "fun", "Servis.kt"),
            ("Veri", "struct", "lib.rs"),
            ("Durum", "enum", "lib.rs"),
            ("Islem", "trait", "lib.rs"),
            ("Veri", "impl", "lib.rs"),
            ("uygula", "fn", "lib.rs"),
            ("Nokta", "struct", "hesap.c"),
            ("u64", "typedef", "hesap.c"),
            ("carp", "func", "hesap.c"),
        }
        self.assertTrue(beklenen.issubset(bulunan))
        adlar = {s.ad for s in kod_harita.semboller(self.proje)}
        self.assertNotIn("bildirim", adlar)
        self.assertNotIn("git_atlanmali", adlar)
        self.assertNotIn("cache_atlanmali", adlar)
        self.assertNotIn("buyuk_atlanmali", adlar)

    def test_tanim_ve_mtime_onbellek(self) -> None:
        """tanim hem metot hem Sinif.metot eşler; mtime değişmezse önbellekten okur."""
        self.assertEqual(len(kod_harita.tanim(self.proje, "topla")), 1)
        self.assertEqual(kod_harita.tanim(self.proje, "Hesap.topla")[0].satir, 2)

        anahtar = hashlib.sha1(str(self.proje.resolve()).encode("utf-8")).hexdigest()
        ob_yol = self.durum / "kod-harita" / f"{anahtar}.json"
        self.assertTrue(ob_yol.is_file())

        with mock.patch.object(kod_harita, "_dosyadan_semboller", side_effect=AssertionError("yeniden ayrıştırıldı")):
            tekrar = kod_harita.semboller(self.proje)
        self.assertTrue(any(s.ad == "carp" for s in tekrar))

    def test_cagiranlar_rg_ve_python_yedegi(self) -> None:
        """Tanım satırı çıkarılır ve kapsayan en yakın önceki sembol adı eklenir."""
        satir_cikti = f"{self.proje / 'ornek.py'}:3:        return yardimci(a) + b\n{self.proje / 'ornek.py'}:8:def yardimci(x):\n"
        sahte_rg = subprocess.CompletedProcess(["rg"], 0, stdout=satir_cikti, stderr="")
        with mock.patch.object(subprocess, "run", return_value=sahte_rg):
            rg_sonuc = kod_harita.cagiranlar(self.proje, "yardimci")
        self.assertEqual(len(rg_sonuc), 1)
        self.assertEqual(rg_sonuc[0]["dosya"], "ornek.py")
        self.assertEqual(rg_sonuc[0]["satir"], 3)
        self.assertEqual(rg_sonuc[0]["icinde"], "Hesap.topla")

        with mock.patch.object(subprocess, "run", side_effect=FileNotFoundError("rg yok")):
            py_sonuc = kod_harita.cagiranlar(self.proje, "yardimci")
        self.assertEqual(len(py_sonuc), 1)
        self.assertEqual(py_sonuc[0]["icinde"], "Hesap.topla")

    def test_ozet_kirpma_tek_dosya_ve_cli(self) -> None:
        """ozet girintili ana hat üretir, en_cok ile kırpar, tek dosya ve CLI çalışır."""
        tam = kod_harita.ozet(self.proje / "ornek.py")
        self.assertIn("  L1: class Hesap", tam)
        self.assertIn("    L2: def Hesap.topla", tam)

        kirpik = kod_harita.ozet(self.proje, en_cok=3)
        self.assertEqual(len(kirpik.splitlines()), 3)
        self.assertIn("satır daha", kirpik)

        cikti = io.StringIO()
        with contextlib.redirect_stdout(cikti):
            kod = kod_harita.main(["tanim", "carp", "--kok", str(self.proje)])
        self.assertEqual(kod, 0)
        self.assertIn("hesap.c:4: [func] carp", cikti.getvalue())


if __name__ == "__main__":
    unittest.main()
