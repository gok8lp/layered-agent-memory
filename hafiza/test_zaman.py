"""zaman, kaynak ve agirlik_veri modülleri için birim testleri."""
from __future__ import annotations

import contextlib
import importlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_HAFIZA_DIZIN = str(Path(__file__).resolve().parent)
if _HAFIZA_DIZIN not in sys.path:
    sys.path.insert(0, _HAFIZA_DIZIN)

import agirlik_veri
import kaynak
import ortak
import zaman


class ZamanTestleri(unittest.TestCase):
    """Zamansal bilgi grafiği, kaynak denetimi ve ağırlık verisi testleri."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        kok = Path(self._tmp.name)
        self.vault = kok / "vault"
        self.durum = kok / "durum"
        self.vault.mkdir()
        self.durum.mkdir()
        self._env = mock.patch.dict(
            os.environ,
            {"HAFIZA_VAULT": str(self.vault), "HAFIZA_DURUM": str(self.durum)},
        )
        self._env.start()
        self._modulleri_yukle()

    def tearDown(self) -> None:
        self._env.stop()
        self._modulleri_yukle()
        self._tmp.cleanup()

    def _modulleri_yukle(self) -> None:
        for modul in (ortak, zaman, kaynak, agirlik_veri):
            importlib.reload(modul)

    def _threads_yaz(self, icerik: str) -> Path:
        ortak.COMPANION.mkdir(parents=True, exist_ok=True)
        ortak.THREADS.write_text(icerik, encoding="utf-8")
        return ortak.THREADS

    def test_ekle_ve_gecersizlestirme(self) -> None:
        """Aynı konudaki yeni olgu eskiyi geçersizleştirir; aynı olgu idempotenttir."""
        o1 = zaman.ekle("Proje A", "İlk sürüm", "proje-a.md", "claude", "iddia", "2026-10-01")
        o2 = zaman.ekle("proje a", "İkinci sürüm", "proje-a.md", "claude", "dogrulandi", "2026-11-01")
        tum = zaman.yukle()
        self.assertEqual(len(tum), 2)
        self.assertEqual(tum[o1.id].bitis, "2026-11-01")
        self.assertEqual(tum[o1.id].neden, o2.id)
        self.assertIsNone(tum[o2.id].bitis)
        self.assertEqual([o.id for o in zaman.gecmis("PROJE A")], [o1.id, o2.id])

        tekrar = zaman.ekle("Proje A", "İkinci sürüm", "baska.md", "codex", baslangic="2026-12-01")
        self.assertEqual(tekrar.id, o2.id)
        self.assertEqual(len(zaman.yukle()), 2)

        o3 = zaman.ekle("Proje A", "Ek not", "proje-a.md", "claude", baslangic="2026-11-15", ust_uste=True)
        self.assertEqual([o.id for o in zaman.gecerli("Proje A", "2026-12-01")], [o2.id, o3.id])
        self.assertIn("iddia, doğrulanmadı [geçmiş: 2026-10-01 → 2026-11-01]", zaman.alinti(tum[o1.id]))
        self.assertIn("doğrulandı", zaman.alinti(tum[o2.id]))
        self.assertNotIn("[geçmiş:", zaman.alinti(tum[o2.id]))

    def test_zaman_yolculugu(self) -> None:
        """gecerli(tarih=...) geçmiş tarihteki geçerli olguları döndürür."""
        o1 = zaman.ekle("Sunucu", "Eski adres sunucu-v1.example", "sunucu.md", "claude", baslangic="2026-09-01")
        o2 = zaman.ekle("Sunucu", "Yeni adres sunucu-v2.example", "sunucu.md", "claude", "dogrulandi", "2026-10-15")
        self.assertEqual(zaman.gecerli("Sunucu", tarih="2026-08-31"), [])
        self.assertEqual([o.id for o in zaman.gecerli("Sunucu", tarih="2026-09-01")], [o1.id])
        self.assertEqual([o.id for o in zaman.gecerli("Sunucu", tarih="2026-10-14")], [o1.id])
        self.assertEqual([o.id for o in zaman.gecerli("Sunucu", tarih="2026-10-15")], [o2.id])
        self.assertEqual([o.id for o in zaman.gecerli("Sunucu", tarih="2026-12-11")], [o2.id])

    def test_kaynaksiz_ekleme_reddi(self) -> None:
        """Kaynak veya yazan boşsa ValueError fırlatılır ve dosya yazılmaz."""
        for kay, yazan in [("", "claude"), ("   ", "claude"), ("kaynak.md", ""), ("kaynak.md", "  ")]:
            with self.assertRaises(ValueError):
                zaman.ekle("Konu", "Bilgi", kay, yazan)
        self.assertFalse((self.vault / "knowledge" / "zaman-grafigi.jsonl").exists())

    def test_gizli_reddi(self) -> None:
        """Gizli kalıplarla eşleşen metinler eklenemez."""
        ornekler = [
            ("Konu", "parola=1234", "kaynak.md", "claude"),
            ("Konu", "şifre: hunter22x", "kaynak.md", "claude"),
            ("Konu", "Normal metin", "api_key=gizli", "claude"),
            ("Konu", "BEGIN RSA PRIVATE KEY", "kaynak.md", "claude"),
            ("token=abcd1234", "Normal metin", "kaynak.md", "claude"),
        ]
        for konu, metin, kay, yazan in ornekler:
            with self.assertRaises(ValueError):
                zaman.ekle(konu, metin, kay, yazan)
        self.assertFalse((self.vault / "knowledge" / "zaman-grafigi.jsonl").exists())

    def test_ara_aktif_onceligi_ve_bozuk_satir_atlama(self) -> None:
        """ara aktif olguları önce döndürür; yukle bozuk JSONL satırlarını atlar."""
        o1 = zaman.ekle("Şehir", "Ankara eski kayıt", "sehir.md", "claude", baslangic="2026-10-01")
        o2 = zaman.ekle("Şehir", "Ankara güncel kayıt", "sehir.md", "claude", baslangic="2026-12-01")
        depo = self.vault / "knowledge" / "zaman-grafigi.jsonl"
        with depo.open("a", encoding="utf-8") as f:
            f.write("{bozuk json\n" + '{"tur":"olgu","id":"eksik"}\n')
        self.assertEqual([o.id for o in zaman.ara("şehir ankara")], [o2.id, o1.id])

    def test_ice_aktar_idempotent_ve_eski_adim(self) -> None:
        """ice_aktar_threads idempotenttir ve (Eski adım: ...) parçasını geçersiz işaretler."""
        self._threads_yaz(
            "## Active Threads\n"
            "### Ağ Güvenliği\n"
            "- **Sonraki adım:** 2026-12-05 portu kapat. (Eski adım: 2026-11-10 duvarı incele)\n"
            "- **Durum (2026-12-06):** Denetim tamamlandı.\n"
            "- **Gizli:** 2026-12-06 token=gizli123\n"
        )
        self.assertEqual(zaman.ice_aktar_threads(), 3)
        self.assertEqual(zaman.ice_aktar_threads(), 0)

        adimlar = zaman.gecmis("Ağ Güvenliği/Sonraki adım")
        self.assertEqual(len(adimlar), 2)
        eski_adim, guncel_adim = adimlar[0], adimlar[1]
        self.assertEqual((eski_adim.baslangic, eski_adim.bitis, eski_adim.neden), ("2026-11-10", "2026-12-05", "eski adım"))
        self.assertEqual(guncel_adim.baslangic, "2026-12-05")
        self.assertIsNone(guncel_adim.bitis)
        self.assertEqual(guncel_adim.kaynak, "Companion/Threads.md")
        self.assertEqual(
            [o.id for o in zaman.gecerli("Ağ Güvenliği/Sonraki adım", tarih="2026-12-11")],
            [guncel_adim.id],
        )

    def test_ice_aktar_eski_tarihli_satir_yeni_olguyu_ezmez(self) -> None:
        """Daha eski tarihli Threads satırı mevcut daha yeni aktif olguyu geçersiz kılmaz."""
        yeni = zaman.ekle("Kasa/Durum", "Güncel durum", "elle.md", "claude", "dogrulandi", "2026-12-10")
        self._threads_yaz("## Active Threads\n### Kasa\n- **Durum (2026-11-05):** Eski durum.\n")
        self.assertEqual(zaman.ice_aktar_threads(), 1)

        self.assertIsNone(zaman.yukle()[yeni.id].bitis)
        self.assertEqual([o.id for o in zaman.gecerli("Kasa/Durum", tarih="2026-12-11")], [yeni.id])
        gecmis = zaman.gecmis("Kasa/Durum")
        self.assertEqual(len(gecmis), 2)
        eski = gecmis[0]
        self.assertEqual((eski.baslangic, eski.bitis, eski.neden), ("2026-11-05", "2026-12-10", yeni.id))
        self.assertEqual([o.id for o in zaman.gecerli("Kasa/Durum", tarih="2026-11-15")], [eski.id])

    def test_kaynak_denetle(self) -> None:
        """kaynak.denetle tarih veya kaynak eksik madde satırlarını raporlar."""
        dosya = self.vault / "knowledge" / "kararlar.md"
        dosya.parent.mkdir(parents=True, exist_ok=True)
        dosya.write_text(
            "# Kararlar\n"
            "- 2026-12-01 Wiki kaynak [[knowledge/dersler]]\n"
            "- 2026-12-02 Web kaynak https://ornek.example/test\n"
            "- 2026-12-03 Kod yol kaynak `notlar/deneme.md`\n"
            "- 2026-12-04 Kelime Kaynak: toplantı notu\n"
            "- 2026-12-05 Kaynağı eksik madde\n"
            "- Tarihi eksik madde [[knowledge/dersler]]\n"
            "- 2026-12-06 parola: hunter22x atlanır\n"
            "- 2026-12-07 Yolsuz kod parçası `degisken`\n",
            encoding="utf-8",
        )
        self.assertEqual([no for no, _ in kaynak.denetle("knowledge/kararlar.md")], [6, 7, 9])

        cikti = io.StringIO()
        with contextlib.redirect_stdout(cikti):
            kod = kaynak.main(["denetle", "knowledge/kararlar.md"])
        self.assertEqual(kod, 0)
        self.assertIn("Toplam 3 tarih veya kaynak eksiği.", cikti.getvalue())

    def test_agirlik_veri_yalniz_dogrulananlari_alir(self) -> None:
        """agirlik_veri.disa_aktar yalnız geçerli, doğrulanmış ve gizli içermeyen olguları yazar."""
        zaman.ekle("Model", "Eski doğrulanmış", "kaynak.md", "claude", "dogrulandi", "2026-10-01")
        guncel = zaman.ekle("Model", "Güncel doğrulanmış", "kaynak.md", "claude", "dogrulandi", "2026-11-01")
        zaman.ekle("Taslak", "Doğrulanmamış iddia", "kaynak.md", "claude", "iddia", "2026-11-05")
        zaman._olay_yaz({
            "tur": "olgu",
            "id": "gizli1234567",
            "konu": "Sır",
            "metin": "token: abc12345",
            "baslangic": "2026-11-10",
            "kaynak": "x.md",
            "yazan": "test",
            "dogrulama": "dogrulandi",
            "eklenme": "2026-11-10T10:00:00+03:00",
        })

        self.assertEqual(agirlik_veri.disa_aktar(), 1)
        hedef = self.durum / "agirlik-veri.jsonl"
        self.assertTrue(hedef.exists())
        self.assertFalse((self.vault / "agirlik-veri.jsonl").exists())

        satirlar = hedef.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(satirlar), 1)
        self.assertEqual(
            json.loads(satirlar[0]),
            {
                "messages": [
                    {"role": "user", "content": "Model hakkında güncel bilgi nedir?"},
                    {"role": "assistant", "content": zaman.alinti(guncel)},
                ]
            },
        )

    def test_varsayilan_yazan_env_ve_ajan(self) -> None:
        """HAFIZA_AJAN yoksa varsayılan yazan 'ajan', varsa env değeri kullanılır."""
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("HAFIZA_AJAN", None)
            self.assertEqual(zaman._varsayilan_yazan(), "ajan")
        with mock.patch.dict(os.environ, {"HAFIZA_AJAN": "ornek-ajan"}):
            self.assertEqual(zaman._varsayilan_yazan(), "ornek-ajan")


if __name__ == "__main__":
    unittest.main()
