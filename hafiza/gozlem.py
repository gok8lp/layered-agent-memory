"""Ajan çağrı, token, araç hatası ve skill kullanım gözlemcisi (gozlem.db)."""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

import ortak

_SEMA = (
    "CREATE TABLE IF NOT EXISTS dosya (yol TEXT PRIMARY KEY, boyut INTEGER NOT NULL, mtime REAL NOT NULL);"
    "CREATE TABLE IF NOT EXISTS cagri (kaynak TEXT NOT NULL, oturum TEXT NOT NULL, istek TEXT NOT NULL, zaman TEXT NOT NULL, ajan TEXT NOT NULL, model TEXT NOT NULL, girdi INTEGER NOT NULL, cikti INTEGER NOT NULL, onbellek_okuma INTEGER NOT NULL, onbellek_yazma INTEGER NOT NULL, PRIMARY KEY (kaynak, oturum, istek));"
    "CREATE TABLE IF NOT EXISTS arac (oturum TEXT NOT NULL, zaman TEXT NOT NULL, ajan TEXT NOT NULL, arac TEXT NOT NULL, hata INTEGER NOT NULL);"
    "CREATE TABLE IF NOT EXISTS skill (oturum TEXT NOT NULL, ajan TEXT NOT NULL, skill TEXT NOT NULL);"
    "CREATE TABLE IF NOT EXISTS maliyet (oturum TEXT PRIMARY KEY, ajan TEXT NOT NULL, usd REAL NOT NULL);"
    "CREATE TABLE IF NOT EXISTS surum (ad TEXT PRIMARY KEY);"
    "CREATE TABLE IF NOT EXISTS _iz (tur TEXT NOT NULL, yol TEXT NOT NULL, anahtar TEXT NOT NULL, satir_id INTEGER NOT NULL, PRIMARY KEY (tur, yol, anahtar));"
)


def _baglan() -> sqlite3.Connection:
    yol = ortak.DURUM / "gozlem.db"
    yol.parent.mkdir(parents=True, exist_ok=True)
    bag = sqlite3.connect(yol)
    bag.executescript(_SEMA)
    return bag


def _sayi(v: object) -> int: return v if isinstance(v, int) and not isinstance(v, bool) else 0
def _metin(v: object) -> str: return v.strip() if isinstance(v, str) else ""
def _gizli(*parcalar: str) -> bool: return any(ortak.GIZLI.search(p) for p in parcalar if p)


def _zaman_dt(zaman: str) -> datetime | None:
    if not (s := zaman.strip()):
        return None
    try:
        dt = datetime.fromisoformat(s[:-1] + "+00:00" if s.endswith("Z") else s)
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=ortak.simdi().tzinfo)


def _claude_dizinleri() -> list[tuple[Path, str]]:
    ev = Path.home()
    ham = os.environ.get("HAFIZA_CLAUDE_DIZINLERI", "").strip() or "~/.claude:claude"
    sonuc: list[tuple[Path, str]] = []
    for parca in ham.split(","):
        parca = parca.strip()
        if not parca:
            continue
        if ":" in parca:
            yol_str, ajan = parca.rsplit(":", 1)
        else:
            yol_str, ajan = parca, "claude"
        yol_str = yol_str.strip()
        ajan = ajan.strip() or "claude"
        if not yol_str:
            continue
        if yol_str == "~":
            kok = ev
        elif yol_str.startswith("~/"):
            kok = ev / yol_str[2:]
        else:
            kok = Path(yol_str).expanduser()
        proje_kok = kok if kok.name == "projects" else kok / "projects"
        sonuc.append((proje_kok, ajan))
    return sonuc


def _dosyalar() -> list[tuple[Path, str, str]]:
    ev = Path.home()
    kaynaklar: list[tuple[Path, str, str, str]] = [
        (proje_kok, "*/*.jsonl", "claude", ajan) for proje_kok, ajan in _claude_dizinleri()
    ]
    kaynaklar.extend([
        (ev / ".gemini/antigravity-cli/brain", "*/.system_generated/logs/transcript.jsonl", "agy", "agy"),
        (ev / ".codex/sessions", "**/*.jsonl", "codex", "codex"),
    ])
    return [(y, k, a) for kok, d, k, a in kaynaklar if kok.is_dir() for y in sorted(kok.glob(d)) if y.is_file()]


