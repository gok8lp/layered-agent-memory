"""isyeri.py birim testleri (gerçek geçici git deposu ile)."""
from __future__ import annotations

import contextlib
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

import isyeri
import ortak


class TestIsyeri(unittest.TestCase):
    """Yalıtılmış worktree açma, listeleme ve kapatma testleri."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        kok = Path(self._tmp.name)
        self.durum = kok / "durum"
        self.vault = kok / "vault"
        self.home = kok / "home"
        self.repo = kok / "ornek-repo"
        for p in (self.durum, self.vault, self.home, self.repo):
            p.mkdir()
        self._env = mock.patch.dict(
            os.environ,
            {"HAFIZA_VAULT": str(self.vault), "HAFIZA_DURUM": str(self.durum)},
        )
        self._env.start()
        self._home_patch = mock.patch.object(Path, "home", return_value=self.home)
        self._home_patch.start()
        self._modulleri_yukle()
        self._git_kur()

    def tearDown(self) -> None:
        self._home_patch.stop()
        self._env.stop()
        self._modulleri_yukle()
        self._tmp.cleanup()

    def _modulleri_yukle(self) -> None:
        importlib.reload(ortak)
        importlib.reload(isyeri)

    def _git(self, yol: Path, *args: str) -> str:
        sonuc = subprocess.run(
            ["git", "-C", str(yol), *args],
            capture_output=True,
            text=True,
            check=True,
        )
        return sonuc.stdout.strip()

    def _git_kur(self) -> None:
        self._git(self.repo, "init")
        self._git(self.repo, "config", "user.name", "Test")
        self._git(self.repo, "config", "user.email", "test@example.com")
        self._git(self.repo, "config", "commit.gpgsign", "false")
        (self.repo / "README.md").write_text("baslangic\n", encoding="utf-8")
        self._git(self.repo, "add", "README.md")
        self._git(self.repo, "commit", "-m", "ilk")

    def test_ac_liste_ve_zaten_varsa(self) -> None:
        """ac lane adını temizler, aynı yolu ikinci çağrıda geri verir ve liste gösterir."""
        wt = isyeri.ac(self.repo, "Lane_A!")
        self.assertEqual(wt, self.durum / "isyerleri" / "ornek-repo" / "lane-a")
        self.assertTrue(wt.is_dir())
        self.assertEqual(isyeri.ac(self.repo, "Lane_A!"), wt)

        kayitlar = isyeri.liste()
        self.assertEqual(len(kayitlar), 1)
        self.assertEqual(kayitlar[0]["repo"], "ornek-repo")
        self.assertEqual(kayitlar[0]["lane"], "lane-a")
        self.assertTrue(str(kayitlar[0]["dal"]).startswith("ajan/lane-a-"))
        self.assertFalse(kayitlar[0]["kirli"])

    def test_ac_commit_kapat_birlestir_ve_dal_korunur(self) -> None:
        """aç -> dosya commit -> kapat --birlestir -> ana dalda dosya var, dal silinmez."""
        wt = isyeri.ac(self.repo, "feat")
        (wt / "yeni.txt").write_text("merhaba\n", encoding="utf-8")
        self._git(wt, "add", "yeni.txt")
        self._git(wt, "commit", "-m", "yeni dosya")

        cikti = io.StringIO()
        with contextlib.redirect_stdout(cikti):
            kod = isyeri.main(["kapat", str(self.repo), "feat", "--birlestir"])

        self.assertEqual(kod, 0)
        self.assertIn("Birleştirildi", cikti.getvalue())
        self.assertTrue((self.repo / "yeni.txt").is_file())
        self.assertEqual((self.repo / "yeni.txt").read_text(encoding="utf-8"), "merhaba\n")
        self.assertFalse(wt.exists())
        self.assertEqual(isyeri.liste(), [])
        dallar = self._git(self.repo, "branch", "--list", "ajan/feat-*")
        self.assertTrue(dallar)

    def test_kirli_kapatma_reddi(self) -> None:
        """Commit edilmemiş değişiklik varsa kapatma reddedilir ve worktree korunur."""
        wt = isyeri.ac(self.repo, "kirli-is")
        (wt / "taslak.txt").write_text("bitmedi\n", encoding="utf-8")

        kayitlar = isyeri.liste()
        self.assertEqual(len(kayitlar), 1)
        self.assertTrue(kayitlar[0]["kirli"])

        with self.assertRaises(RuntimeError):
            isyeri.kapat(self.repo, "kirli-is", birlestir=True)
        self.assertTrue(wt.exists())

        hata = io.StringIO()
        with contextlib.redirect_stderr(hata):
            kod = isyeri.main(["kapat", str(self.repo), "kirli-is"])
        self.assertEqual(kod, 1)
        self.assertIn("kirli", hata.getvalue())
        self.assertTrue(wt.exists())

    def test_cakisma_abort_ve_worktree_korunur(self) -> None:
        """Birleştirme çakışmasında merge --abort yapılır ve işyeri açık bırakılır."""
        (self.repo / "ortak.txt").write_text("taban\n", encoding="utf-8")
        self._git(self.repo, "add", "ortak.txt")
        self._git(self.repo, "commit", "-m", "ortak")

        wt = isyeri.ac(self.repo, "cakisma")
        (wt / "ortak.txt").write_text("ajan\n", encoding="utf-8")
        self._git(wt, "add", "ortak.txt")
        self._git(wt, "commit", "-m", "ajan degisikligi")

        (self.repo / "ortak.txt").write_text("ana\n", encoding="utf-8")
        self._git(self.repo, "add", "ortak.txt")
        self._git(self.repo, "commit", "-m", "ana degisikligi")

        with self.assertRaises(RuntimeError) as ctx:
            isyeri.kapat(self.repo, "cakisma", birlestir=True)
        self.assertIn("merge --abort", str(ctx.exception))
        self.assertTrue(wt.exists())
        self.assertFalse((self.repo / ".git" / "MERGE_HEAD").exists())
        self.assertEqual((self.repo / "ortak.txt").read_text(encoding="utf-8"), "ana\n")


if __name__ == "__main__":
    unittest.main()
