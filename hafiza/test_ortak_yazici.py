"""ortak.sona_ekle ve tek yazıcı makine testleri."""
import importlib
import os
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ortak  # noqa: E402


class YaziciTesti(unittest.TestCase):
    def test_sona_ekle_tekrarlamaz(self) -> None:
        with tempfile.TemporaryDirectory() as k:
            yol = Path(k) / "a.md"
            ortak.sona_ekle(yol, "# A\n", "## x\nbir")
            ortak.sona_ekle(yol, "# A\n", "## x\nbir")
            self.assertEqual(yol.read_text(encoding="utf-8").count("## x"), 1)

    def test_yazici_olmayan_makine(self) -> None:
        with mock.patch.dict(os.environ, {"HAFIZA_YAZICI_MAKINE": "baska-makine"}):
            izinli, neden = ortak.yazici_makine_mi()
        self.assertFalse(izinli)
        self.assertIn("baska-makine", neden)
        with mock.patch.dict(os.environ, {"HAFIZA_YAZICI_MAKINE": socket.gethostname()}):
            self.assertTrue(ortak.yazici_makine_mi()[0])


if __name__ == "__main__":
    unittest.main()
