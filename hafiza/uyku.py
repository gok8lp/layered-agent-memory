"""Uyku zamanı hesaplama: konu dosyası (Topics.md) sıkıştırma, arşivleme, model koruması ve çelişki raporu."""
from __future__ import annotations

import argparse
import os
import re
import shlex
import subprocess
import sys
from datetime import date
from pathlib import Path

import ortak
import puan
import ram
import zaman

_GIZLI = ortak.GIZLI
_ETIKET_RE = re.compile(r"^\s*-\s+\*\*([^*\n:]+?)(?:\s*\([^)\n]*\))?(?::\*\*|\*\*:)\s*(.*)$")
_ESKI_ADIM_RE = re.compile(r"\(\s*Eski adım:\s*[^)\n]*\)", re.IGNORECASE)
_ONCEKI_RE = re.compile(r"\bÖnceki:\s*[^\n.]*\.?", re.IGNORECASE)
_WIKI_RE = re.compile(r"\[\[[^\]\n]+\]\]")
_URL_RE = re.compile(r"https?://[^\s<>)\]`\"']+")
_KOD_RE = re.compile(r"`[^`\n]+`")


def _kucult(metin: str) -> str:
    """Türkçe 'İ'.casefold() birleşik noktasını temizler."""
    return metin.casefold().replace("\u0307", "")


def _sabit_mi(kart: ortak.Kart) -> bool:
    return puan.sabit_mi(kart)


def _gizli_temizle(metin: str) -> str:
    return "\n".join(s for s in metin.splitlines() if not _GIZLI.search(s)).strip()


def _kart_ayikla(kart: ortak.Kart) -> tuple[ortak.Kart, list[str], int]:
    """Tek karttan eski adımları, yinelenen eski alan etiketlerini ve Önceki cümlelerini ayırır."""
    satirlar = kart.govde.splitlines()
    etiket_satirlari: dict[str, list[tuple[int, date | None]]] = {}
    for idx, satir in enumerate(satirlar):
        eslesme = _ETIKET_RE.match(satir)
        if eslesme:
            etiket = _kucult(eslesme.group(1).strip())
            # Yalnız etiketin kendi tarihi sayılır ("**Durum (2026-12-11):**"); gövdedeki tarih bir son gün olabilir.
            etiket_ham = re.match(r"^\s*-\s+\*\*([^*\n]+)\*\*", satir)
            tarih = ortak.en_yeni_tarih(etiket_ham.group(1)) if etiket_ham else None
            etiket_satirlari.setdefault(etiket, []).append((idx, tarih))

    silinecek: set[int] = set()
    for adaylar in etiket_satirlari.values():
        tarihler = [t for _, t in adaylar]
        # Tarihsiz ya da aynı tarihli satır varsa hangisinin güncel olduğu bilinemez: hiçbirine dokunma.
        if len(adaylar) > 1 and None not in tarihler and len(set(tarihler)) == len(tarihler):
            tut_idx = max(adaylar, key=lambda x: x[1])[0]
            silinecek.update(idx for idx, _ in adaylar if idx != tut_idx)

    ayiklananlar: list[str] = []
    tasinan_satir = 0
    yeni_satirlar: list[str] = []
    for idx, satir in enumerate(satirlar):
        if idx in silinecek:
            tasinan_satir += 1
            if not _GIZLI.search(satir):
                ayiklananlar.append(satir.strip())
            continue
        guncel = satir
        for desen in (_ESKI_ADIM_RE, _ONCEKI_RE):
            for eslesme in desen.finditer(guncel):
                parca = eslesme.group(0).strip()
                if parca:
                    tasinan_satir += 1
                    if not _GIZLI.search(parca):
                        ayiklananlar.append(parca)
            guncel = desen.sub("", guncel)
        guncel = re.sub(r"[ \t]{2,}", " ", guncel).rstrip()
        if guncel.strip() not in ("", "-"):
            yeni_satirlar.append(guncel)

    return ortak.Kart(kart.baslik, "\n".join(yeni_satirlar).rstrip()), ayiklananlar, tasinan_satir


def _koruma_gecer_mi(orijinal: ortak.Kart, aday: ortak.Kart) -> bool:
    """Model çıktısının kısa olduğunu ve tüm tarih/bağlantı/URL/kod parçalarını koruduğunu doğrular."""
    eski_metin, yeni_metin = orijinal.metin(), aday.metin()
    if not aday.govde.strip() or len(yeni_metin) >= len(eski_metin) or _GIZLI.search(yeni_metin):
        return False
    if any(t.isoformat() not in yeni_metin for t in ortak.tarihler(eski_metin)):
        return False
    for desen in (_WIKI_RE, _KOD_RE):
        if any(p not in yeni_metin for p in desen.findall(eski_metin)):
            return False
    if not _ETIKETLER(eski_metin) <= _ETIKETLER(yeni_metin):
        return False  # **Durum:**, **Sonraki adım:** gibi alan etiketleri açılış haritası için şart
    return all(u.rstrip(".,;:!?") in yeni_metin for u in _URL_RE.findall(eski_metin))


