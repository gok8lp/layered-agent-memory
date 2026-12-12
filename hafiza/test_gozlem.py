"""gozlem.py birim testleri."""
from __future__ import annotations

import contextlib
import importlib
import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

_DIZIN = str(Path(__file__).resolve().parent)
if _DIZIN not in sys.path:
    sys.path.insert(0, _DIZIN)

import gozlem
import ortak


class TestGozlem(unittest.TestCase):
    """gozlem.tara, artımlı tarama, is_error eşlemesi ve rapor testleri."""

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
        importlib.reload(ortak)
        importlib.reload(gozlem)
        self.simdi = ortak.simdi()

    def tearDown(self) -> None:
        self._home_patch.stop()
        self._env.stop()
        importlib.reload(ortak)
        importlib.reload(gozlem)
        self._tmp.cleanup()

    def _jsonl_yaz(self, yol: Path, satirlar: list[object]) -> Path:
        yol.parent.mkdir(parents=True, exist_ok=True)
        metin = "\n".join(s if isinstance(s, str) else json.dumps(s) for s in satirlar) + "\n"
        yol.write_text(metin, encoding="utf-8")
        return yol

    def _claude_satir(
        self, msg_id: str, ts: str, session_id: str = "sess-1", model: str = "claude-sonnet-4-6",
        girdi: int = 100, cikti: int = 40, content: list[dict] | None = None,
    ) -> dict:
        return {
            "type": "assistant",
            "sessionId": session_id,
            "timestamp": ts,
            "message": {
                "id": msg_id,
                "model": model,
                "usage": {
                    "input_tokens": girdi,
                    "output_tokens": cikti,
                    "cache_read_input_tokens": 20,
                    "cache_creation_input_tokens": 10,
                },
                "content": content or [],
            },
        }

    def test_uc_kaynak_ve_artimli_tarama(self) -> None:
        """Üç kaynak taranır; bozuk satır çökertmez; ikinci tarama 0 döndürür."""
        ts = self.simdi.isoformat()
        self._jsonl_yaz(
            self.fake_home / ".claude/projects/proje/sess-1.jsonl",
            [
                self._claude_satir(
                    "msg-1", ts,
                    content=[
                        {"type": "tool_use", "id": "tu-1", "name": "Read"},
                        {"type": "tool_use", "id": "tu-2", "name": "Skill", "input": {"skill": "kod-inceleme"}},
                    ],
                ),
                "{bozuk json satiri",
                {"type": "cost-state", "sessionId": "sess-1", "totalCostUSD": 0.1234},
            ],
        )
        self._jsonl_yaz(
            self.fake_home / ".claude-ekip/projects/p2/sess-2.jsonl",
            [self._claude_satir("msg-c1", ts, session_id="sess-2", model="claude-opus-4-6", girdi=50, cikti=10)],
        )
        self._jsonl_yaz(
            self.fake_home / ".gemini/antigravity-cli/brain/agy-1/.system_generated/logs/transcript.jsonl",
            [
                {"type": "PLANNER_RESPONSE", "model": "gemini-4-hydrogen", "input_tokens": 200,
                 "output_tokens": 60, "cache_read_tokens": 30, "created_at": ts, "step_index": 1},
                {"type": "TOOL_CALL", "status": "ERROR", "created_at": ts, "step_index": 2},
            ],
        )
        self._jsonl_yaz(
            self.fake_home / ".codex/sessions/2026/12/rollout-1.jsonl",
            [
                {"timestamp": ts, "payload": {"type": "turn_context", "model": "gpt-5-codex"}},
                {"timestamp": ts, "payload": {"type": "token_count", "info": {
                    "last_token_usage": {"input_tokens": 300, "output_tokens": 80, "cached_input_tokens": 50},
                }}},
            ],
        )

        with mock.patch.dict(os.environ, {"HAFIZA_CLAUDE_DIZINLERI": "~/.claude:claude,~/.claude-ekip:claude-ekip"}):
            ilk = gozlem.tara()
            self.assertEqual(ilk, {"dosya": 4, "cagri": 4, "arac": 3, "skill": 1, "maliyet": 1})
            ikinci = gozlem.tara()
            self.assertEqual(ikinci, {"dosya": 0, "cagri": 0, "arac": 0, "skill": 0, "maliyet": 0})

        with contextlib.closing(sqlite3.connect(self.durum / "gozlem.db")) as bag:
            ajanlar = {r[0] for r in bag.execute("SELECT ajan FROM cagri")}
            self.assertEqual(ajanlar, {"claude", "claude-ekip", "agy", "codex"})
            self.assertEqual(bag.execute("SELECT model FROM cagri WHERE ajan='codex'").fetchone()[0], "gpt-5-codex")
            self.assertEqual(bag.execute("SELECT skill FROM skill").fetchone()[0], "kod-inceleme")

    def test_tekrarlanan_message_id_bir_kez_sayilir(self) -> None:
        """Aynı message.id tekrarlandığında tek çağrı kaydı tutulur."""
        ts = self.simdi.isoformat()
        self._jsonl_yaz(
            self.fake_home / ".claude/projects/p/dup.jsonl",
            [
                self._claude_satir("msg-dup", ts, session_id="dup", cikti=5),
                self._claude_satir("msg-dup", ts, session_id="dup", cikti=15),
                self._claude_satir("msg-dup", ts, session_id="dup", cikti=45),
            ],
        )
        sonuc = gozlem.tara()
        self.assertEqual(sonuc["cagri"], 1)
        with contextlib.closing(sqlite3.connect(self.durum / "gozlem.db")) as bag:
            satir = bag.execute("SELECT COUNT(*), MAX(cikti) FROM cagri WHERE istek='msg-dup'").fetchone()
            self.assertEqual(satir, (1, 45))

    def test_is_error_eslemesi_ve_ekleme_sonrasi(self) -> None:
        """tool_result is_error=true ilgili arac satırını hata=1 yapar; gizli skill atlanır."""
        ts = self.simdi.isoformat()
        yol = self._jsonl_yaz(
            self.fake_home / ".claude/projects/p/err.jsonl",
            [
                self._claude_satir(
                    "msg-e1", ts, session_id="err",
                    content=[
                        {"type": "tool_use", "id": "tu-bash", "name": "Bash"},
                        {"type": "tool_use", "id": "tu-read", "name": "Read"},
                        {"type": "tool_use", "id": "tu-sk", "name": "Skill", "input": {"skill": "token=gizli12345"}},
                    ],
                ),
                {"type": "user", "sessionId": "err", "timestamp": ts,
                 "message": {"content": [{"type": "tool_result", "tool_use_id": "tu-bash", "is_error": True}]}},
            ],
        )
        gozlem.tara()
        with contextlib.closing(sqlite3.connect(self.durum / "gozlem.db")) as bag:
            durumlar = dict(bag.execute("SELECT arac, hata FROM arac WHERE oturum='err'").fetchall())
            self.assertEqual(durumlar, {"Bash": 1, "Read": 0, "Skill": 0})
            self.assertEqual(bag.execute("SELECT COUNT(*) FROM skill").fetchone()[0], 0)

        with yol.open("a", encoding="utf-8") as f:
            f.write(json.dumps({
                "type": "user", "sessionId": "err", "timestamp": ts,
                "message": {"content": [{"type": "tool_result", "tool_use_id": "tu-read", "is_error": True}]},
            }) + "\n")
        sonraki = gozlem.tara()
        self.assertEqual(sonraki["arac"], 0)
        with contextlib.closing(sqlite3.connect(self.durum / "gozlem.db")) as bag:
            self.assertEqual(bag.execute("SELECT COUNT(*), SUM(hata) FROM arac WHERE oturum='err'").fetchone(), (3, 2))

    def test_rapor_bolumleri_ve_cli(self) -> None:
        """Rapor 5 bölümü içerir; >=5 çağrılı araç listelenir; --yaz rapor dosyasını oluşturur."""
        ts = self.simdi.isoformat()
        arac_icerik = [{"type": "tool_use", "id": f"b-{i}", "name": "Bash"} for i in range(5)]
        arac_icerik += [{"type": "tool_use", "id": f"r-{i}", "name": "Read"} for i in range(2)]
        arac_icerik.append({"type": "tool_use", "id": "s-1", "name": "Skill", "input": {"skill": "kod-inceleme"}})
        self._jsonl_yaz(
            self.fake_home / ".claude/projects/p/rap.jsonl",
            [
                self._claude_satir("msg-r1", ts, session_id="rap", girdi=1000, cikti=200, content=arac_icerik),
                {"type": "user", "sessionId": "rap", "timestamp": ts, "message": {"content": [
                    {"type": "tool_result", "tool_use_id": "b-0", "is_error": True},
                    {"type": "tool_result", "tool_use_id": "b-1", "is_error": True},
                    {"type": "tool_result", "tool_use_id": "r-0", "is_error": True},
                ]}},
                {"type": "cost-state", "sessionId": "rap", "totalCostUSD": 0.42},
            ],
        )
        self._jsonl_yaz(
            self.fake_home / ".codex/sessions/2026/12/r.jsonl",
            [{"timestamp": ts, "payload": {"type": "token_count", "info": {
                "last_token_usage": {"input_tokens": 400, "output_tokens": 50, "cached_input_tokens": 0},
            }}}],
        )

        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(gozlem.main(["tara"]), 0)
            self.assertEqual(gozlem.main(["rapor", "--gun", "7", "--yaz"]), 0)

        metin = gozlem.rapor(gun=7)
        for baslik in ("## 1.", "## 2.", "## 3.", "## 4.", "## 5.", "API eşdeğeri; abonelikte fatura değildir"):
            self.assertIn(baslik, metin)
        self.assertIn("claude", metin)
        self.assertIn("codex", metin)
        self.assertIn("kod-inceleme", metin)
        self.assertIn("Bash", metin)
        self.assertIn("%40.0", metin)
        self.assertNotIn("| Read |", metin)
        self.assertTrue((self.vault / "knowledge" / "gozlem-raporu.md").is_file())

    def test_zaman_penceresi(self) -> None:
        """rapor(gun) yalnız son N gündeki kayıtları özetler."""
        eski = (self.simdi - timedelta(days=20)).isoformat()
        yeni = self.simdi.isoformat()
        self._jsonl_yaz(
            self.fake_home / ".claude/projects/p/zaman.jsonl",
            [self._claude_satir("msg-eski", eski, session_id="z"), self._claude_satir("msg-yeni", yeni, session_id="z")],
        )
        gozlem.tara()
        self.assertIn("| claude | 1 |", gozlem.rapor(gun=7))
        self.assertIn("| claude | 2 |", gozlem.rapor(gun=30))


if __name__ == "__main__":
    unittest.main()


class AgyAdimTesti(unittest.TestCase):
    """agy başarılı adımları da araç sayılır; hata oranı yalnız hatalardan oluşmaz."""

    def test_basarili_ve_hatali_adim(self) -> None:
        satirlar = [(1, {"type": "PLANNER_RESPONSE", "model": "m", "step_index": 1}),
                    (2, {"type": "GENERIC", "status": "DONE"}),
                    (3, {"type": "GENERIC", "status": "ERROR"}),
                    (4, {"type": "USER_INPUT", "status": "DONE"})]
        _, araclar = gozlem._agy_ayristir(satirlar, "o", "2026-12-12T00:00:00+00:00")
        self.assertEqual(sorted(v[4] for v in araclar.values()), [0, 1])
