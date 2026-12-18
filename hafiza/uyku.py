"""Uyku zamanı hesaplama: konu dosyası (Topics.md) sıkıştırma, arşivleme, model koruması ve çelişki raporu."""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import time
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
KAPALI_BASLIK = "## Closed Topics" if ortak.TOPICS.name == "Topics.md" else "## Closed Threads"
_IZ_RE = re.compile(r"^- uyudu \d{4}-\d\d-\d\d: ")
IZ_EN_FAZLA = 5
MODEL_KART_ALT = 400  # model aşamasına yalnız bundan uzun kartlar gider
MODEL_KART_SAYI = 2
DENEME = 3
BEKLEME = (2, 5)  # çakışmadan sonra yeniden denemeden önce (saniye)


def _kucult(metin: str) -> str:
    """Türkçe 'İ'.casefold() birleşik noktasını temizler."""
    return metin.casefold().replace("\u0307", "")


def _sabit_mi(kart: ortak.Kart) -> bool:
    return puan.sabit_mi(kart)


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
        # Sır taşıyan satır ya da parça ne silinir ne arşivlenir: konu dosyasında kalır.
        if idx in silinecek and not _GIZLI.search(satir):
            tasinan_satir += 1
            ayiklananlar.append(satir.strip())
            continue
        guncel = satir
        for desen in (_ESKI_ADIM_RE, _ONCEKI_RE):
            def _ayir(eslesme: re.Match[str]) -> str:
                nonlocal tasinan_satir
                parca = eslesme.group(0).strip()
                if not parca or _GIZLI.search(parca):
                    return eslesme.group(0)
                tasinan_satir += 1
                ayiklananlar.append(parca)
                return ""
            guncel = desen.sub(_ayir, guncel)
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
        f"- Hedef: {sonuc['hedef']} (tetik {sonuc['tetik']})",
        f"- Taşınan satır: {sonuc['tasinan_satir']}",
        f"- Uyuyan kart: {sonuc['uyuyan_kart']}",
        f"- Aşım: {sonuc['asim']}",
        f"- Sır içeren kalan kart: {sonuc['gizli_kalan']}",
        f"- Deneme: {sonuc['deneme']}, çakışma: {sonuc['cakisma']}",
        f"- Model: {sonuc['model_kabul']} kabul, {sonuc['model_ret']} ret",
        f"- Çelişkiler ({sonuc['celiski']}):",
    ]
    satirlar.extend(f"  - {konu}: {sayi} aktif olgu" for konu, sayi in celiskiler) if celiskiler else satirlar.append("  - Yok.")
    yeni = "\n".join(satirlar) + "\n"
    # 30 dakikalık zamanlayıcı aynı sonucu her koşuda yeniden yazıp git'i kirletmesin: yalnız tarih farkıysa yazma.
    tarihsiz = lambda m: [s for s in m.splitlines() if not s.startswith("- Tarih:")]  # noqa: E731
    if yol.is_file() and tarihsiz(yol.read_text(encoding="utf-8")) == tarihsiz(yeni):
        return yol
    ortak.atomik_yaz(yol, yeni)
    return yol


def _iz_ekle(sonsoz: str, basliklar: list[str], bugun: date) -> tuple[str, list[str]]:
    """Uyuyan kartlar için kapalı konular bölümüne (`## Closed Topics`) altına `- uyudu YYYY-MM-DD: <başlık>` izleri yazar.

    En fazla IZ_EN_FAZLA iz kalır; daha eskiler (yeni sonsöz, arşive gidecek iz satırları) olarak döner.
    """
    if not basliklar:
        return sonsoz, []
    yeni_izler = [f"- uyudu {bugun.isoformat()}: {b[:60].rstrip()}" for b in basliklar]
    satirlar = sonsoz.splitlines()
    bas = next((i for i, s in enumerate(satirlar) if s.strip() == KAPALI_BASLIK), None)
    if bas is None:
        on = sonsoz.rstrip("\n")
        on = (on + "\n\n" if on else "") + KAPALI_BASLIK
        satirlar, bas = on.splitlines(), len(on.splitlines()) - 1
    son = next((i for i in range(bas + 1, len(satirlar)) if satirlar[i].startswith("## ")), len(satirlar))
    bolum = satirlar[bas + 1 : son]
    eski_izler = [s for s in bolum if _IZ_RE.match(s)]
    diger = [s for s in bolum if not _IZ_RE.match(s)]
    izler = eski_izler + yeni_izler
    dusen, kalan = izler[:-IZ_EN_FAZLA], izler[-IZ_EN_FAZLA:]
    yeni = satirlar[: bas + 1] + kalan + diger + satirlar[son:]
    return "\n".join(yeni) + "\n", dusen