def _ETIKETLER(metin: str) -> set[str]:
    """Kalın alan etiketlerinin parantez öncesi adları: '**Durum (2026-12-11):**' -> 'durum'."""
    return {m.split("(")[0].strip().casefold() for m in re.findall(r"\*\*([^*\n]+?):?\*\*:?", metin)}


def _model_yogunlastir(kart: ortak.Kart) -> ortak.Kart | None:
    """HAFIZA_MODEL_KOMUT ile uzun kartı yoğunlaştırır; koruma geçerse yeni Kart, yoksa None döner."""
    komut_str = os.environ.get("HAFIZA_MODEL_KOMUT", "").strip()
    if not komut_str:
        return None
    komut = shlex.split(komut_str)
    if not komut or _GIZLI.search(kart.metin()):
        return None  # sır içeren kart hiçbir modele gönderilmez
    talimat = (
        "Aşağıdaki Markdown kartını bilgi kaybetmeden daha kısa madde satırlarına yoğunlaştır. "
        "TÜM YYYY-MM-DD tarihlerini, [[...]] bağlantılarını, URL'leri ve `...` kod parçalarını "
        "ve **Etiket:** biçimindeki kalın alan etiketlerini aynen koru. Sır ekleme. Başlık satırı yazma, yalnız madde gövdesini döndür. "
        f"Çıktı EN FAZLA {int(len(kart.govde) * 0.7)} karakter olsun: tekrarları, süsleme "
        "kelimelerini ve bitmiş ayrıntıları kısalt; açık işleri ve sıradaki adımı koru.\n\n"
    )
    ortak.DURUM.mkdir(parents=True, exist_ok=True)
    try:
        sonuc = subprocess.run(
            [*komut, talimat + kart.metin()],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=200, check=False,
            cwd=str(ortak.DURUM),  # vault dışı: model komutu vault talimatlarını yüklemesin
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if sonuc.returncode != 0 or not sonuc.stdout.strip():
        return None
    cikti = sonuc.stdout.strip()
    if cikti.startswith("```") and cikti.endswith("```"):
        cikti = "\n".join(cikti.splitlines()[1:-1]).strip()
    satirlar = cikti.splitlines()
    if satirlar and satirlar[0].startswith("### "):
        cikti = "\n".join(satirlar[1:]).strip()
    aday = ortak.Kart(kart.baslik, cikti)
    return aday if _koruma_gecer_mi(kart, aday) else None


def _celiskileri_bul() -> list[tuple[str, int]]:
    gruplar: dict[str, list[zaman.Olgu]] = {}
    for olgu in zaman.yukle().values():
        if olgu.bitis is None:
            gruplar.setdefault(olgu.konu.casefold(), []).append(olgu)
    return [(g[0].konu, len(g)) for g in gruplar.values() if len(g) > 1]


def _rapor_yaz(sonuc: dict[str, int], celiskiler: list[tuple[str, int]]) -> Path:
    yol = ortak.VAULT / "knowledge" / "uyku-raporu.md"
    yol.parent.mkdir(parents=True, exist_ok=True)
    satirlar = [
        "# Uyku Raporu",
        f"- Tarih: {ortak.simdi():%Y-%m-%d %H:%M}",
        f"- Boyut: {sonuc['once']} → {sonuc['sonra']} karakter",
        f"- Taşınan satır: {sonuc['tasinan_satir']}",
        f"- Uyuyan kart: {sonuc['uyuyan_kart']}",
        f"- Model: {sonuc['model_kabul']} kabul, {sonuc['model_ret']} ret",
        f"- Çelişkiler ({sonuc['celiski']}):",
    ]
    satirlar.extend(f"  - {konu}: {sayi} aktif olgu" for konu, sayi in celiskiler) if celiskiler else satirlar.append("  - Yok.")
    ortak.atomik_yaz(yol, "\n".join(satirlar) + "\n")
    return yol


def calistir(kuru: bool = False, model: str | None = None, butce_orani: float = 0.9,
             uzun_kart: int = 1200) -> dict[str, int]:
    """Konu dosyası için gece uyku sıkıştırmasını çalıştırır."""
    izinli, neden = ortak.yazici_makine_mi()
    if not izinli and not kuru:
        print(neden, file=sys.stderr)
        kuru = True  # yazıcı olmayan makinede yalnız rapor üret, dosyalara dokunma
    if not ortak.TOPICS.is_file():
        return {"once": 0, "sonra": 0, "tasinan_satir": 0, "uyuyan_kart": 0, "model_kabul": 0, "model_ret": 0, "celiski": 0}
    ham_metin = ortak.TOPICS.read_text(encoding="utf-8")
    ilk_sha = ortak.sha(ham_metin)
    if not kuru:
        ortak.yedekle(ortak.TOPICS)
        zaman.ice_aktar_konular()

    onsoz, kartlar, sonsoz = ortak.kartlari_ayir(ham_metin)
    bugun = ortak.simdi().date()
    bugun_str = bugun.isoformat()
    arsiv_kayitlari: list[tuple[str, str]] = []
    tasinan_satir = 0

    guncel_kartlar: list[ortak.Kart] = []
    for kart in kartlar:
        yeni_kart, ayiklananlar, adet = _kart_ayikla(kart)
        guncel_kartlar.append(yeni_kart)
        tasinan_satir += adet
        if ayiklananlar:
            arsiv_kayitlari.append((f"{bugun_str} uyku · {kart.baslik}", "\n".join(ayiklananlar)))

    hedef_butce = int(ram.sinirlar().get(ortak.TOPICS.name, 8000) * butce_orani)
    uyuyan_kart = 0
    if len(ortak.kartlari_birlestir(onsoz, guncel_kartlar, sonsoz)) > hedef_butce and guncel_kartlar:
        kart_butce = max(0, hedef_butce - len(ortak.kartlari_birlestir(onsoz, [], sonsoz)))
        _, dusenler = puan.sec(guncel_kartlar, kart_butce, bugun=bugun)
        uyuyanlar = {id(k): s for k, s in dusenler if s < 0.35 and not _sabit_mi(k)}
        kalan_kartlar: list[ortak.Kart] = []
        for kart in guncel_kartlar:
            if id(kart) in uyuyanlar:
                uyuyan_kart += 1
                temiz = _gizli_temizle(kart.metin())
                if temiz:
                    arsiv_kayitlari.append((f"{bugun_str} uyudu (puan {uyuyanlar[id(kart)]:.3f}) · {kart.baslik}", temiz))
            else:
                kalan_kartlar.append(kart)
        guncel_kartlar = kalan_kartlar

    model_kabul, model_ret = 0, 0
    model_komut = os.environ.get("HAFIZA_MODEL_KOMUT", "").strip()
    if model and model_komut:
        son_kartlar: list[ortak.Kart] = []
        for kart in guncel_kartlar:
            if len(kart.metin()) > uzun_kart and not _sabit_mi(kart):
                yeni_kart = _model_yogunlastir(kart)
                if yeni_kart is not None:
                    temiz = _gizli_temizle(kart.metin())
                    if temiz:
                        arsiv_kayitlari.append((f"{bugun_str} uyku-model · {kart.baslik}", temiz))
                    son_kartlar.append(yeni_kart)
                    model_kabul += 1
                    continue
                model_ret += 1
            son_kartlar.append(kart)
        guncel_kartlar = son_kartlar

    yeni_metin = ortak.kartlari_birlestir(onsoz, guncel_kartlar, sonsoz)
    celiskiler = _celiskileri_bul()
    sonuc = {
        "once": len(ham_metin), "sonra": len(yeni_metin),
        "tasinan_satir": tasinan_satir, "uyuyan_kart": uyuyan_kart,
        "model_kabul": model_kabul, "model_ret": model_ret, "celiski": len(celiskiler),
    }
    if not kuru:
        ortak.atomik_yaz(ortak.TOPICS, yeni_metin, beklenen_sha=ilk_sha)
        for baslik_arsiv, metin_arsiv in arsiv_kayitlari:
            ortak.arsive_ekle(ortak.uyku_arsiv_adi(), baslik_arsiv, metin_arsiv)
        _rapor_yaz(sonuc, celiskiler)
    return sonuc


def main(argv: list[str] | None = None) -> int:
    """uyku CLI giriş noktası."""
    parser = argparse.ArgumentParser(prog="hafiza uyku")
    parser.add_argument("--kuru", action="store_true")
    parser.add_argument("--model", nargs="?", const="evet", default=None)
    args = parser.parse_args(argv)
    try:
        sonuc = calistir(kuru=args.kuru, model=args.model)
    except (RuntimeError, OSError) as hata:
        print(f"Hata: {hata}", file=sys.stderr)
        return 1
    etiket = " [kuru]" if args.kuru else ""
    print(
        f"Uyku{etiket}: {sonuc['once']} → {sonuc['sonra']} karakter, "
        f"taşınan={sonuc['tasinan_satir']}, uyuyan={sonuc['uyuyan_kart']}, "
        f"model={sonuc['model_kabul']}/{sonuc['model_ret']}, çelişki={sonuc['celiski']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
