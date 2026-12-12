"""calistir.py birim testleri (yalnız geçici klasörler kullanır)."""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

EVAL_DIZINI = Path(__file__).resolve().parent
if str(EVAL_DIZINI) not in sys.path:
    sys.path.insert(0, str(EVAL_DIZINI))

import calistir  # noqa: E402


class TestKarsilastirma(unittest.TestCase):
    """Taban karşılaştırma ve gerileme tespiti testleri."""

    def test_gerileme_tespiti(self) -> None:
        taban = {"a": True, "b": False}
        sonuclar = [
            calistir.VakaSonuc("a", "yonlendirici", False),
            calistir.VakaSonuc("b", "yonlendirici", False),
        ]
        fark = calistir.karsilastir(sonuclar, taban)
        self.assertEqual(fark["gerilemeler"], ["a"])
        self.assertEqual(fark["iyilesmeler"], [])
        self.assertEqual(fark["yeni_kalanlar"], [])

    def test_yeni_vaka_gerileme_sayilmaz(self) -> None:
        taban = {"a": True}
        sonuclar = [
            calistir.VakaSonuc("a", "yonlendirici", True),
            calistir.VakaSonuc("yeni-kalan", "yonlendirici", False),
        ]
        fark = calistir.karsilastir(sonuclar, taban)
        self.assertEqual(fark["gerilemeler"], [])
        self.assertEqual(fark["yeni_kalanlar"], ["yeni-kalan"])

    def test_iyilesme(self) -> None:
        taban = {"b": False}
        sonuclar = [calistir.VakaSonuc("b", "talimat", True)]
        fark = calistir.karsilastir(sonuclar, taban)
        self.assertEqual(fark["gerilemeler"], [])
        self.assertEqual(fark["iyilesmeler"], ["b"])


