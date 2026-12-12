"""Claude Stop hook'u: 5+ dakika süren istemler bittiğinde tek seferlik bildirim."""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import bildir
import ortak

ESIK_SN = 300


def _guvenli_oturum_id(ham_id: object) -> str:
    if not isinstance(ham_id, str):
        return ""
    temiz = re.sub(r"[^A-Za-z0-9_.-]+", "_", ham_id).strip("._")
    return temiz[:120]


def _zaman_coz(deger: object) -> datetime | None:
    if not isinstance(deger, str) or not deger.strip():
        return None
    metin = deger.strip()
    if metin.endswith("Z"):
        metin = metin[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(metin)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ortak.simdi().tzinfo)
    return dt


def _duz_metin_istem_mi(kayit: dict[str, Any]) -> bool:
    if kayit.get("type") != "user":
        return False
    mesaj = kayit.get("message")
    icerik = mesaj.get("content") if isinstance(mesaj, dict) else kayit.get("content")
    if isinstance(icerik, str):
        return bool(icerik.strip())
    if isinstance(icerik, list):
        if any(isinstance(p, dict) and p.get("type") == "tool_result" for p in icerik):
            return False
        return any(
            isinstance(p, dict) and p.get("type") == "text" and str(p.get("text", "")).strip()
            for p in icerik
        )
    return False


def _son_kullanici_istemi(transkript: Path) -> tuple[str, datetime, str | None] | None:
    """Transkriptteki son düz metin kullanıcı isteminin (uuid, zaman, cwd) bilgisini döner."""
    son: tuple[str, datetime, str | None] | None = None
    with transkript.open("r", encoding="utf-8", errors="replace") as f:
        for indeks, satir in enumerate(f, start=1):
            if not satir.strip():
                continue
            try:
                kayit = json.loads(satir)
            except json.JSONDecodeError:
                continue
            if not isinstance(kayit, dict) or not _duz_metin_istem_mi(kayit):
                continue
            dt = _zaman_coz(kayit.get("timestamp"))
            if dt is None:
                continue
            istem_uuid = str(kayit.get("uuid") or f"ts:{kayit.get('timestamp')}:{indeks}")
            cwd = kayit.get("cwd") if isinstance(kayit.get("cwd"), str) else None
            son = (istem_uuid, dt, cwd)
    return son


def isle(veri: dict[str, Any]) -> bool:
    """Stop hook JSON girdisini işler; bildirim gönderildiyse True döner."""
    if os.environ.get("HAFIZA_BILDIRIM") == "0":
        return False

    oturum_id = _guvenli_oturum_id(veri.get("session_id"))
    transkript_ham = veri.get("transcript_path")
    if not oturum_id or not isinstance(transkript_ham, str) or not transkript_ham.strip():
        return False

    transkript = Path(transkript_ham)
    if not transkript.is_file():
        return False

    son = _son_kullanici_istemi(transkript)
    if son is None:
        return False
    istem_uuid, baslangic_dt, satir_cwd = son

    gecen_sn = (ortak.simdi() - baslangic_dt).total_seconds()
    if gecen_sn < ESIK_SN:
        return False

    durum_klasor = ortak.DURUM / "bitti"
    durum_klasor.mkdir(parents=True, exist_ok=True)
    durum_yolu = durum_klasor / f"{oturum_id}.json"

    son_bildirilen = ""
    if durum_yolu.is_file():
        try:
            mevcut = json.loads(durum_yolu.read_text(encoding="utf-8"))
            if isinstance(mevcut, dict):
                son_bildirilen = str(mevcut.get("son_uuid") or "")
        except (OSError, ValueError, json.JSONDecodeError):
            son_bildirilen = ""

    if son_bildirilen == istem_uuid:
        return False

    cwd_ham = veri.get("cwd") if isinstance(veri.get("cwd"), str) and veri.get("cwd") else satir_cwd
    klasor_adi = Path(cwd_ham).name if cwd_ham else Path.cwd().name
    if not klasor_adi:
        klasor_adi = "oturum"
    dk = int(gecen_sn // 60)

    ortak.atomik_yaz(
        durum_yolu,
        json.dumps({"son_uuid": istem_uuid}, ensure_ascii=False),
    )
    bildir.telefon("Claude bitti", f"{klasor_adi}: {dk} dk süren iş tamamlandı")
    return True


def main(argv: list[str] | None = None) -> int:
    """Stop hook giriş noktası; her durumda exit 0, stdout boş."""
    _ = argv
    try:
        if os.environ.get("HAFIZA_BILDIRIM") == "0":
            return 0
        ham = sys.stdin.read()
        if not ham.strip():
            return 0
        veri = json.loads(ham)
        if isinstance(veri, dict):
            isle(veri)
    except Exception:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
