"""uyku.py birim testleri."""
from __future__ import annotations

import contextlib
import importlib
import io
import json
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

import acilis
import ortak
import puan
import ram
import uyku
import zaman


class TestUyku(unittest.TestCase):
    """uyku.calistir ve koruma kuralları için birim testleri."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        kok = Path(self._tmp.name)
        self.vault = kok / "vault"
        self.durum = kok / "durum"
        self.fake_home = kok / "home"
        self.vault.mkdir()
        self.durum.mkdir()
        self.fake_home.mkdir()
        self.sinir_dosyasi = kok / "sinirlar.json"
        self._env = mock.patch.dict(
            os.environ,
            {
                "HAFIZA_VAULT": str(self.vault),
                "HAFIZA_DURUM": str(self.durum),
                "HAFIZA_SINIRLAR_DOSYASI": str(self.sinir_dosyasi),
            },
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
        for modul in (ortak, zaman, puan, ram, acilis, uyku):
            importlib.reload(modul)

    def _threads_yaz(self, icerik: str) -> None:
        ortak.THREADS.write_text(icerik, encoding="utf-8")

    def _sinir_ayarla(self, threads_siniri: int) -> None:
        self.sinir_dosyasi.write_text(json.dumps({"Threads.md": threads_siniri}), encoding="utf-8")

    def test_eski_adim_ve_onceki_arsive_gider(self) -> None:
        """(Eski adım: ...) ve Önceki: ... Threads'ten çıkar ve Threads-uyku.md'ye yazılır."""
        self._threads_yaz(
            "# Threads\n\n## Active Threads\n"
            "### Ağ Bakımı\n"
            "- **Sonraki adım:** 2026-12-10 portu kapat. (Eski adım: 2026-11-05 duvarı incele)\n"
            "- **Durum (2026-12-10):** Aktif. Önceki: 2026-10-01 eski kurulum.\n"
        )
        sonuc = uyku.calistir(kuru=False, model=None)
        self.assertEqual(sonuc["tasinan_satir"], 2)
        self.assertLess(sonuc["sonra"], sonuc["once"])

        guncel = ortak.THREADS.read_text(encoding="utf-8")
        self.assertNotIn("Eski adım:", guncel)
        self.assertNotIn("Önceki:", guncel)
        self.assertIn("2026-12-10 portu kapat.", guncel)

        arsiv = (ortak.ARSIV / "Threads-uyku.md").read_text(encoding="utf-8")
        self.assertIn("(Eski adım: 2026-11-05 duvarı incele)", arsiv)
        self.assertIn("Önceki: 2026-10-01 eski kurulum.", arsiv)
        self.assertTrue((self.vault / "knowledge" / "uyku-raporu.md").is_file())
        self.assertTrue(list((self.durum / "yedek").glob("Threads-*.md")))

    def test_tekrar_eden_durumda_en_yeni_kalir(self) -> None:
        """Aynı kalın alan etiketinde yalnız en yeni tarihli satır Threads'te kalır."""
        self._threads_yaz(
            "# Threads\n\n## Active Threads\n"
            "### Sunucu\n"
            "- **Durum (2026-10-01):** Eski durum.\n"
            "- **Durum (2026-12-09):** Güncel durum.\n"
            "- **Durum (2026-11-15):** Orta durum.\n"
        )
        sonuc = uyku.calistir(kuru=False, model=None)
        self.assertEqual(sonuc["tasinan_satir"], 2)

        guncel = ortak.THREADS.read_text(encoding="utf-8")
        self.assertIn("2026-12-09", guncel)
        self.assertNotIn("Eski durum.", guncel)
        self.assertNotIn("Orta durum.", guncel)

        arsiv = (ortak.ARSIV / "Threads-uyku.md").read_text(encoding="utf-8")
        self.assertIn("Eski durum.", arsiv)
        self.assertIn("Orta durum.", arsiv)

    def test_dusuk_puanli_kart_uyur_sabit_kalir(self) -> None:
        """Bütçe aşımında düşük puanlı (<0.35) ve sabit olmayan kart arşive uyur."""
        self._sinir_ayarla(220)
        self._threads_yaz(
            "# Threads\n\n## Active Threads\n"
            "### Planlama: 2 günlük plan\n"
            "- 2025-01-01 sabit içerik burada kalmalı.\n"
            "### Güncel Proje\n"
            "- **Açık:** 2026-12-11 bugünkü iş devam ediyor.\n"
            "### Çok Eski Konu\n"
            "- 2023-01-01 uzun zamandır dokunulmayan eski not.\n"
        )
        with mock.patch.dict(os.environ, {"HAFIZA_SABIT": "Planlama"}):
            sonuc = uyku.calistir(kuru=False, model=None, butce_orani=0.9)
        self.assertEqual(sonuc["uyuyan_kart"], 1)

        guncel = ortak.THREADS.read_text(encoding="utf-8")
        self.assertIn("Planlama: 2 günlük plan", guncel)
        self.assertIn("Güncel Proje", guncel)
        self.assertNotIn("Çok Eski Konu", guncel)

        arsiv = (ortak.ARSIV / "Threads-uyku.md").read_text(encoding="utf-8")
        self.assertIn("uyudu (puan", arsiv)
        self.assertIn("Çok Eski Konu", arsiv)

    def test_kuru_modda_dosya_degismez(self) -> None:
        """kuru=True hiçbir vault veya durum dosyası oluşturmaz/değiştirmez."""
        ham = (
            "# Threads\n\n## Active Threads\n"
            "### Deneme\n"
            "- **Sonraki adım:** 2026-12-10 bitir. (Eski adım: 2026-11-01 başla)\n"
        )
        self._threads_yaz(ham)
        sonuc = uyku.calistir(kuru=True, model=None)
        self.assertEqual(sonuc["tasinan_satir"], 1)
        self.assertEqual(ortak.THREADS.read_text(encoding="utf-8"), ham)
        self.assertFalse((ortak.ARSIV / "Threads-uyku.md").exists())
        self.assertFalse((self.vault / "knowledge" / "uyku-raporu.md").exists())
        self.assertFalse((self.vault / "knowledge" / "zaman-grafigi.jsonl").exists())
        self.assertFalse((self.durum / "yedek").exists())

        cikti = io.StringIO()
        with contextlib.redirect_stdout(cikti):
            kod = uyku.main(["--kuru"])
        self.assertEqual(kod, 0)
        self.assertIn("[kuru]", cikti.getvalue())

    def test_arada_dosya_degisirse_yazilmaz(self) -> None:
        """Threads.md okunduktan sonra değişirse atomik_yaz durur ve arşiv yazılmaz."""
        self._threads_yaz(
            "# Threads\n\n## Active Threads\n"
            "### Konu\n"
            "- **Durum (2026-12-01):** İlk. (Eski adım: 2026-11-01 eski)\n"
        )
        eski_ice_aktar = zaman.ice_aktar_threads

        def degistir_ve_aktar() -> int:
            res = eski_ice_aktar()
            self._threads_yaz("# Threads\n\n## Active Threads\n### Dış Müdahale\n- 2026-12-11 yeni\n")
            return res

        with mock.patch.object(zaman, "ice_aktar_threads", side_effect=degistir_ve_aktar):
            with self.assertRaises(RuntimeError):
                uyku.calistir(kuru=False, model=None)

        self.assertIn("Dış Müdahale", ortak.THREADS.read_text(encoding="utf-8"))
        self.assertFalse((ortak.ARSIV / "Threads-uyku.md").exists())

    def test_model_korumasi_tarih_dusuren_reddedilir(self) -> None:
        """Model çıktısı tarih düşürürse reddedilir; tüm korumaları sağlayan kısaltma kabul edilir."""
        uzun_metin = (
            "- **Durum (2026-12-05):** [[bilgi/sunucu]] bağlantısı ve "
            "https://ornek.example/api adresi ile `servis_kontrol` betiği çalışıyor. "
            + ("ek detay " * 140)
        )
        ham = f"# Threads\n\n## Active Threads\n### Büyük Kart\n{uzun_metin}\n"
        self._threads_yaz(ham)

        tarihsiz_cikti = (
            "- **Durum:** [[bilgi/sunucu]] https://ornek.example/api `servis_kontrol` kısa."
        )
        with mock.patch.dict(os.environ, {"HAFIZA_MODEL_KOMUT": "sahte-model --prompt"}), mock.patch.object(
            subprocess,
            "run",
            return_value=subprocess.CompletedProcess(["sahte-model"], 0, stdout=tarihsiz_cikti, stderr=""),
        ):
            sonuc_ret = uyku.calistir(kuru=False, model="evet")

        self.assertEqual(sonuc_ret["model_ret"], 1)
        self.assertEqual(sonuc_ret["model_kabul"], 0)
        self.assertIn("ek detay", ortak.THREADS.read_text(encoding="utf-8"))

        gecerli_cikti = (
            "- **Durum (2026-12-05):** [[bilgi/sunucu]] https://ornek.example/api `servis_kontrol` özet."
        )
        with mock.patch.dict(os.environ, {"HAFIZA_MODEL_KOMUT": "sahte-model --prompt"}), mock.patch.object(
            subprocess,
            "run",
            return_value=subprocess.CompletedProcess(["sahte-model"], 0, stdout=gecerli_cikti, stderr=""),
        ):
            sonuc_kabul = uyku.calistir(kuru=False, model="evet")

        self.assertEqual(sonuc_kabul["model_kabul"], 1)
        self.assertEqual(sonuc_kabul["model_ret"], 0)
        self.assertNotIn("ek detay", ortak.THREADS.read_text(encoding="utf-8"))
        self.assertIn("uyku-model", (ortak.ARSIV / "Threads-uyku.md").read_text(encoding="utf-8"))

    def test_model_komut_yoksa_atlanir(self) -> None:
        """HAFIZA_MODEL_KOMUT env yoksa --model verilse bile model adımı atlanır."""
        uzun_metin = "- **Durum (2026-12-05):** " + ("ek detay " * 200)
        self._threads_yaz(f"# Threads\n\n## Active Threads\n### Uzun Kart\n{uzun_metin}\n")
        with mock.patch.dict(os.environ, {}, clear=False), mock.patch.object(
            subprocess, "run", side_effect=AssertionError("model çağrılmamalıydı")
        ):
            os.environ.pop("HAFIZA_MODEL_KOMUT", None)
            sonuc = uyku.calistir(kuru=False, model="evet")
        self.assertEqual((sonuc["model_kabul"], sonuc["model_ret"]), (0, 0))

    def test_celiski_raporu(self) -> None:
        """Aynı konuda birden fazla aktif olgu varsa celiski sayısı ve rapor bunu listeler."""
        zaman.ekle("Proje A", "İlk aktif iddia", "a.md", "claude", "iddia", "2026-12-01")
        zaman.ekle("Proje A", "İkinci aktif iddia", "b.md", "codex", "iddia", "2026-12-02", ust_uste=True)
        self._threads_yaz("# Threads\n\n## Active Threads\n### Test\n- 2026-12-11 not\n")

        sonuc = uyku.calistir(kuru=False, model=None)
        self.assertEqual(sonuc["celiski"], 1)
        rapor = (self.vault / "knowledge" / "uyku-raporu.md").read_text(encoding="utf-8")
        self.assertIn("Proje A: 2 aktif olgu", rapor)


    def test_koruma_etiket_kaybini_reddeder(self) -> None:
        """Model **Durum:** gibi kalın alan etiketlerini düşürürse yoğunlaştırma reddedilir."""
        eski = ortak.Kart("K", "- **Kural:** uzun açıklama 2026-01-01 burada\n- **Sonraki adım:** iş")
        kotu = ortak.Kart("K", "- Kural: kısa 2026-01-01\n- Sonraki adım: iş")
        iyi = ortak.Kart("K", "- **Kural:** kısa 2026-01-01\n- **Sonraki adım:** iş")
        self.assertFalse(uyku._koruma_gecer_mi(eski, kotu))
        self.assertTrue(uyku._koruma_gecer_mi(eski, iyi))

    def test_tarihsiz_satir_korunur(self) -> None:
        """Tekrar eden etiketlerden biri tarihsizse ya da gövdede son gün varsa hiçbiri taşınmaz."""
        kart = ortak.Kart("K", "- **Durum (2026-11-01):** eski\n- **Durum:** yeni, tarihsiz\n"
                               "- **Not (2026-11-02):** teslim 2027-01-01\n- **Not (2026-12-01):** güncel")
        yeni, ayiklanan, _ = uyku._kart_ayikla(kart)
        self.assertIn("yeni, tarihsiz", yeni.govde)
        self.assertIn("eski", yeni.govde)
        self.assertIn("güncel", yeni.govde)
        self.assertEqual(ayiklanan, ["- **Not (2026-11-02):** teslim 2027-01-01"])

if __name__ == "__main__":
    unittest.main()
