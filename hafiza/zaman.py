"""Zamansal bilgi grafiği ve kaynaklı hafıza deposu (append-only JSONL)."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Iterable

import ortak

GIZLI = ortak.GIZLI
_ETIKET_RE = re.compile(
    r"^\s*-\s+\*\*([^*\n:]+?)(?:\s*\([^)\n]*\))?(?::\*\*|\*\*:)\s*(.*)$"
)
_ESKI_ADIM_RE = re.compile(r"\(\s*Eski adım:\s*([^)\n]+?)\s*\)", re.IGNORECASE)


@dataclass
class Olgu:
    """Zamansal geçerlilik aralığına sahip kaynaklı tek bir bilgi birimi."""

    id: str
    konu: str
    metin: str
    baslangic: str
    kaynak: str
    yazan: str
    dogrulama: str
    eklenme: str
    bitis: str | None = None
    neden: str | None = None


def _depo() -> Path:
    return ortak.VAULT / "knowledge" / "zaman-grafigi.jsonl"


def _olgu_id(konu: str, metin: str) -> str:
    ham = f"{konu.casefold()}\n{metin}".encode("utf-8")
    return hashlib.sha1(ham).hexdigest()[:12]


def _gizli_var_mi(*parcalar: str) -> bool:
    return any(GIZLI.search(p) for p in parcalar if p)


def _olay_yaz(olay: dict[str, str]) -> None:
    yol = _depo()
    yol.parent.mkdir(parents=True, exist_ok=True)
    with yol.open("a", encoding="utf-8") as f:
        f.write(json.dumps(olay, ensure_ascii=False) + "\n")


def _tarih_dogrula(tarih_str: str | None) -> str:
    if tarih_str is None:
        return ortak.simdi().date().isoformat()
    return date.fromisoformat(tarih_str).isoformat()


def yukle() -> dict[str, Olgu]:
    """JSONL deposundan tüm olguları ve geçersizleştirme olaylarını yükler."""
    yol = _depo()
    if not yol.exists():
        return {}
    olgular: dict[str, Olgu] = {}
    for satir in yol.read_text(encoding="utf-8").splitlines():
        if not satir.strip():
            continue
        try:
            veri = json.loads(satir)
        except json.JSONDecodeError:
            continue
        if not isinstance(veri, dict):
            continue
        tur = veri.get("tur")
        if tur == "olgu":
            zorunlu = ("id", "konu", "metin", "baslangic", "kaynak", "yazan", "dogrulama", "eklenme")
            if not all(isinstance(veri.get(k), str) and veri.get(k) for k in zorunlu):
                continue
            oid = veri["id"]
            if oid not in olgular:
                olgular[oid] = Olgu(
                    id=oid,
                    konu=veri["konu"],
                    metin=veri["metin"],
                    baslangic=veri["baslangic"],
                    kaynak=veri["kaynak"],
                    yazan=veri["yazan"],
                    dogrulama=veri["dogrulama"],
                    eklenme=veri["eklenme"],
                )
        elif tur == "gecersiz":
            oid = veri.get("id")
            bitis = veri.get("bitis")
            neden = veri.get("neden")
            if isinstance(oid, str) and oid in olgular and isinstance(bitis, str) and bitis:
                olgular[oid].bitis = bitis
                olgular[oid].neden = str(neden) if neden is not None else None
    return olgular


def ekle(
    konu: str,
    metin: str,
    kaynak: str,
    yazan: str,
    dogrulama: str = "iddia",
    baslangic: str | None = None,
    ust_uste: bool = False,
) -> Olgu:
    """Yeni kaynaklı olgu ekler; gerekirse aynı konudaki aktifleri geçersizleştirir."""
    konu, metin = konu.strip(), metin.strip()
    kaynak, yazan = kaynak.strip(), yazan.strip()
    if not konu or not metin:
        raise ValueError("Konu ve metin boş olamaz.")
    if not kaynak or not yazan:
        raise ValueError("Kaynak ve yazan boş olamaz (kaynaksız hafıza yok).")
    if dogrulama not in ("dogrulandi", "iddia"):
        raise ValueError("dogrulama yalnız 'dogrulandi' veya 'iddia' olabilir.")
    if _gizli_var_mi(konu, metin, kaynak, yazan):
        raise ValueError("Gizli bilgi içeren metin kaydedilemez.")
    bas_str = _tarih_dogrula(baslangic)
    oid = _olgu_id(konu, metin)
    mevcut = yukle()
    if oid in mevcut:
        return mevcut[oid]
    eklenme = ortak.simdi().isoformat()
    yeni = Olgu(
        id=oid, konu=konu, metin=metin, baslangic=bas_str,
        kaynak=kaynak, yazan=yazan, dogrulama=dogrulama, eklenme=eklenme,
    )
    _olay_yaz({
        "tur": "olgu", "id": oid, "konu": konu, "metin": metin,
        "baslangic": bas_str, "kaynak": kaynak, "yazan": yazan,
        "dogrulama": dogrulama, "eklenme": eklenme,
    })
    if not ust_uste:
        konu_cf = konu.casefold()
        for eski in mevcut.values():
            if eski.konu.casefold() == konu_cf and eski.bitis is None:
                _olay_yaz({
                    "tur": "gecersiz", "id": eski.id,
                    "bitis": bas_str, "neden": oid, "eklenme": eklenme,
                })
    return yeni


def _gecersiz_yap(oid: str, bitis: str, neden: str) -> None:
    _olay_yaz({
        "tur": "gecersiz", "id": oid, "bitis": bitis,
        "neden": neden, "eklenme": ortak.simdi().isoformat(),
    })


def gecerli(konu: str | None = None, tarih: str | None = None) -> list[Olgu]:
    """Belirtilen tarihte (yoksa bugün) geçerli olan olguları döndürür."""
    hedef = _tarih_dogrula(tarih)
    konu_cf = konu.casefold() if konu is not None else None
    sonuc = [
        o for o in yukle().values()
        if o.baslangic <= hedef and (o.bitis is None or hedef < o.bitis)
        and (konu_cf is None or o.konu.casefold() == konu_cf)
    ]
    return sorted(sonuc, key=lambda o: (o.baslangic, o.eklenme))


def gecmis(konu: str) -> list[Olgu]:
    """Bir konuya ait tüm olguları (aktif ve geçmiş) başlangıç sırasıyla döndürür."""
    konu_cf = konu.casefold()
    sonuc = [o for o in yukle().values() if o.konu.casefold() == konu_cf]
    return sorted(sonuc, key=lambda o: (o.baslangic, o.eklenme))


def ara(sorgu: str) -> list[Olgu]:
    """Konu ve metin içinde tüm sorgu kelimelerini arar; aktifleri önce döndürür."""
    kelimeler = [k for k in sorgu.casefold().split() if k]
    if not kelimeler:
        return []
    eslesenler = [
        o for o in yukle().values()
        if all(k in f"{o.konu}\n{o.metin}".casefold() for k in kelimeler)
    ]
    return sorted(eslesenler, key=lambda o: (o.bitis is not None, o.baslangic, o.eklenme))


def alinti(o: Olgu) -> str:
    """Olguyu kaynaklı ve geçerlilik durumunu gösteren insan-okunur alıntıya çevirir."""
    durum = "doğrulandı" if o.dogrulama == "dogrulandi" else "iddia, doğrulanmadı"
    temel = f"{o.metin} — kaynak: {o.kaynak}, yazan: {o.yazan}, tarih: {o.baslangic}, {durum}"
    if o.bitis is not None:
        temel += f" [geçmiş: {o.baslangic} → {o.bitis}]"
    return temel


def _satir_ayristir(kart_baslik: str, satir: str, kaynak: str) -> list[tuple[str, str, str, str, bool, str | None]]:
    """Tek bir madde satırından (tarih, konu, metin, kaynak, eski_mi, ana_tarih) adayları üretir."""
    temiz_satir = satir.strip()
    eski_eslesmeler = list(_ESKI_ADIM_RE.finditer(temiz_satir))
    ana_satir = _ESKI_ADIM_RE.sub("", temiz_satir).strip()
    etiket_eslesme = _ETIKET_RE.match(temiz_satir)
    if etiket_eslesme:
        etiket = etiket_eslesme.group(1).strip()
        konu = f"{kart_baslik}/{etiket}" if etiket else kart_baslik
        ana_eslesme = _ETIKET_RE.match(ana_satir)
        ana_metin = (ana_eslesme.group(2) if ana_eslesme else ana_satir).strip()
    else:
        konu = kart_baslik
        ana_metin = ana_satir[2:].strip() if ana_satir.startswith("- ") else ana_satir
    ana_tarih = ortak.en_yeni_tarih(ana_satir)
    ana_tarih_str = ana_tarih.isoformat() if ana_tarih else None
    adaylar: list[tuple[str, str, str, str, bool, str | None]] = []
    if ana_tarih_str and ana_metin:
        adaylar.append((ana_tarih_str, konu, ana_metin, kaynak, False, None))
    for eslesme in eski_eslesmeler:
        parca = eslesme.group(1).strip()
        if not parca:
            continue
        eski_t = ortak.en_yeni_tarih(parca)
        eski_tarih_str = eski_t.isoformat() if eski_t else ana_tarih_str
        if eski_tarih_str:
            bitis_str = ana_tarih_str or eski_tarih_str
            adaylar.append((eski_tarih_str, konu, parca, kaynak, True, bitis_str))
    return adaylar


def ice_aktar_threads(yollar: Iterable[Path | str] | None = None) -> int:
    """Threads ve arşiv dosyalarındaki tarihli madde satırlarını zamansal grafiğe aktarır."""
    if yollar is None:
        hedefler = [ortak.THREADS, *sorted(ortak.ARSIV.glob("Threads-*.md"))]
    else:
        hedefler = [Path(y) for y in yollar]
    adaylar: list[tuple[str, int, str, str, str, bool, str | None]] = []
    sira = 0
    for yol in hedefler:
        if not yol.exists():
            continue
        try:
            kaynak = str(yol.relative_to(ortak.VAULT))
        except ValueError:
            kaynak = str(yol)
        kart_baslik: str | None = None
        for satir in yol.read_text(encoding="utf-8").splitlines():
            if satir.startswith("## "):
                kart_baslik = None
            elif satir.startswith("### "):
                kart_baslik = satir[4:].strip()
            elif kart_baslik and satir.lstrip().startswith("- "):
                for t, konu, metin, kay, eski_mi, bitis_str in _satir_ayristir(kart_baslik, satir, kaynak):
                    if not _gizli_var_mi(konu, metin, kay):
                        adaylar.append((t, sira, konu, metin, kay, eski_mi, bitis_str))
                        sira += 1
    adaylar.sort(key=lambda x: (x[0], x[1]))
    mevcut = yukle()
    eklenen = 0
    for t, _, konu, metin, kay, eski_mi, bitis_str in adaylar:
        oid = _olgu_id(konu, metin)
        if oid in mevcut:
            continue
        konu_cf = konu.casefold()
        aktifler = [o for o in mevcut.values() if o.konu.casefold() == konu_cf and o.bitis is None]
        if eski_mi:
            yeni = ekle(konu, metin, kay, "threads-ice-aktarim", "iddia", baslangic=t, ust_uste=True)
            bitis = bitis_str or t
            _gecersiz_yap(yeni.id, bitis, "eski adım")
            yeni.bitis, yeni.neden = bitis, "eski adım"
        else:
            daha_yeniler = [o for o in aktifler if o.baslangic > t]
            if daha_yeniler:
                hedef_aktif = min(daha_yeniler, key=lambda o: o.baslangic)
                yeni = ekle(konu, metin, kay, "threads-ice-aktarim", "iddia", baslangic=t, ust_uste=True)
                _gecersiz_yap(yeni.id, hedef_aktif.baslangic, hedef_aktif.id)
                yeni.bitis, yeni.neden = hedef_aktif.baslangic, hedef_aktif.id
            else:
                yeni = ekle(konu, metin, kay, "threads-ice-aktarim", "iddia", baslangic=t, ust_uste=False)
                for eski in aktifler:
                    eski.bitis, eski.neden = t, yeni.id
        mevcut[yeni.id] = yeni
        eklenen += 1
    return eklenen


def _varsayilan_yazan() -> str:
    return os.environ.get("HAFIZA_AJAN", "").strip() or "ajan"


def main(argv: list[str] | None = None) -> int:
    """zaman CLI giriş noktası."""
    parser = argparse.ArgumentParser(prog="hafiza zaman")
    sub = parser.add_subparsers(dest="komut", required=True)
    p_ekle = sub.add_parser("ekle")
    p_ekle.add_argument("--konu", required=True)
    p_ekle.add_argument("--metin", required=True)
    p_ekle.add_argument("--kaynak", required=True)
    p_ekle.add_argument("--yazan")
    p_ekle.add_argument("--dogrulandi", action="store_true")
    p_ekle.add_argument("--tarih")
    p_ekle.add_argument("--ust-uste", action="store_true")
    p_simdi = sub.add_parser("simdi")
    p_simdi.add_argument("konu", nargs="?")
    p_simdi.add_argument("--tarih")
    p_gecmis = sub.add_parser("gecmis")
    p_gecmis.add_argument("konu")
    p_ara = sub.add_parser("ara")
    p_ara.add_argument("sorgu", nargs="+")
    p_ice = sub.add_parser("ice-aktar")
    p_ice.add_argument("yollar", nargs="*")
    args = parser.parse_args(argv)
    try:
        if args.komut == "ekle":
            olgu = ekle(
                args.konu, args.metin, args.kaynak,
                args.yazan or _varsayilan_yazan(),
                "dogrulandi" if args.dogrulandi else "iddia",
                baslangic=args.tarih, ust_uste=args.ust_uste,
            )
            print(alinti(olgu))
        elif args.komut == "simdi":
            for o in gecerli(konu=args.konu, tarih=args.tarih):
                print(alinti(o))
        elif args.komut == "gecmis":
            for o in gecmis(args.konu):
                print(alinti(o))
        elif args.komut == "ara":
            for o in ara(" ".join(args.sorgu)):
                print(alinti(o))
        elif args.komut == "ice-aktar":
            sayi = ice_aktar_threads(args.yollar or None)
            print(f"{sayi} yeni olgu eklendi.")
    except ValueError as hata:
        print(f"Hata: {hata}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
