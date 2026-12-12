"""sabah.py birim testleri."""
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
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

_DIZIN = str(Path(__file__).resolve().parent)
if _DIZIN not in sys.path:
    sys.path.insert(0, _DIZIN)

import bildir
import ders
import ortak
import sabah


class TestSabah(unittest.TestCase):
    """sabah.calistir rapor bölümleri, model sınırı, görev açma ve güvenlik testleri."""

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
        for modul in (ortak, bildir, ders, sabah):
            importlib.reload(modul)
        (self.vault / "knowledge").mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        self._home_patch.stop()
        self._env.stop()
        for modul in (ortak, bildir, ders, sabah):
            importlib.reload(modul)
        self._tmp.cleanup()

    def test_rapor_bolumleri_model_siniri_ve_push_yok(self) -> None:
        """Tüm 5 bölüm yazılır, model en çok 2 kez koşar, push komutu çağrılmaz, bildirim gider."""
        simdi_dt = ortak.simdi()
        taze_ts = (simdi_dt - timedelta(days=2)).isoformat()
        eski_ts = (simdi_dt - timedelta(days=30)).isoformat()

        (self.durum / "eval-son.json").write_text(
            json.dumps({"toplam_gecti": 48, "toplam": 50, "gerilemeler": ["eval-x"]}),
            encoding="utf-8",
        )
        (self.vault / "knowledge" / "uyku-raporu.md").write_text(
            "\n".join(f"Uyku satır {i}" for i in range(1, 13)) + "\n",
            encoding="utf-8",
        )

        cagrilar: list[tuple[list[str], dict[str, object]]] = []

        def sahte_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            cagrilar.append((cmd, kwargs))
            if cmd[:3] == ["gh", "repo", "list"]:
                return subprocess.CompletedProcess(
                    cmd, 0,
                    stdout=json.dumps([
                        {"name": "proje-a", "pushedAt": taze_ts},
                        {"name": "eski-depo", "pushedAt": eski_ts},
                    ]),
                    stderr="",
                )
            if cmd[:3] == ["gh", "run", "list"]:
                return subprocess.CompletedProcess(
                    cmd, 0,
                    stdout=json.dumps([
                        {"conclusion": "failure", "name": "CI", "headBranch": "main",
                         "url": "https://github.com/ornek-sahip/proje-a/actions/runs/101", "createdAt": taze_ts},
                        {"conclusion": "failure", "name": "Lint", "headBranch": "dev",
                         "url": "https://github.com/ornek-sahip/proje-a/actions/runs/102", "createdAt": taze_ts},
                        {"conclusion": "failure", "name": "Build", "headBranch": "feat",
                         "url": "https://github.com/ornek-sahip/proje-a/actions/runs/103", "createdAt": taze_ts},
                    ]),
                    stderr="",
                )
            if cmd[:3] == ["gh", "issue", "list"]:
                return subprocess.CompletedProcess(
                    cmd, 0,
                    stdout=json.dumps([{"number": 7, "title": "Açık hata", "url": "https://github.com/ornek-sahip/proje-a/issues/7"}]),
                    stderr="",
                )
            if cmd[:3] == ["gh", "run", "view"]:
                return subprocess.CompletedProcess(cmd, 0, stdout="AssertionError: test failed\n", stderr="")
            if cmd[0] == "sahte-model":
                return subprocess.CompletedProcess(cmd, 0, stdout="Teşhis: " + ("madde " * 300), stderr="")
            if cmd[0] == "sahte-gorev":
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="hata")
            raise AssertionError(f"Beklenmeyen komut: {cmd}")

        env_ozel = {
            "HAFIZA_GH_SAHIBI": "ornek-sahip",
            "HAFIZA_MODEL_KOMUT": "sahte-model --prompt",
            "HAFIZA_GOREV_KOMUT": "sahte-gorev --baslik",
        }
        sahte_gozlem = SimpleNamespace(rapor=lambda gun=1: "# Gözlem\n- claude: 10 çağrı")
        with mock.patch.dict(os.environ, env_ozel), mock.patch.object(
            subprocess, "run", side_effect=sahte_run
        ), mock.patch.object(sabah, "gozlem", sahte_gozlem), mock.patch.object(
            bildir, "telefon", return_value=True
        ) as m_tel:
            rapor = sabah.calistir(model=True)

        ozet_yolu = self.vault / "knowledge" / "sabah-ozeti.md"
        self.assertTrue(ozet_yolu.is_file())
        self.assertEqual(ozet_yolu.read_text(encoding="utf-8"), rapor)

        self.assertIn("1. GitHub", rapor)
        self.assertIn("2. Eval durumu", rapor)
        self.assertIn("eval-x", rapor)
        self.assertIn("Uyku satır 8", rapor)
        self.assertNotIn("Uyku satır 9", rapor)
        self.assertIn("Bekleyen ders adayı: 0", rapor)
        self.assertIn("claude: 10 çağrı", rapor)
        self.assertIn("görev açılamadı", rapor)
        self.assertNotIn("eski-depo", rapor)

        teshis_satirlari = [s for s in rapor.splitlines() if s.strip().startswith("> Teşhis:")]
        self.assertEqual(len(teshis_satirlari), 2)
        for ts in teshis_satirlari:
            self.assertLessEqual(len(ts), 1220)

        model_cagrilari = [(cmd, kw) for cmd, kw in cagrilar if cmd[0] == "sahte-model"]
        self.assertEqual(len(model_cagrilari), 2)
        for _, kw in model_cagrilari:
            self.assertEqual(kw.get("cwd"), ortak.DURUM)
            self.assertEqual(kw.get("stdin"), subprocess.DEVNULL)

        for cmd, _ in cagrilar:
            self.assertNotIn("push", cmd)
            self.assertNotIn("pr", cmd)
            self.assertFalse(len(cmd) >= 3 and cmd[:2] == ["gh", "issue"] and cmd[2] in ("comment", "create", "edit"))

        m_tel.assert_called_once_with("Sabah özeti", "3 CI hatası, 1 issue, 0 ders adayı")

        # İkinci çalıştırmada görülen URL'ler için tekrar görev açma çağrılmamalı; --modelsiz model çağırmaz
        cagrilar.clear()
        with mock.patch.dict(os.environ, env_ozel), mock.patch.object(
            subprocess, "run", side_effect=sahte_run
        ), mock.patch.object(sabah, "gozlem", None), mock.patch.object(
            bildir, "telefon", return_value=True
        ), contextlib.redirect_stdout(io.StringIO()):
            kod = sabah.main(["--modelsiz"])
        self.assertEqual(kod, 0)
        self.assertEqual([c for c, _ in cagrilar if c[0] == "sahte-model"], [])
        self.assertEqual([c for c, _ in cagrilar if c[0] == "sahte-gorev"], [])
        self.assertIn("gozlem` modülü henüz yok", ozet_yolu.read_text(encoding="utf-8"))

    def test_env_olmadan_gh_api_ve_gorev_onerisi(self) -> None:
        """Env yoksa sahip gh api ile alınır, model atlanır ve 'yeni görev önerisi' yazılır."""
        taze_ts = (ortak.simdi() - timedelta(days=1)).isoformat()

        def sahte_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            if cmd[:3] == ["gh", "api", "user"]:
                return subprocess.CompletedProcess(cmd, 0, stdout="otomatik-kullanici\n", stderr="")
            if cmd[:3] == ["gh", "repo", "list"]:
                self.assertEqual(cmd[3], "otomatik-kullanici")
                return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps([{"name": "depo-x", "pushedAt": taze_ts}]), stderr="")
            if cmd[:3] == ["gh", "run", "list"]:
                return subprocess.CompletedProcess(
                    cmd, 0,
                    stdout=json.dumps([{
                        "conclusion": "failure", "name": "Test", "headBranch": "main",
                        "url": "https://github.com/otomatik-kullanici/depo-x/actions/runs/55", "createdAt": taze_ts,
                    }]),
                    stderr="",
                )
            if cmd[:3] == ["gh", "issue", "list"]:
                return subprocess.CompletedProcess(cmd, 0, stdout="[]", stderr="")
            raise AssertionError(f"Beklenmeyen komut: {cmd}")

        with mock.patch.dict(os.environ, {}, clear=False), mock.patch.object(
            subprocess, "run", side_effect=sahte_run
        ), mock.patch.object(sabah, "gozlem", None), mock.patch.object(bildir, "telefon", return_value=True):
            for anahtar in ("HAFIZA_GH_SAHIBI", "HAFIZA_MODEL_KOMUT", "HAFIZA_GOREV_KOMUT"):
                os.environ.pop(anahtar, None)
            rapor = sabah.calistir(model=True)

        self.assertIn("yeni görev önerisi", rapor)
        self.assertNotIn("> Teşhis:", rapor)


if __name__ == "__main__":
    unittest.main()


class TestGhYenidenDeneme(unittest.TestCase):
    """gh ilk iki denemede düşerse üçüncüde veri alınır; hepsi düşerse gerçek hata rapora girer."""

    def test_ucuncu_denemede_basarir(self) -> None:
        import sabah as s
        cevaplar = [None, None, [], [], []]
        with mock.patch.object(s, "_github_sahibi", return_value="ornek"), mock.patch.object(s, "BEKLEME_SN", 0), mock.patch.object(s, "_komut_json", side_effect=lambda *a, **k: cevaplar.pop(0) if cevaplar else []):
            satirlar, _, _ = s._github_bolumu(model=False)
        self.assertNotIn("alınamadı", "\n".join(satirlar))

    def test_hepsi_duserse_hata_yazilir(self) -> None:
        import sabah as s
        with mock.patch.object(s, "_github_sahibi", return_value="ornek"), mock.patch.object(s, "BEKLEME_SN", 0), mock.patch.object(s, "_komut_json", return_value=None), \
                mock.patch.object(s, "SON_HATA", "error connecting to api.github.com"):
            satirlar, _, _ = s._github_bolumu(model=False)
        self.assertIn("api.github.com", "\n".join(satirlar))
