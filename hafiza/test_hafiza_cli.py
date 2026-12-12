"""hafiza.py İngilizce takma ad testleri."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hafiza  # noqa: E402


class CeviriTesti(unittest.TestCase):
    def test_komut_ve_bayrak_cevrilir(self):
        self.assertEqual(hafiza.cevir(["facts", "now", "--date", "2026-01-01"]),
                         ["zaman", "simdi", "--tarih", "2026-01-01"])

    def test_serbest_metin_cevrilmez(self):
        self.assertEqual(hafiza.cevir(["write", "--text", "now", "--source", "list"]),
                         ["yaz", "--metin", "now", "--kaynak", "list"])


    def test_esittir_ve_ac_basligi(self):
        self.assertEqual(hafiza.cevir(["facts", "now", "--date=2026-01-01"]), ["zaman", "simdi", "--tarih=2026-01-01"])
        self.assertEqual(hafiza.cevir(["open", "list"]), ["ac", "list"])


if __name__ == "__main__":
    unittest.main()