def _planla(ham: str, bugun: date, hedef: int, model: str | None
            ) -> tuple[str, list[tuple[str, str]], dict[str, int]]:
    """Konu dosyasını hedefe indiren saf plan: (yeni metin, arşiv kayıtları, sonuç).

    Aşamalar yalnız metin hâlâ hedefin üstündeyse çalışır: 1) kural, 2) model (isteğe bağlı),
    3) kart sayfalama (garanti: puana göre artan, eşitlikte en eski; sabit ve sır içeren kart
    aday değil), 4) iz satırı, 5) yine aşım varsa asim=1 (hiçbir şey silinmez).
    Arşiv kaydı kartın/parçanın kendisidir; sır içeren metin hiçbir kayda girmez.
    """
    sonuc = {"once": len(ham), "sonra": len(ham), "tasinan_satir": 0, "uyuyan_kart": 0,
             "model_kabul": 0, "model_ret": 0, "asim": 0, "gizli_kalan": 0}
    onsoz, kartlar, sonsoz = ortak.kartlari_ayir(ham)
    sonuc["gizli_kalan"] = sum(1 for k in kartlar if not _sabit_mi(k) and _GIZLI.search(k.metin()))
    if len(ham) <= hedef or not kartlar:
        sonuc["asim"] = int(len(ham) > hedef)
        return ham, [], sonuc
    bugun_str = bugun.isoformat()
    asil = list(kartlar)  # uyuyan kart arşive ilk hâliyle gider
    kayit: dict[int, list[tuple[str, str]]] = {}  # kart sırası -> o karta ait arşiv kayıtları
    guncel = list(kartlar)
    uzunluk = lambda ks, so=sonsoz: len(ortak.kartlari_birlestir(onsoz, ks, so))  # noqa: E731

    # 1) Kural aşaması
    for i, kart in enumerate(guncel):
        yeni_kart, ayiklananlar, adet = _kart_ayikla(kart)
        if adet:
            guncel[i] = yeni_kart
            sonuc["tasinan_satir"] += adet
            kayit.setdefault(i, []).append((f"{bugun_str} uyku · {kart.baslik}", "\n".join(ayiklananlar)))

    # 2) Model aşaması: en uzun MODEL_KART_SAYI kart, sabit/sır içermeyen ve MODEL_KART_ALT'tan uzun
    if model and os.environ.get("HAFIZA_MODEL_KOMUT", "").strip() and uzunluk(guncel) > hedef:
        adaylar = sorted((i for i, k in enumerate(guncel) if not _sabit_mi(k) and not _GIZLI.search(k.metin())
                          and len(k.metin()) > MODEL_KART_ALT), key=lambda i: -len(guncel[i].metin()))
        for i in adaylar[:MODEL_KART_SAYI]:
            if uzunluk(guncel) <= hedef:
                break
            yeni_kart = _model_yogunlastir(guncel[i])
            if yeni_kart is None:
                sonuc["model_ret"] += 1
                continue
            sonuc["model_kabul"] += 1
            kayit.setdefault(i, []).append((f"{bugun_str} uyku-model · {guncel[i].baslik}", guncel[i].metin()))
            guncel[i] = yeni_kart

    # 3) Kart sayfalama ve 4) iz satırları
    uyuyan: list[int] = []
    yeni_sonsoz, dusen_izler = sonsoz, []
    if uzunluk(guncel) > hedef:
        kullanim = puan.kullanim_say([k.baslik for k in guncel])
        puanlar = {i: puan.kart_puani(k, bugun, kullanim.get(k.baslik, 0)) for i, k in enumerate(guncel)}
        adaylar = sorted(
            (i for i, k in enumerate(guncel) if not _sabit_mi(k) and not _GIZLI.search(asil[i].metin())),
            key=lambda i: (puanlar[i], puan.en_yeni_tarih(guncel[i].metin(), bugun) or date.min, i),
        )
        for i in adaylar:
            kalan = [k for j, k in enumerate(guncel) if j not in uyuyan]
            if uzunluk(kalan, yeni_sonsoz) <= hedef:
                break
            uyuyan.append(i)
            yeni_sonsoz, dusen_izler = _iz_ekle(sonsoz, [guncel[j].baslik for j in uyuyan], bugun)
            # Kartın ilk hâli tek kayıtta arşivlenir; kural/model kayıtları gereksizleşir.
            kayit[i] = [(f"{bugun_str} uyudu (puan {puanlar[i]:.3f}) · {asil[i].baslik}", asil[i].metin())]
    sonuc["uyuyan_kart"] = len(uyuyan)

    kalan = [k for j, k in enumerate(guncel) if j not in uyuyan]
    kayitlar = [r for i in sorted(kayit) for r in kayit[i]]
    if dusen_izler:
        kayitlar.append((f"{bugun_str} uyku izleri", "\n".join(dusen_izler)))
    if not kayitlar:  # hiçbir şey taşınmadı: metni normalleştirip boşuna yazma
        sonuc["asim"] = 1
        return ham, [], sonuc
    yeni = ortak.kartlari_birlestir(onsoz, kalan, yeni_sonsoz)
    sonuc["sonra"] = len(yeni)
    sonuc["asim"] = int(len(yeni) > hedef)
    return yeni, kayitlar, sonuc