def _satirlari_oku(yol: Path) -> list[tuple[int, dict]]:
    sonuc: list[tuple[int, dict]] = []
    for no, satir in enumerate(yol.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if satir.strip():
            with contextlib.suppress(json.JSONDecodeError):
                if isinstance(veri := json.loads(satir), dict):
                    sonuc.append((no, veri))
    return sonuc


def _claude_ayristir(satirlar: list[tuple[int, dict]], ajan: str, dosya_oturum: str, dosya_zaman: str) -> tuple[dict, dict, dict, dict]:
    cagrilar, araclar, skiller, maliyetler, tool_harita = {}, {}, {}, {}, {}
    varsayilan = next((_metin(v.get("sessionId")) for _, v in satirlar if _metin(v.get("sessionId"))), dosya_oturum)
    for no, veri in satirlar:
        oturum, zaman = _metin(veri.get("sessionId")) or varsayilan, _metin(veri.get("timestamp")) or dosya_zaman
        tur, msg = veri.get("type"), veri.get("message")
        if tur == "assistant" and isinstance(msg, dict):
            model, istek, usage = _metin(msg.get("model")) or "claude", _metin(msg.get("id")), msg.get("usage")
            if istek and isinstance(usage, dict) and not _gizli(oturum, model):
                cagrilar[("claude", oturum, istek)] = (
                    zaman, ajan, model, _sayi(usage.get("input_tokens")), _sayi(usage.get("output_tokens")),
                    _sayi(usage.get("cache_read_input_tokens")), _sayi(usage.get("cache_creation_input_tokens")),
                )
            for idx, blok in enumerate(msg.get("content") if isinstance(msg.get("content"), list) else ()):
                if isinstance(blok, dict) and blok.get("type") == "tool_use":
                    arac_adi, tid = _metin(blok.get("name")), _metin(blok.get("id"))
                    if arac_adi and not _gizli(arac_adi):
                        anahtar = f"id:{tid}" if tid else f"s:{no}:{idx}"
                        araclar.setdefault(anahtar, [oturum, zaman, ajan, arac_adi, 0])
                        if tid: tool_harita[tid] = anahtar
                        if arac_adi == "Skill" and isinstance(blok.get("input"), dict) and (sk := _metin(blok["input"].get("skill"))) and not _gizli(sk):
                            skiller[anahtar] = (oturum, ajan, sk)
        elif tur == "user" and isinstance(msg, dict) and isinstance(msg.get("content"), list):
            for b in msg["content"]:
                if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("is_error") is True and (tid := _metin(b.get("tool_use_id"))) in tool_harita:
                    araclar[tool_harita[tid]][4] = 1
        elif tur == "cost-state" and isinstance(usd := veri.get("totalCostUSD"), (int, float)) and not isinstance(usd, bool):
            if oturum not in maliyetler or float(usd) > maliyetler[oturum][1]:
                maliyetler[oturum] = (ajan, float(usd))
    return cagrilar, araclar, skiller, maliyetler


AGY_ARAC_DISI = {"PLANNER_RESPONSE", "USER_INPUT", "SYSTEM_MESSAGE"}


def _agy_ayristir(satirlar: list[tuple[int, dict]], oturum: str, dosya_zaman: str) -> tuple[dict, dict]:
    cagrilar, araclar = {}, {}
    for no, veri in satirlar:
        tur, zaman = _metin(veri.get("type")), _metin(veri.get("created_at")) or _metin(veri.get("timestamp")) or dosya_zaman
        if tur == "PLANNER_RESPONSE":
            model, step = _metin(veri.get("model")) or "agy", veri.get("step_index")
            istek = str(step) if step is not None and not isinstance(step, bool) else f"s:{no}"
            if not _gizli(oturum, model):
                cagrilar[("agy", oturum, istek)] = (
                    zaman, "agy", model, _sayi(veri.get("input_tokens")), _sayi(veri.get("output_tokens")),
                    _sayi(veri.get("cache_read_tokens")), _sayi(veri.get("cache_creation_tokens")),
                )
        # Model cevabı, kullanıcı girdisi ve sistem notu dışındaki her adım bir araç adımıdır.
        # Başarılılar da sayılır; yalnız hataları saymak "%100 hata oranı" gibi sahte sonuç verir.
        if tur in AGY_ARAC_DISI or _gizli(arac_adi := tur or "ERROR"):
            continue
        if veri.get("status") == "ERROR":
            araclar[f"err:{no}"] = [oturum, zaman, "agy", arac_adi, 1]
        else:
            araclar[f"adim:{no}"] = [oturum, zaman, "agy", arac_adi, 0]
    return cagrilar, araclar


def _codex_ayristir(satirlar: list[tuple[int, dict]], oturum: str, dosya_zaman: str) -> dict:
    cagrilar = {}
    model = next((m for _, v in satirlar if isinstance(v.get("payload"), dict) and (m := _metin(v["payload"].get("model"))) and not _gizli(m)), "codex")
    for no, veri in satirlar:
        p = veri.get("payload")
        if isinstance(p, dict) and p.get("type") == "token_count" and isinstance(p.get("info"), dict) and isinstance(u := p["info"].get("last_token_usage"), dict):
            z = _metin(veri.get("timestamp")) or _metin(p.get("timestamp")) or dosya_zaman
            cagrilar[("codex", oturum, str(no))] = (z, "codex", model, _sayi(u.get("input_tokens")), _sayi(u.get("output_tokens")), _sayi(u.get("cached_input_tokens")), 0)
    return cagrilar


def _kaydet(bag: sqlite3.Connection, yol_str: str, cagrilar: dict, araclar: dict, skiller: dict, maliyetler: dict, sayac: dict[str, int]) -> None:
    for (k, o, i), (z, a, m, g, c, oo, oy) in cagrilar.items():
        if (mev := bag.execute("SELECT cikti FROM cagri WHERE kaynak=? AND oturum=? AND istek=?", (k, o, i)).fetchone()) is None:
            bag.execute("INSERT INTO cagri VALUES (?,?,?,?,?,?,?,?,?,?)", (k, o, i, z, a, m, g, c, oo, oy)); sayac["cagri"] += 1
        elif c > mev[0]:
            bag.execute("UPDATE cagri SET girdi=?, cikti=?, onbellek_okuma=?, onbellek_yazma=? WHERE kaynak=? AND oturum=? AND istek=?", (g, c, oo, oy, k, o, i))
    for anahtar, (o, z, a, ad, h) in araclar.items():
        if (iz := bag.execute("SELECT satir_id FROM _iz WHERE tur='arac' AND yol=? AND anahtar=?", (yol_str, anahtar)).fetchone()) is None:
            cur = bag.execute("INSERT INTO arac VALUES (?,?,?,?,?)", (o, z, a, ad, h))
            bag.execute("INSERT INTO _iz VALUES ('arac',?,?,?)", (yol_str, anahtar, cur.lastrowid)); sayac["arac"] += 1
        elif h:
            bag.execute("UPDATE arac SET hata=1 WHERE rowid=?", (iz[0],))
    for anahtar, (o, a, sk) in skiller.items():
        if bag.execute("SELECT 1 FROM _iz WHERE tur='skill' AND yol=? AND anahtar=?", (yol_str, anahtar)).fetchone() is None:
            cur = bag.execute("INSERT INTO skill VALUES (?,?,?)", (o, a, sk))
            bag.execute("INSERT INTO _iz VALUES ('skill',?,?,?)", (yol_str, anahtar, cur.lastrowid)); sayac["skill"] += 1
    for o, (a, usd) in maliyetler.items():
        if (mev_u := bag.execute("SELECT usd FROM maliyet WHERE oturum=?", (o,)).fetchone()) is None:
            bag.execute("INSERT INTO maliyet VALUES (?,?,?)", (o, a, usd)); sayac["maliyet"] += 1
        elif usd > mev_u[0]:
            bag.execute("UPDATE maliyet SET usd=? WHERE oturum=?", (usd, o))


def tara() -> dict[str, int]:
    """Claude, agy ve Codex loglarını artımlı tarar; yeni satır sayılarını döndürür."""
    sayac = {"dosya": 0, "cagri": 0, "arac": 0, "skill": 0, "maliyet": 0}
    with contextlib.closing(_baglan()) as bag:
        if bag.execute("SELECT 1 FROM surum WHERE ad='agy-adim'").fetchone() is None:
            with bag:  # tek seferlik: eski sürüm agy başarılı adımlarını kaydetmiyordu, yeniden tara
                bag.execute("DELETE FROM dosya WHERE yol LIKE '%antigravity%'")
                bag.execute("INSERT INTO surum VALUES ('agy-adim')")
        for yol, kaynak, ajan in _dosyalar():
            try:
                st, yol_str = yol.stat(), str(yol)
                kayit = bag.execute("SELECT boyut, mtime FROM dosya WHERE yol=?", (yol_str,)).fetchone()
                if kayit is not None and kayit[0] == st.st_size and abs(kayit[1] - st.st_mtime) < 1e-6:
                    continue
                satirlar = _satirlari_oku(yol)
            except OSError:
                continue
            dz = datetime.fromtimestamp(st.st_mtime, tz=ortak.simdi().tzinfo).isoformat()
            cagrilar, araclar, skiller, maliyetler = {}, {}, {}, {}
            if kaynak == "claude": cagrilar, araclar, skiller, maliyetler = _claude_ayristir(satirlar, ajan, yol.stem, dz)
            elif kaynak == "agy": cagrilar, araclar = _agy_ayristir(satirlar, yol.parents[2].name, dz)
            else: cagrilar = _codex_ayristir(satirlar, yol.name, dz)
            with bag:
                _kaydet(bag, yol_str, cagrilar, araclar, skiller, maliyetler, sayac)
                bag.execute("INSERT OR REPLACE INTO dosya VALUES (?,?,?)", (yol_str, st.st_size, st.st_mtime))
                sayac["dosya"] += 1
    return sayac


def _tablo(baslik: str, kolonlar: list[str], satirlar: list[str], bos: list[str], not_metni: str = "") -> list[str]:
    cikti = ["", baslik] + ([not_metni] if not_metni else [])
    cikti.extend(["", "| " + " | ".join(kolonlar) + " |", "|---" + "|---:" * (len(kolonlar) - 1) + "|"])
    return cikti + (satirlar if satirlar else ["| " + " | ".join(bos) + " |"])


def rapor(gun: int = 7) -> str:
    """Son `gun` günün ajan, model, skill ve araç hata özetini Markdown döndürür."""
    simdi_dt = ortak.simdi()
    sinir_dt = simdi_dt - timedelta(days=gun)
    cikti = [f"# Gözlem Raporu (son {gun} gün)", f"- Oluşturuldu: {simdi_dt:%Y-%m-%d %H:%M}"]
    if not (ortak.DURUM / "gozlem.db").is_file():
        return "\n".join(cikti + ["", "_Henüz veri yok; `hafiza gozlem tara` çalıştırın._"]) + "\n"
    with contextlib.closing(_baglan()) as bag:
        cagrilar = [r for r in bag.execute("SELECT oturum, zaman, ajan, model, girdi, cikti, onbellek_okuma, onbellek_yazma FROM cagri") if (dt := _zaman_dt(r[1])) and dt >= sinir_dt]
        araclar = [r for r in bag.execute("SELECT oturum, zaman, ajan, arac, hata FROM arac") if (dt := _zaman_dt(r[1])) and dt >= sinir_dt]
        skiller = bag.execute("SELECT DISTINCT oturum, ajan, skill FROM skill").fetchall()
        maliyetler = dict(bag.execute("SELECT oturum, usd FROM maliyet").fetchall())
    ajan_ozet, model_ozet, oturum_tok, ajan_oturum = {}, {}, {}, {}
    for o, _, a, m, g, c, oo, oy in cagrilar:
        oturum_tok[(a, o)] = oturum_tok.get((a, o), 0) + g + c + oo + oy
        if o in maliyetler:
            ajan_oturum.setdefault(a, set()).add(o)
        for d, k in ((ajan_ozet, a), (model_ozet, m)):
            v = d.setdefault(k, [0, 0, 0, 0, 0])
            v[0], v[1], v[2], v[3], v[4] = v[0] + 1, v[1] + g, v[2] + c, v[3] + oo, v[4] + oy
    ajan_usd = {a: sum(maliyetler[o] for o in oset) for a, oset in ajan_oturum.items()}
    cikti.extend(_tablo("## 1. Ajan başına kullanım", ["Ajan", "Çağrı", "Girdi", "Çıktı", "Önbellek (oku/yaz)", "USD"],
        [f"| {a} | {n} | {g:,} | {c:,} | {oo:,} / {oy:,} | {f'${ajan_usd[a]:.4f}' if a in ajan_usd else '—'} |" for a, (n, g, c, oo, oy) in sorted(ajan_ozet.items())],
        ["_Veri yok_", "0", "0", "0", "0 / 0", "—"], "> Not: USD tutarları API eşdeğeri; abonelikte fatura değildir."))
    cikti.extend(_tablo("## 2. Model başına token", ["Model", "Çağrı", "Girdi", "Çıktı", "Önbellek", "Toplam"],
        [f"| {m} | {n} | {g:,} | {c:,} | {oo + oy:,} | {g + c + oo + oy:,} |" for m, (n, g, c, oo, oy) in sorted(model_ozet.items(), key=lambda x: sum(x[1][1:]), reverse=True)],
        ["_Veri yok_", "0", "0", "0", "0", "0"]))
    aktif, skill_map = set(oturum_tok) | {(a, o) for o, _, a, _, _ in araclar}, {}
    for o, a, sk in skiller:
        if (a, o) in aktif:
            skill_map.setdefault(sk, set()).add((a, o))
    cikti.extend(_tablo("## 3. Skill başına oturum ve token (ilk 10)", ["Skill", "Oturum", "Toplam token"],
        [f"| {sk} | {osay} | {tok:,} |" for sk, osay, tok in sorted(((sk, len(oset), sum(oturum_tok.get(k, 0) for k in oset)) for sk, oset in skill_map.items()), key=lambda x: (-x[2], -x[1], x[0]))[:10]],
        ["_Veri yok_", "0", "0"]))
    arac_map, ajan_hata = {}, {}
    for _, _, a, ad, h in araclar:
        for d, k in ((arac_map, ad), (ajan_hata, a)):
            v = d.setdefault(k, [0, 0]); v[0] += 1; v[1] += h
    cikti.extend(_tablo("## 4. Araç hata oranı (en az 5 çağrı, ilk 10)", ["Araç", "Çağrı", "Hata", "Oran"],
        [f"| {ad} | {t} | {h} | %{oran:.1f} |" for ad, t, h, oran in sorted(((ad, t, h, h * 100.0 / t) for ad, (t, h) in arac_map.items() if t >= 5), key=lambda x: (-x[3], -x[2], -x[1], x[0]))[:10]],
        ["_En az 5 çağrısı olan araç yok_", "0", "0", "%0.0"]))
    cikti.extend(_tablo("## 5. Ajan başına hata oranı", ["Ajan", "Araç çağrısı", "Hata", "Oran"],
        [f"| {a} | {t} | {h} | %{h * 100.0 / t:.1f} |" for a, (t, h) in sorted(ajan_hata.items(), key=lambda x: (-x[1][1] / x[1][0], -x[1][0]))],
        ["_Veri yok_", "0", "0", "%0.0"]))
    return "\n".join(cikti) + "\n"


def main(argv: list[str] | None = None) -> int:
    """gozlem CLI giriş noktası."""
    parser = argparse.ArgumentParser(prog="hafiza gozlem")
    sub = parser.add_subparsers(dest="komut", required=True)
    sub.add_parser("tara")
    p_r = sub.add_parser("rapor")
    p_r.add_argument("--gun", type=int, default=7)
    p_r.add_argument("--yaz", action="store_true")
    args = parser.parse_args(argv)
    if args.komut == "tara":
        print(json.dumps(tara(), ensure_ascii=False)); return 0
    metin = rapor(gun=args.gun)
    if args.yaz:
        (hedef := ortak.VAULT / "knowledge" / "gozlem-raporu.md").parent.mkdir(parents=True, exist_ok=True)
        ortak.atomik_yaz(hedef, metin)
    print(metin, end=""); return 0


if __name__ == "__main__":
    sys.exit(main())
