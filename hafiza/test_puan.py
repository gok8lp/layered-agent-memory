"""puan.py birim testleri."""
from __future__ import annotations

import importlib
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

_DIZIN = str(Path(__file__).resolve().parent)
if _DIZIN not in sys.path:
    sys.path.insert(0, _DIZIN)

import ortak
import puan


class TestPuan(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        kok = Path(self._tmp.name)
        self._eski_vault = os.environ.get("HAFIZA_VAULT")
        self._eski_durum = os.environ.get("HAFIZA_DURUM")
        os.environ["HAFIZA_VAULT"] = str(kok / "vault")
        os.environ["HAFIZA_DURUM"] = str(kok / "durum")
        importlib.reload(ortak)
        importlib.reload(puan)
        ortak.MEMORY.mkdir(parents=True, exist_ok=True)
        ortak.ARSIV.mkdir(parents=True, exist_ok=True)
        (ortak.VAULT / "receipts").mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        if self._eski_vault is None:
            os.environ.pop("HAFIZA_VAULT", None)
        else:
            os.environ["HAFIZA_VAULT"] = self._eski_vault
        if self._eski_durum is None:
            os.environ.pop("HAFIZA_DURUM", None)
        else:
            os.environ["HAFIZA_DURUM"] = self._eski_durum
        importlib.reload(ortak)
        importlib.reload(puan)
        self._tmp.cleanup()

    def test_yenilik_sirasi(self) -> None:
        bugun = date(2026, 12, 11)
        yeni = ortak.Kart("Yeni", "- 2026-12-10: güncel")
        eski = ortak.Kart("Eski", "- 2026-09-01: eski")
        tarihsiz = ortak.Kart("Tarihsiz", "- bilgi")
        self.assertGreater(puan.kart_puani(yeni, bugun, 0), puan.kart_puani(eski, bugun, 0))
        self.assertEqual(puan.kart_puani(tarihsiz, bugun, 0), 0.09)

    def test_sabit_kart_hep_secilir(self) -> None:
        bugun = date(2026, 12, 11)
        taze = ortak.Kart("Taze Proje", "- 2026-12-11: Açık: iş var")
        sabit = ortak.Kart("Eski Sabit [sabit]", "- 2020-01-01: not")
        pinned = ortak.Kart("Sabit İngilizce [pinned]", "- 2020-01-01: note")
        oncelik = ortak.Kart("Planlama: Hedefler", "- 2020-01-01: plan")

        with mock.patch.dict(os.environ, {"HAFIZA_SABIT": "Planlama, Kritik"}):
            self.assertGreater(puan.kart_puani(sabit, bugun, 0), 1.0)
            self.assertGreater(puan.kart_puani(pinned, bugun, 0), 1.0)
            self.assertGreater(puan.kart_puani(oncelik, bugun, 0), 1.0)
            butce = (len(sabit.metin()) + 1) + (len(pinned.metin()) + 1) + (len(oncelik.metin()) + 1)
            secilen, dusen = puan.sec([taze, sabit, pinned, oncelik], butce=butce, bugun=bugun)
            self.assertEqual(
                [k.baslik for k in secilen],
                ["Eski Sabit [sabit]", "Sabit İngilizce [pinned]", "Planlama: Hedefler"],
            )
            self.assertEqual([k.baslik for k, _ in dusen], ["Taze Proje"])

    def test_butce_asilmaz_ve_kaynak_sirasi_korunur(self) -> None:
        bugun = date(2026, 12, 11)
        k1 = ortak.Kart("Bir", "- 2024-01-01: " + "x" * 60)
        k2 = ortak.Kart("İki", "- 2026-12-11: Açık: hazır")
        k3 = ortak.Kart("Üç", "- 2026-10-01: " + "y" * 60)
        k4 = ortak.Kart("Dört [sabit]", "- 2026-12-01: sabit")

        butce = (len(k4.metin()) + 1) + (len(k2.metin()) + 1)
        secilen, dusen = puan.sec([k1, k2, k3, k4], butce=butce, bugun=bugun)
        self.assertLessEqual(sum(len(k.metin()) + 1 for k in secilen), butce)
        self.assertEqual([k.baslik for k in secilen], ["İki", "Dört [sabit]"])
        self.assertEqual({k.baslik for k, _ in dusen}, {"Bir", "Üç"})

    def test_kullanim_say_turkce_casefold_ve_gun_siniri(self) -> None:
        ortak.SESSIONS.write_text("İzci modülü ve izci testi.", encoding="utf-8")
        yeni_fis = ortak.VAULT / "receipts" / "yeni.md"
        yeni_fis.write_text("İZCi güncellendi.", encoding="utf-8")
        eski_fis = ortak.VAULT / "receipts" / "eski.md"
        eski_fis.write_text("izci çok eski.", encoding="utf-8")
        eski_ts = (ortak.simdi() - timedelta(days=40)).timestamp()
        os.utime(eski_fis, (eski_ts, eski_ts))

        sayim = puan.kullanim_say(["Örnek İzci (WASM)", "Bilinmeyen"], gun=30)
        self.assertEqual(sayim["Örnek İzci (WASM)"], 3)
        self.assertEqual(sayim["Bilinmeyen"], 0)

    def test_turkce_gun_ay_tarihi_yenilik_sayilir(self) -> None:
        """'25 Ara' gibi Türkçe gün-ay tarihi ISO tarih gibi yenilik sayılır (2026-12-19 Gazi EEM dersi)."""
        bugun = date(2026, 12, 19)
        tr = ortak.Kart("Gazi EEM", "- **25 Ara Cum:** 09:30 EE313 quiz")
        iso = ortak.Kart("Gazi EEM", "- **2026-12-25 Cum:** 09:30 EE313 quiz")
        self.assertEqual(puan.kart_puani(tr, bugun, 0), puan.kart_puani(iso, bugun, 0))
        eski = ortak.Kart("Eski", "- 2026-11-01: not")
        tarihsiz = ortak.Kart("Tarihsiz", "- bilgi")
        puanlar = {k.baslik: puan.kart_puani(k, bugun, 0) for k in (tr, eski, tarihsiz)}
        self.assertNotEqual(min(puanlar, key=puanlar.get), "Gazi EEM")
        # 180 günden eski çıkan gün-ay bir sonraki yıla aittir: 19 Ara'da "3 Oca" = 2027-01-03.
        self.assertEqual(puan.kart_puani(ortak.Kart("Y", "- 3 Oca sınav"), bugun, 0),
                         puan.kart_puani(ortak.Kart("Y", "- 2027-01-03 sınav"), bugun, 0))
        # Yakın geçmiş aynı yılda kalır: "1 Ara" = 2026-12-01.
        self.assertEqual(puan.kart_puani(ortak.Kart("Y", "- 1 Ara not"), bugun, 0),
                         puan.kart_puani(ortak.Kart("Y", "- 2026-12-01 not"), bugun, 0))


if __name__ == "__main__":
    unittest.main()



class AnahtarTesti(unittest.TestCase):
    """Rakamlı terim korunur, kısa genel sözcük geri plana düşer, sayım sözcük başından yapılır."""

    def test_rakamli_ve_uzun_onde(self) -> None:
        self.assertEqual(puan._anahtar_kelimeler("STM32 gömülü başlangıç"), ["stm32", "başlangıç"])
        self.assertNotIn("site", puan._anahtar_kelimeler("Site taramaları (gorkemayd.in, ornek.com)"))

    def test_sozcuk_basi_sayimi(self) -> None:
        self.assertEqual(puan._say("tarama taramaları yeniden-tarama aktarama", "tarama"), 3)