def _konular_yaz(yeni: str, beklenen: str) -> str:
    """Konu dosyasını SHA korumalı atomik yazar: "ok" ya da başka yazar araya girdiyse "cakisma"."""
    try:
        ortak.atomik_yaz(ortak.TOPICS, yeni, beklenen_sha=beklenen)
    except RuntimeError:
        return "cakisma"
    return "ok"


def calistir(kuru: bool = False, model: str | None = None, hedef: int | None = None) -> dict[str, int]:
    """Konu dosyasını hedefe indirir. Yazma sırası: önce arşiv, sonra konu dosyası (SHA korumalı).

    Çakışmada (başka oturum yazdı) yeniden okur ve yeniden planlar; model yalnız ilk denemede.
    Arşivde fazla kopya olabilir, eksik kopya olamaz; kimlik satırı yinelenmeyi önler.
    """
    izinli, neden = ortak.yazici_makine_mi()
    if not izinli and not kuru:
        print(neden, file=sys.stderr)
        kuru = True  # yazıcı olmayan makinede yalnız rapor üret, dosyalara dokunma
    if hedef is None:
        tetik, hedef = ram.threads_esikleri()
    else:
        tetik = hedef + ram.HISTEREZIS
    if not ortak.TOPICS.is_file():
        return {"once": 0, "sonra": 0, "tasinan_satir": 0, "uyuyan_kart": 0, "model_kabul": 0, "model_ret": 0,
                "celiski": 0, "asim": 0, "gizli_kalan": 0, "hedef": hedef, "tetik": tetik, "deneme": 0, "cakisma": 0}
    if not kuru:
        zaman.ice_aktar_konular()
    celiskiler = _celiskileri_bul()
    bugun = ortak.simdi().date()
    sonuc: dict[str, int] = {}
    for deneme in range(1, DENEME + 1):
        ham = ortak.TOPICS.read_text(encoding="utf-8")
        beklenen = ortak.sha(ham)
        yeni, kayitlar, sonuc = _planla(ham, bugun, hedef, model if deneme == 1 else None)
        sonuc.update(hedef=hedef, tetik=tetik, deneme=deneme, cakisma=0, celiski=len(celiskiler))
        if kuru:
            return sonuc
        if yeni == ham:
            _rapor_yaz(sonuc, celiskiler)
            return sonuc
        ortak.yedekle(ortak.TOPICS)
        for baslik_arsiv, metin_arsiv in kayitlar:  # 1) ÖNCE ARŞİV
            ortak.arsive_ekle(ortak.uyku_arsiv_adi(), baslik_arsiv, metin_arsiv, kimlik=ortak.sha(metin_arsiv)[:16])
        if _konular_yaz(yeni, beklenen) == "ok":  # 2) SONRA konu dosyası
            _rapor_yaz(sonuc, celiskiler)
            return sonuc
        if deneme < DENEME:
            time.sleep(BEKLEME[deneme - 1])
    sonuc["cakisma"] = 1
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
        f"Uyku{etiket}: {sonuc['once']} → {sonuc['sonra']} karakter (hedef {sonuc['hedef']}), "
        f"taşınan={sonuc['tasinan_satir']}, uyuyan={sonuc['uyuyan_kart']}, aşım={sonuc['asim']}, "
        f"model={sonuc['model_kabul']}/{sonuc['model_ret']}, çelişki={sonuc['celiski']}"
    )
    if sonuc["cakisma"]:
        print(f"Uyku: {DENEME} denemede de çakışma (başka oturum yazıyor); konu dosyasına dokunulmadı, sonraki koşuda yeniden denenecek.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
