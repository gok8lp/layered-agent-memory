"""ortak.py birim testleri."""
from __future__ import annotations

import importlib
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


class TestOrtak(unittest.TestCase):
    """VAULT, hafıza klasörü ve DURUM çözümlemesi testleri."""

    def test_eski_companion_kesfi_ve_env(self) -> None:
        """Geriye uyumluluk: tek *companion klasörü bulunur; HAFIZA_COMPANION hâlâ geçerli."""
        with tempfile.TemporaryDirectory() as tmp:
            kok = Path(tmp)
            (kok / "01-Companion").mkdir()

            with mock.patch.dict(os.environ, {"HAFIZA_VAULT": str(kok)}, clear=False):
                os.environ.pop("HAFIZA_COMPANION", None)
                os.environ.pop("HAFIZA_MEMORY_DIR", None)
                importlib.reload(ortak)
                self.assertEqual(ortak.MEMORY, kok / "01-Companion")

            (kok / "02-Companion").mkdir()
            with mock.patch.dict(os.environ, {"HAFIZA_VAULT": str(kok)}, clear=False):
                os.environ.pop("HAFIZA_COMPANION", None)
                os.environ.pop("HAFIZA_MEMORY_DIR", None)
                importlib.reload(ortak)
                self.assertEqual(ortak.MEMORY, kok / "memory")

            with mock.patch.dict(
                os.environ,
                {"HAFIZA_VAULT": str(kok), "HAFIZA_COMPANION": "OzelCompanion"},
                clear=False,
            ):
                os.environ.pop("HAFIZA_MEMORY_DIR", None)
                importlib.reload(ortak)
                self.assertEqual(ortak.MEMORY, kok / "OzelCompanion")

        importlib.reload(ortak)

    def test_vault_varsayilan_cwd(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            eski_cwd = Path.cwd()
            try:
                os.chdir(tmp)
                with mock.patch.dict(os.environ, {}, clear=False):
                    os.environ.pop("HAFIZA_VAULT", None)
                    os.environ.pop("HAFIZA_COMPANION", None)
                    os.environ.pop("HAFIZA_MEMORY_DIR", None)
                    importlib.reload(ortak)
                    self.assertEqual(ortak.VAULT, Path(tmp).resolve())
            finally:
                os.chdir(eski_cwd)
        importlib.reload(ortak)


if __name__ == "__main__":
    unittest.main()
