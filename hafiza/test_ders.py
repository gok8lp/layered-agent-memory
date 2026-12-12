"""ders.py birim testleri."""
from __future__ import annotations

import contextlib
import importlib
import io
import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

_DIZIN = str(Path(__file__).resolve().parent)
if _DIZIN not in sys.path:
    sys.path.insert(0, _DIZIN)

import ders
import ortak


class TestDers(unittest.TestCase):
    """ders aday çıkarma, gizli maskeleme, kabul/reddet ve tekrar-hata testleri."""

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
        for modul in (ortak, ders):
            importlib.reload(modul)
        ortak.COMPANION.mkdir(parents=True, exist_ok=True)
        (self.vault / "knowledge").mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        self._home_patch.stop()
        self._env.stop()
        for modul in (ortak, ders):
            importlib.reload(modul)
        self._tmp.cleanup()

    def _claude_log_yaz(self, dosya_adi: str, satirlar: list[dict[str, object]], mtime: float | None = None) -> Path:
        yol = self.fake_home / ".claude" / "projects" / "test-projesi" / dosya_adi
        yol.parent.mkdir(parents=True, exist_ok=True)
        yol.write_text("\n".join(json.dumps(s, ensure_ascii=False) for s in satirlar) + "\n", encoding="utf-8")
        if mtime is not None:
            os.utime(yol, (mtime, mtime))
        return yol

    def _gozlem_db_kur(self, bugun_str: str) -> None:
        db_yol = self.durum / "gozlem.db"
        with sqlite3.connect(str(db_yol)) as bag:
            bag.execute("CREATE TABLE arac(oturum TEXT, zaman TEXT, ajan TEXT, arac TEXT, hata INT)")
            bag.executemany(
                "INSERT INTO arac VALUES (?, ?, ?, ?, ?)",
                [
                    ("o1", f"{bugun_str}T10:00:00", "claude", "Bash", 1),
                    ("o1", f"{bugun_str}T10:05:00", "claude", "Bash", 1),
                    ("o2", f"{bugun_str}T11:00:00", "claude", "Bash", 1),
                    ("o3", f"{bugun_str}T11:10:00", "agy", "read_file", 1),
                    ("o3", f"{bugun_str}T11:12:00", "agy", "read_file", 1),
                    ("o4", f"{bugun_str}T11:15:00", "agy", "read_file", 0),
                ],
            )

    def test_kaliplar_gizli_ve_tekrar_hata(self) -> None:
        """Düzeltme kalıpları yakalanır, tool_result atlanır, sır gizlenir ve ≥3 hata listelenir."""
        bugun = ortak.simdi().date().isoformat()
        self._claude_log_yaz(
            "oturum.jsonl",
            [
                {
                    "type": "user",
                    "uuid": "u1",
                    "sessionId": "oturum123456",
                    "timestamp": f"{bugun}T09:00:00+03:00",
                    "message": {"role": "user", "content": "Hayır, öyle değil; bundan sonra pytest kullan."},
                },
                {
                    "type": "user",
                    "uuid": "u2",
                    "sessionId": "oturum123456",
                    "timestamp": f"{bugun}T09:01:00+03:00",
                    "message": {
                        "role": "user",
                        "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "Yanlış çıktı"}],
                    },
                },
                {
                    "type": "user",
                    "uuid": "u3",
                    "sessionId": "oturum123456",
                    "timestamp": f"{bugun}T09:02:00+03:00",
                    "message": {"role": "user", "content": "Yanlış! token=sk-1234567890abcdef123456 buraya yazma."},
                },
                {
                    "type": "user",
                    "uuid": "u4",
                    "sessionId": "oturum123456",
                    "timestamp": f"{bugun}T09:03:00+03:00",
                    "message": {"role": "user", "content": "Tamam eline sağlık."},
                },
                {
                    "type": "user",
                    "uuid": "u5",
                    "sessionId": "oturum123456",
                    "timestamp": f"{bugun}T09:04:00+03:00",
                    "message": {"role": "user", "content": "Neden bu dosyayı sildin yaptın? " + ("ek " * 40)},
                },
            ],
        )
        self._claude_log_yaz(
            "eski.jsonl",
            [
                {
                    "type": "user",
                    "uuid": "u-eski",
                    "sessionId": "eski9999",
                    "timestamp": "2025-01-01T09:00:00+03:00",
                    "message": {"role": "user", "content": "Asla bunu yapma."},
                }
            ],
            mtime=time.time() - 10 * 86400,
        )
        self._gozlem_db_kur(bugun)

        liste = ders.adaylar(gun=2)
        self.assertEqual(len(liste), 4)
        turler = [a.tur for a in liste]
        self.assertEqual(turler.count("duzeltme"), 3)
        self.assertEqual(turler.count("tekrar-hata"), 1)
        self.assertTrue(any(a.alinti == "[gizli]" for a in liste))
        self.assertTrue(all(len(a.alinti) <= 80 for a in liste))
        self.assertEqual(ders.sayi(gun=2), 4)

    def test_yaz_kabul_ve_reddet(self) -> None:
        """yaz dosyayı üretir; kabul dersler.md'ye yazar; kabul/reddet durumu günceller."""
        bugun = ortak.simdi().date().isoformat()
        self._claude_log_yaz(
            "o.jsonl",
            [
                {
                    "type": "user",
                    "uuid": "u-kabul",
                    "sessionId": "sessABCD1234",
                    "timestamp": f"{bugun}T08:00:00+03:00",
                    "message": {"role": "user", "content": "Bir daha elle yazma."},
                },
                {
                    "type": "user",
                    "uuid": "u-red",
                    "sessionId": "sessABCD1234",
                    "timestamp": f"{bugun}T08:05:00+03:00",
                    "message": {"role": "user", "content": "Asla global pip kullanma."},
                },
            ],
        )
        hedef_md = ders.yaz(gun=2)
        self.assertTrue(hedef_md.is_file())
        icerik = hedef_md.read_text(encoding="utf-8")
        self.assertIn("hafiza ders kabul <id> --kural", icerik)

        adaylar = ders.adaylar(gun=2)
        self.assertEqual(len(adaylar), 2)
        ilk, ikinci = adaylar[0], adaylar[1]

        dersler_yolu = ders.kabul(ilk.id, "Otomatik üretici kullan")
        self.assertEqual(dersler_yolu, self.vault / "knowledge" / "dersler.md")
        dersler_metin = dersler_yolu.read_text(encoding="utf-8")
        self.assertIn(f"- {bugun} · Otomatik üretici kullan (kaynak: oturum sessABCD, ders adayı {ilk.id})", dersler_metin)

        with self.assertRaises(ValueError):
            ders.kabul(ikinci.id, "parola: cokgizli123")

        with contextlib.redirect_stdout(io.StringIO()):
            kod = ders.main(["reddet", ikinci.id])
        self.assertEqual(kod, 0)
        self.assertEqual(ders.sayi(gun=2), 0)

        kurallar_yolu = ders.kabul("manuel0001", "Türkçe yaz", hedef="kurallar")
        self.assertEqual(kurallar_yolu, ortak.COMPANION / "Kurallar.md")
        self.assertIn("Türkçe yaz", kurallar_yolu.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()


class GenisSozlukTesti(unittest.TestCase):
    """Yeni düzeltme kalıpları ve uzun mesajın yalnız baş/son taraması."""

    def test_yeni_kaliplar(self) -> None:
        for m in ["onu değil şunu yap", "kaç kere söyleyeceğim", "olmamış bu", "sakın silme", "from now on use X"]:
            self.assertTrue(ders.DUZELTME_RE.search(m), m)

    def test_uzun_mesaj_bas_ve_son(self) -> None:
        orta = "x " * 2000 + " hayır " + "y " * 2000
        self.assertFalse(ders.DUZELTME_RE.search(ders.taranacak_kisim(orta)))
        self.assertTrue(ders.DUZELTME_RE.search(ders.taranacak_kisim("hayır böyle değil\n" + orta)))
