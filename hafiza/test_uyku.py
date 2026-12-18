"""uyku.py birim testleri."""
from __future__ import annotations

import contextlib
import importlib
import io
import json
import os
import re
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
                "HAFIZA_SABIT": "Koçluk",
                "HAFIZA_MODEL_KOMUT": "model-cli -p",
            },
        )
        self._env.start()
        self._home_patch = mock.patch.object(Path, "home", return_value=self.fake_home)
        self._home_patch.start()
        self._modulleri_yukle()
        ortak.MEMORY.mkdir(parents=True, exist_ok=True)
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
        ortak.TOPICS.write_text(icerik, encoding="utf-8")

    def _bugun(self) -> str:
        return ortak.simdi().date().isoformat()

    @staticmethod
    def _kart(baslik: str, govde: str) -> str:
        return f"### {baslik}\n{govde}\n"

    @staticmethod
    def _threads(*kartlar: str, sonsoz: str = "") -> str:
        govde = "\n".join(kartlar)
        return "# Topics\n\n## Active Topics\n" + govde + ("\n" + sonsoz if sonsoz else "")

    def _oku(self) -> str:
        return ortak.TOPICS.read_text(encoding="utf-8")

    def _arsiv(self) -> str:
        yol = ortak.ARSIV / "Topics-uyku.md"
        return yol.read_text(encoding="utf-8") if yol.exists() else ""

    def _aktif(self) -> list[str]:
        return [k.baslik for k in ortak.kartlari_ayir(self._oku())[1]]

    def _sinir_ayarla(self, threads_siniri: int) -> None:
        self.sinir_dosyasi.write_text(json.dumps({"Topics.md": threads_siniri}), encoding="utf-8")

    def test_eski_adim_ve_onceki_arsive_gider(self) -> None:
        """(Eski adım: ...) ve Önceki: ... Topics'ten çıkar ve Topics-uyku.md'ye yazılır."""
        self._threads_yaz(
            "# Topics\n\n## Active Topics\n"
            "### Ağ Bakımı\n"
            "- **Sonraki adım:** 2026-12-10 portu kapat. (Eski adım: 2026-11-05 duvarı incele)\n"
            "- **Durum (2026-12-10):** Aktif. Önceki: 2026-10-01 eski kurulum.\n"
        )
        sonuc = uyku.calistir(kuru=False, model=None, hedef=len(self._oku()) - 1)
        self.assertEqual(sonuc["tasinan_satir"], 2)
        self.assertLess(sonuc["sonra"], sonuc["once"])

        guncel = ortak.TOPICS.read_text(encoding="utf-8")
        self.assertNotIn("Eski adım:", guncel)
        self.assertNotIn("Önceki:", guncel)
        self.assertIn("2026-12-10 portu kapat.", guncel)

        arsiv = (ortak.ARSIV / "Topics-uyku.md").read_text(encoding="utf-8")
        self.assertIn("(Eski adım: 2026-11-05 duvarı incele)", arsiv)
        self.assertIn("Önceki: 2026-10-01 eski kurulum.", arsiv)
        self.assertTrue((self.vault / "knowledge" / "uyku-raporu.md").is_file())
        self.assertTrue(list((self.durum / "yedek").glob("Topics-*.md")))

    def test_tekrar_eden_durumda_en_yeni_kalir(self) -> None:
        """Aynı kalın alan etiketinde yalnız en yeni tarihli satır Topics'te kalır."""
        self._threads_yaz(
            "# Topics\n\n## Active Topics\n"
            "### Sunucu\n"
            "- **Durum (2026-10-01):** Eski durum.\n"
            "- **Durum (2026-12-09):** Güncel durum.\n"
            "- **Durum (2026-11-15):** Orta durum.\n"
        )
        sonuc = uyku.calistir(kuru=False, model=None, hedef=len(self._oku()) - 1)
        self.assertEqual(sonuc["tasinan_satir"], 2)

        guncel = ortak.TOPICS.read_text(encoding="utf-8")
        self.assertIn("2026-12-09", guncel)
        self.assertNotIn("Eski durum.", guncel)
        self.assertNotIn("Orta durum.", guncel)

        arsiv = (ortak.ARSIV / "Topics-uyku.md").read_text(encoding="utf-8")
        self.assertIn("Eski durum.", arsiv)
        self.assertIn("Orta durum.", arsiv)

    def test_dusuk_puanli_kart_uyur_sabit_kalir(self) -> None:
        """Bütçe aşımında en düşük puanlı, sabit olmayan kart arşive uyur; sabit kart kalır."""
        self._threads_yaz(
            "# Topics\n\n## Active Topics\n"
            "### Planlama: 2 günlük plan\n"
            "- 2025-01-01 sabit içerik burada kalmalı.\n"
            "### Güncel Proje\n"
            "- **Açık:** 2026-12-11 bugünkü iş devam ediyor.\n"
            "### Çok Eski Konu\n"
            "- 2023-01-01 uzun zamandır dokunulmayan eski not.\n"
        )
        with mock.patch.dict(os.environ, {"HAFIZA_SABIT": "Planlama"}):
            sonuc = uyku.calistir(kuru=False, model=None, hedef=len(self._oku()) - 1)
        self.assertEqual(sonuc["uyuyan_kart"], 1)
        self.assertEqual(self._aktif(), ["Planlama: 2 günlük plan", "Güncel Proje"])

        arsiv = (ortak.ARSIV / "Topics-uyku.md").read_text(encoding="utf-8")
        self.assertIn("uyudu (puan", arsiv)
        self.assertIn("Çok Eski Konu", arsiv)

    def test_kuru_modda_dosya_degismez(self) -> None:
        """kuru=True hiçbir vault veya durum dosyası oluşturmaz/değiştirmez."""
        ham = (
            "# Topics\n\n## Active Topics\n"
            "### Deneme\n"
            "- **Sonraki adım:** 2026-12-10 bitir. (Eski adım: 2026-11-01 başla)\n"
        )
        self._threads_yaz(ham)
        sonuc = uyku.calistir(kuru=True, model=None, hedef=len(ham) - 1)
        self.assertEqual(sonuc["tasinan_satir"], 1)
        self.assertEqual(ortak.TOPICS.read_text(encoding="utf-8"), ham)
        self.assertFalse((ortak.ARSIV / "Topics-uyku.md").exists())
        self.assertFalse((self.vault / "knowledge" / "uyku-raporu.md").exists())
        self.assertFalse((self.vault / "knowledge" / "zaman-grafigi.jsonl").exists())
        self.assertFalse((self.durum / "yedek").exists())

        cikti = io.StringIO()
        with contextlib.redirect_stdout(cikti):
            kod = uyku.main(["--kuru"])
        self.assertEqual(kod, 0)
        self.assertIn("[kuru]", cikti.getvalue())

    def test_model_korumasi_tarih_dusuren_reddedilir(self) -> None:
        """Model çıktısı tarih düşürürse reddedilir; tüm korumaları sağlayan kısaltma kabul edilir."""
        uzun_metin = (
            "- **Durum (2026-12-05):** [[bilgi/sunucu]] bağlantısı ve "
            "https://ornek.example/api adresi ile `servis_kontrol` betiği çalışıyor. "
            + ("ek detay " * 140)
        )
        # Model reddedince bütçe garantisi küçük eski kartı uyutur; büyük kart yerinde kalır.
        kucuk = "### Küçük Eski\n- 2023-01-01 " + "k" * 150 + "\n"
        ham = f"# Topics\n\n## Active Topics\n### Büyük Kart\n{uzun_metin}\n{kucuk}"
        self._threads_yaz(ham)
        hedef = len(ham) - 1

        tarihsiz_cikti = (
            "- **Durum:** [[bilgi/sunucu]] https://ornek.example/api `servis_kontrol` kısa."
        )
        with mock.patch.dict(os.environ, {"HAFIZA_MODEL_KOMUT": "sahte-model --prompt"}), mock.patch.object(
            subprocess,
            "run",
            return_value=subprocess.CompletedProcess(["sahte-model"], 0, stdout=tarihsiz_cikti, stderr=""),
        ):
            sonuc_ret = uyku.calistir(kuru=False, model="evet", hedef=hedef)

        self.assertEqual(sonuc_ret["model_ret"], 1)
        self.assertEqual(sonuc_ret["model_kabul"], 0)
        self.assertIn("ek detay", ortak.TOPICS.read_text(encoding="utf-8"))
        self._threads_yaz(ham)

        gecerli_cikti = (
            "- **Durum (2026-12-05):** [[bilgi/sunucu]] https://ornek.example/api `servis_kontrol` özet."
        )
        with mock.patch.dict(os.environ, {"HAFIZA_MODEL_KOMUT": "sahte-model --prompt"}), mock.patch.object(
            subprocess,
            "run",
            return_value=subprocess.CompletedProcess(["sahte-model"], 0, stdout=gecerli_cikti, stderr=""),
        ):
            sonuc_kabul = uyku.calistir(kuru=False, model="evet", hedef=hedef)

        self.assertEqual(sonuc_kabul["model_kabul"], 1)
        self.assertEqual(sonuc_kabul["model_ret"], 0)
        self.assertNotIn("ek detay", ortak.TOPICS.read_text(encoding="utf-8"))
        self.assertIn("uyku-model", (ortak.ARSIV / "Topics-uyku.md").read_text(encoding="utf-8"))

    def test_model_komut_yoksa_atlanir(self) -> None:
        """HAFIZA_MODEL_KOMUT env yoksa --model verilse bile model adımı atlanır."""
        uzun_metin = "- **Durum (2026-12-05):** " + ("ek detay " * 200)
        self._threads_yaz(f"# Topics\n\n## Active Topics\n### Uzun Kart\n{uzun_metin}\n")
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
        self._threads_yaz("# Topics\n\n## Active Topics\n### Test\n- 2026-12-11 not\n")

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

    # --- 2026-12-19 hakem tasarımı: bütçe garantili sayfalama, önce arşiv, note-edit + SHA ---

    def _sekiz_taze(self) -> str:
        b = self._bugun()
        return self._threads(*(self._kart(f"Konu {i}", f"- **Durum ({b}):** iş {i} " + "x" * 120)
                               for i in range(8)))

    def _eski_ve_taze(self) -> str:
        b = self._bugun()
        return self._threads(
            self._kart("Eski Konu", "- 2023-01-01 eski " + "e" * 300),
            self._kart("Taze Konu", f"- **Açık:** {b} sürüyor"),
        )

    def test_taze_kartlarla_butce_asiminda_hedefe_iner(self) -> None:
        ham = self._sekiz_taze()
        self._threads_yaz(ham)
        hedef = len(ham) // 2
        sonuc = uyku.calistir(kuru=False, model=None, hedef=hedef)
        self.assertLessEqual(len(self._oku()), hedef)
        self.assertEqual(sonuc["sonra"], len(self._oku()))
        self.assertGreaterEqual(sonuc["uyuyan_kart"], 1)
        self.assertEqual(sonuc["asim"], 0)

    def test_hedef_altinda_hicbir_sey_yazilmaz(self) -> None:
        ham = self._threads(self._kart("Konu", "- **Sonraki adım:** 2026-12-10 bitir. (Eski adım: 2026-11-01 başla)"))
        self._threads_yaz(ham)
        sonuc = uyku.calistir(kuru=False, model=None, hedef=len(ham) + 100)
        self.assertEqual(ortak.TOPICS.read_bytes(), ham.encode("utf-8"))
        self.assertEqual(sonuc["tasinan_satir"], 0)
        self.assertFalse((ortak.ARSIV / "Topics-uyku.md").exists())
        self.assertFalse((self.durum / "yedek").exists())

    def test_ikinci_kosu_idempotent(self) -> None:
        ham = self._sekiz_taze()
        self._threads_yaz(ham)
        hedef = len(ham) // 2
        uyku.calistir(kuru=False, model=None, hedef=hedef)
        sha1, arsiv1 = ortak.sha(self._oku()), self._arsiv()
        sonuc = uyku.calistir(kuru=False, model=None, hedef=hedef)
        self.assertEqual((sonuc["tasinan_satir"], sonuc["uyuyan_kart"]), (0, 0))
        self.assertEqual(ortak.sha(self._oku()), sha1)
        self.assertEqual(self._arsiv(), arsiv1)

    def test_sabit_kart_hicbir_asamada_tasinmaz(self) -> None:
        b = self._bugun()
        kocluk = self._kart("Koçluk: 2 günlük plan", "- 2020-01-01 plan " + "k" * 500)
        sabit = self._kart("Eski Kural [sabit]", "- 2020-01-01 kural " + "s" * 500)
        ham = self._threads(kocluk, sabit, self._kart("Uzun Konu", f"- {b} güncel " + "u" * 500),
                            self._kart("Eski Konu", "- 2023-01-01 eski " + "e" * 300))
        self._threads_yaz(ham)
        istemler: list[str] = []

        def sahte_run(komut, **_kw):
            istemler.append(" ".join(komut))
            return subprocess.CompletedProcess(komut, 1, stdout="", stderr="")

        with mock.patch.object(subprocess, "run", side_effect=sahte_run):
            sonuc = uyku.calistir(kuru=False, model="evet", hedef=100)
        guncel = self._oku()
        self.assertIn(kocluk, guncel)
        self.assertIn(sabit, guncel)
        self.assertGreaterEqual(len(istemler), 1)
        for istem in istemler:
            self.assertNotIn("Koçluk", istem)
            self.assertNotIn("[sabit]", istem)
        self.assertEqual(self._aktif(), ["Koçluk: 2 günlük plan", "Eski Kural [sabit]"])
        self.assertEqual(sonuc["asim"], 1)

    def test_yalniz_sabit_kalinca_asim_raporlanir(self) -> None:
        ham = self._threads(self._kart("Koçluk: plan", "- 2020-01-01 " + "k" * 300),
                            self._kart("Kural [sabit]", "- 2020-01-01 " + "s" * 300))
        self._threads_yaz(ham)
        sonuc = uyku.calistir(kuru=False, model=None, hedef=100)
        self.assertEqual(sonuc["asim"], 1)
        self.assertEqual(sonuc["uyuyan_kart"], 0)
        self.assertEqual(self._oku(), ham)
        rapor = (self.vault / "knowledge" / "uyku-raporu.md").read_text(encoding="utf-8")
        self.assertIn("- Aşım: 1", rapor)

    def test_kayipsiz_satir_korunumu(self) -> None:
        b = self._bugun()
        eski_izler = "".join(f"- uyudu 2026-12-0{i}: Eski iz {i}\n" for i in range(1, 5))
        ham = self._threads(
            self._kart("Koçluk: plan", "- 2020-01-01 sabit"),
            self._kart("Sunucu", "- **Durum (2026-10-01):** eski durum\n- **Durum (2026-12-09):** güncel durum"),
            self._kart("Gizli", "- 2023-01-01 token=abcd1234 satırı"),
            self._kart("Çok Eski", "- 2023-02-01 " + "e" * 200),
            self._kart("Orta", "- 2026-09-01 " + "o" * 200),
            self._kart("Taze", f"- **Açık:** {b} " + "t" * 200),
            sonsoz="## Closed Topics\n" + eski_izler + "Arşivlenen metin: `Arşiv/Threads-2026-12.md`\n",
        )
        self._threads_yaz(ham)
        uyku.calistir(kuru=False, model=None, hedef=len(ham) // 2)
        birlesik = self._oku() + "\n" + self._arsiv()
        for satir in ham.splitlines():
            if satir.strip():
                self.assertIn(satir, birlesik)

    def test_gizli_satir_ne_silinir_ne_arsivlenir(self) -> None:
        # Kural aşaması: eski tarihli yinelenen etiket ve "Önceki:" parçası sır taşıyor.
        ham = self._threads(self._kart(
            "Ağ", "- **Durum (2026-10-01):** eski token=abcd1234\n- **Durum (2026-12-09):** güncel\n"
                  "- **Not (2026-12-01):** iş. Önceki: parola: gizli1234 eski."))
        self._threads_yaz(ham)
        uyku.calistir(kuru=False, model=None, hedef=len(ham) - 1)
        self.assertIn("token=abcd1234", self._oku())
        self.assertIn("parola: gizli1234", self._oku())
        self.assertNotIn("abcd1234", self._arsiv())
        self.assertNotIn("gizli1234", self._arsiv())

        # Kart sayfalama: en düşük puanlı kart sır taşıyor; o kalır, başkası uyur.
        b = self._bugun()
        ham = self._threads(self._kart("Gizli Kart", "- 2023-01-01 api_key=abcd1234efgh"),
                            self._kart("Taze", f"- {b} " + "t" * 200))
        self._threads_yaz(ham)
        sonuc = uyku.calistir(kuru=False, model=None, hedef=len(ham) - 1)
        self.assertIn("api_key=abcd1234efgh", self._oku())
        self.assertNotIn("abcd1234efgh", self._arsiv())
        self.assertEqual(sonuc["gizli_kalan"], 1)
        self.assertEqual(self._aktif(), ["Gizli Kart"])

    def test_arsiv_once_yazilir(self) -> None:
        ham = self._eski_ve_taze()
        self._threads_yaz(ham)
        with mock.patch.object(uyku, "_konular_yaz", side_effect=OSError("disk dolu")):
            with self.assertRaises(OSError):
                uyku.calistir(kuru=False, model=None, hedef=len(ham) - 1)
        self.assertEqual(self._oku(), ham)
        self.assertIn("2023-01-01 eski", self._arsiv())

    def _cakisma_kur(self, ek: str):
        """İlk yedeklemede (okuma ile yazma arasında) başka bir oturum Threads'e kart ekler."""
        gercek = ortak.yedekle
        durum = {"ilk": True}

        def yan(yol):
            sonuc = gercek(yol)
            if durum["ilk"]:
                durum["ilk"] = False
                ortak.TOPICS.write_text(self._oku() + ek, encoding="utf-8")
            return sonuc

        return mock.patch.object(ortak, "yedekle", side_effect=yan)

    def test_cakismada_yeniden_planlar_ve_ezmez(self) -> None:
        ham = self._eski_ve_taze()
        self._threads_yaz(ham)
        ek = f"\n### Dış Müdahale\n- **Açık:** {self._bugun()} yeni\n"
        with self._cakisma_kur(ek), mock.patch("time.sleep"):
            sonuc = uyku.calistir(kuru=False, model=None, hedef=len(ham) - 1)
        self.assertIn("Dış Müdahale", self._aktif())
        self.assertNotIn("Eski Konu", self._aktif())
        self.assertEqual(sonuc["deneme"], 2)
        self.assertEqual(sonuc["cakisma"], 0)

    def test_yeniden_denemede_arsiv_yinelenmez(self) -> None:
        ham = self._eski_ve_taze()
        self._threads_yaz(ham)
        ek = f"\n### Dış Müdahale\n- **Açık:** {self._bugun()} yeni\n"
        with self._cakisma_kur(ek), mock.patch("time.sleep"):
            uyku.calistir(kuru=False, model=None, hedef=len(ham) - 1)
        kimlikler = re.findall(r"<!-- hafiza-uyku:([0-9a-f]{16}) -->", self._arsiv())
        self.assertGreaterEqual(len(kimlikler), 1)
        self.assertEqual(len(kimlikler), len(set(kimlikler)))
        self.assertEqual(self._arsiv().count("2023-01-01 eski"), 1)

    def test_uc_cakismada_vazgecer_kod_0(self) -> None:
        ham = self._eski_ve_taze()
        self._threads_yaz(ham)
        with mock.patch.object(uyku, "_konular_yaz", return_value="cakisma") as sahte, mock.patch("time.sleep"):
            sonuc = uyku.calistir(kuru=False, model=None, hedef=len(ham) - 1)
            self.assertEqual(sonuc["cakisma"], 1)
            self.assertEqual(sahte.call_count, 3)
            cikti = io.StringIO()
            with mock.patch.dict(os.environ, {"HAFIZA_THREADS_HEDEF": str(len(ham) - 1)}), \
                    contextlib.redirect_stdout(cikti):
                kod = uyku.main([])
        self.assertEqual(kod, 0)
        self.assertIn("çakışma", cikti.getvalue())
        self.assertEqual(self._oku(), ham)

    def _note_edit_kur(self) -> tuple[str, str]:
        (self.vault / "beyin.py").write_text("# sahte\n", encoding="utf-8")
        ham = self._eski_ve_taze()
        self._threads_yaz(ham)
        return ham, ham.replace("sürüyor", "bitti")

    def test_iz_satiri_ve_hafiza_ac(self) -> None:
        ham = self._eski_ve_taze()
        self._threads_yaz(ham)
        uyku.calistir(kuru=False, model=None, hedef=len(ham) - 1)
        sonsoz = ortak.kartlari_ayir(self._oku())[2]
        self.assertIn("## Closed Topics", sonsoz)
        self.assertIn(f"- uyudu {self._bugun()}: Eski Konu", sonsoz)
        self.assertIn("2023-01-01 eski", acilis.ac("Eski Konu"))

    def test_iz_en_fazla_bes_eskisi_arsive(self) -> None:
        adlar = ["Konu A", "Konu B", "Konu C", "Konu D", "Konu E", "Konu F", "Konu G"]
        ham = self._threads(self._kart("Koçluk: plan", "- 2020-01-01 sabit"),
                            *(self._kart(ad, f"- 2023-01-0{i + 1} eski {ad}") for i, ad in enumerate(adlar)))
        self._threads_yaz(ham)
        sonuc = uyku.calistir(kuru=False, model=None, hedef=50)
        self.assertEqual(sonuc["uyuyan_kart"], 7)
        sonsoz = ortak.kartlari_ayir(self._oku())[2]
        izler = [s for s in sonsoz.splitlines() if s.startswith("- uyudu ")]
        self.assertEqual(len(izler), 5)
        b = self._bugun()
        for ad in adlar[:2]:
            self.assertNotIn(ad, sonsoz)
            self.assertIn(f"- uyudu {b}: {ad}", self._arsiv())
        for ad in adlar[2:]:
            self.assertIn(f"- uyudu {b}: {ad}", sonsoz)

    def test_model_yalniz_asimda_ve_ilk_denemede(self) -> None:
        b = self._bugun()
        cagrilar: list[list[str]] = []

        def sahte_run(komut, **_kw):
            cagrilar.append(komut)
            return subprocess.CompletedProcess(komut, 1, stdout="", stderr="")

        ham = self._threads(self._kart("Uzun", f"- {b} " + "u" * 500))
        self._threads_yaz(ham)
        with mock.patch.object(subprocess, "run", side_effect=sahte_run):
            uyku.calistir(kuru=False, model="evet", hedef=len(ham) + 100)
        self.assertEqual(cagrilar, [])

        ham = self._threads(*(self._kart(f"Uzun {n}", f"- **Açık:** {b} " + "u" * n) for n in (500, 600, 700)),
                            self._kart("Eski", "- 2023-01-01 " + "e" * 450))
        self._threads_yaz(ham)
        with self._cakisma_kur(f"\n### Ek\n- **Açık:** {b} ek\n"), mock.patch("time.sleep"), \
                mock.patch.object(subprocess, "run", side_effect=sahte_run):
            sonuc = uyku.calistir(kuru=False, model="evet", hedef=len(ham) - 1)
        self.assertEqual(sonuc["deneme"], 2)
        self.assertEqual(len(cagrilar), 2)
        self.assertTrue(all(k[0] == "model-cli" for k in cagrilar))

    def test_modelsiz_yol_hedefi_garanti_eder(self) -> None:
        ham = self._sekiz_taze()
        self._threads_yaz(ham)
        bos = Path(self._tmp.name) / "bos-path"
        bos.mkdir()
        with mock.patch.dict(os.environ, {"PATH": str(bos)}):
            sonuc = uyku.calistir(kuru=False, model="evet", hedef=len(ham) // 2)
        self.assertLessEqual(len(self._oku()), len(ham) // 2)
        self.assertEqual(sonuc["model_kabul"], 0)


if __name__ == "__main__":
    unittest.main()