class TestTalimat(unittest.TestCase):
    """Talimat paketi ve Türkçe harf küçültme testleri."""

    def test_talimat_gecici_dosya_ve_turkce_buyuk_i(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            kok = Path(tmp)
            (kok / "AGENTS.md").write_text("Türkçe konuş.\nİzinli işlem.\n", encoding="utf-8")
            (kok / "BOZUK.md").write_text("İngilizce konuş.\n", encoding="utf-8")
            vaka_yolu = kok / "talimat.jsonl"
            vakalar = [
                {"id": "t-ok", "dosya": "AGENTS.md", "icermeli": ["TÜRKÇE KONUŞ", "izinli işlem"], "icermemeli": ["yasak"]},
                {"id": "t-eksik", "dosya": "AGENTS.md", "icermeli": ["olmayan cümle"], "icermemeli": []},
                {"id": "t-yasak", "dosya": "BOZUK.md", "icermeli": [], "icermemeli": ["ingilizce konuş"]},
                {"id": "t-yok", "dosya": "YOK.md", "icermeli": ["a"], "icermemeli": []},
                {"id": "t-disari", "dosya": "../disari.md", "icermeli": [], "icermemeli": []},
            ]
            vaka_yolu.write_text("\n".join(json.dumps(v, ensure_ascii=False) for v in vakalar) + "\n", encoding="utf-8")

            sonuclar = {s.id: s for s in calistir.talimat_kos(vaka_yolu, kok)}
            self.assertTrue(sonuclar["t-ok"].gecti)
            self.assertFalse(sonuclar["t-eksik"].gecti)
            self.assertFalse(sonuclar["t-yasak"].gecti)
            self.assertFalse(sonuclar["t-yok"].gecti)
            self.assertFalse(sonuclar["t-disari"].gecti)


class TestSkillYapi(unittest.TestCase):
    """SKILL.md frontmatter doğrulama testleri."""

    def test_skill_yapi_kurallari(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            kok = Path(tmp)
            for ad, icerik in {
                "gecerli": "---\nname: gecerli\ndescription: >\n  Kısa çok satırlı\n  açıklama.\n---\n",
                "yanlis-ad": "---\nname: baska\ndescription: tam\n---\n",
                "uzun": f"---\nname: uzun\ndescription: {'a' * 1025}\n---\n",
                "basliksiz": "# Frontmatter yok\n",
            }.items():
                d = kok / ad
                d.mkdir()
                (d / "SKILL.md").write_text(icerik, encoding="utf-8")

            sonuclar = {s.id: s for s in calistir.skill_yapi_kos(kok)}
            self.assertTrue(sonuclar["skill-gecerli"].gecti)
            self.assertFalse(sonuclar["skill-yanlis-ad"].gecti)
            self.assertFalse(sonuclar["skill-uzun"].gecti)
            self.assertFalse(sonuclar["skill-basliksiz"].gecti)


class TestMainAkisi(unittest.TestCase):
    """main() akışı, taban yazımı, çıkış kodu ve bildirim testleri."""

    def test_taban_guncelle_gerileme_ve_bildir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            kok = Path(tmp)
            taban_yolu = kok / "taban.json"
            durum_dizini = kok / "durum"
            vakalar_dizini = kok / "vakalar"
            vakalar_dizini.mkdir()
            (vakalar_dizini / "yonlendirici.jsonl").write_text('{"id":"v1","istek":"test"}\n', encoding="utf-8")
            sahte_yon = kok / "yon.py"
            sahte_yon.write_text("", encoding="utf-8")

            with (
                mock.patch.dict(
                    os.environ,
                    {"HAFIZA_DURUM": str(durum_dizini), "HAFIZA_YONLENDIRICI": str(sahte_yon)},
                    clear=False,
                ),
                mock.patch.object(calistir, "VAKALAR_DIZINI", vakalar_dizini),
                mock.patch.object(calistir, "TABAN_YOLU", taban_yolu),
                mock.patch.object(calistir, "yonlendirici_kos", return_value=[calistir.VakaSonuc("v1", "yonlendirici", True)]),
                mock.patch.object(calistir, "talimat_kos", return_value=[]),
                mock.patch.object(calistir, "skill_yapi_kos", return_value=[]),
                mock.patch.object(calistir, "hafiza_kos", return_value=[calistir.VakaSonuc("hafiza-unittest", "hafiza", True)]),
            ):
                os.environ.pop("HAFIZA_SKILL_DIZINI", None)
                cikti = io.StringIO()
                with contextlib.redirect_stdout(cikti):
                    rc = calistir.main(["--taban-guncelle", "--json"])
                self.assertEqual(rc, 0)
                veri = json.loads(cikti.getvalue())
                self.assertEqual(veri["gerilemeler"], [])
                self.assertTrue(json.loads(taban_yolu.read_text(encoding="utf-8"))["v1"])
                self.assertTrue((durum_dizini / "eval-son.json").is_file())

            with (
                mock.patch.dict(
                    os.environ,
                    {"HAFIZA_DURUM": str(durum_dizini), "HAFIZA_YONLENDIRICI": str(sahte_yon)},
                    clear=False,
                ),
                mock.patch.object(calistir, "VAKALAR_DIZINI", vakalar_dizini),
                mock.patch.object(calistir, "TABAN_YOLU", taban_yolu),
                mock.patch.object(calistir, "yonlendirici_kos", return_value=[calistir.VakaSonuc("v1", "yonlendirici", False, "kaldı")]),
                mock.patch.object(calistir, "talimat_kos", return_value=[]),
                mock.patch.object(calistir, "skill_yapi_kos", return_value=[]),
                mock.patch.object(calistir, "hafiza_kos", return_value=[calistir.VakaSonuc("hafiza-unittest", "hafiza", True)]),
                mock.patch("calistir.subprocess.run", side_effect=FileNotFoundError) as sahte_run,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                os.environ.pop("HAFIZA_SKILL_DIZINI", None)
                rc = calistir.main(["--bildir"])
                self.assertEqual(rc, 1)
                sahte_run.assert_called_once_with(["notify-send", "Eval gerilemesi", "v1"], check=False)


class TestVakaDosyalari(unittest.TestCase):
    """Örnek JSONL vaka dosyalarının biçim ve sayı kontrolü."""

    def test_ornek_vaka_sayilari_ve_bicim(self) -> None:
        yon = calistir.jsonl_oku(EVAL_DIZINI / "vakalar" / "yonlendirici.ornek.jsonl")
        tal = calistir.jsonl_oku(EVAL_DIZINI / "vakalar" / "talimat.ornek.jsonl")
        self.assertEqual(len(yon), 3)
        self.assertEqual(len(tal), 2)
        for v in yon:
            self.assertIn("id", v)
            self.assertIn("istek", v)
        for v in tal:
            self.assertIn("id", v)
            self.assertEqual(v["dosya"], "AGENTS.md")

    def test_env_ile_yonlendirici_ve_skill_yapi(self) -> None:
        """HAFIZA_YONLENDIRICI, HAFIZA_SKILL_DIZINI ve HAFIZA_TALIMAT_KOK dinamik çalışır."""
        with tempfile.TemporaryDirectory() as tmp:
            kok = Path(tmp)
            mod_yol = kok / "ozel_yon.py"
            mod_yol.write_text(
                "def eslesen_skiller(istek: str):\n"
                "    return (['kod-inceleme'], []) if 'pull request' in istek else ([], [])\n",
                encoding="utf-8",
            )
            yon_vaka = kok / "yon.jsonl"
            yon_vaka.write_text(
                (EVAL_DIZINI / "vakalar" / "yonlendirici.ornek.jsonl").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            sonuclar = {s.id: s for s in calistir.yonlendirici_kos(yon_vaka, mod_yol)}
            self.assertTrue(sonuclar["yon-kod-inceleme"].gecti)
            self.assertFalse(sonuclar["yon-hata-ayiklama"].gecti)
            self.assertTrue(sonuclar["yon-genel-soru"].gecti)

            (kok / "AGENTS.md").write_text("Türkçe yanıt ver; her iddiada kaynak göster.\n", encoding="utf-8")
            tal_sonuc = calistir.talimat_kos(EVAL_DIZINI / "vakalar" / "talimat.ornek.jsonl", kok)
            self.assertTrue(all(s.gecti for s in tal_sonuc))


if __name__ == "__main__":
    unittest.main()
