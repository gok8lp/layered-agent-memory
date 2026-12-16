"""Kademeli açığa çıkarma: açılışta hafif hafıza haritası, istenince tam kart."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import ortak
import puan
import ram

GIZLI = ortak.GIZLI
_ADIM_RE = re.compile(
    r"(?:sonrak[iİı]\s+ad[ıi]m|aç[ıi]k|s[ıi]radak[iİı]|kalan)\s*(?:\([^)\n]*\))?\s*:\s*(.+)",
    re.IGNORECASE,
)
_DURUM_RE = re.compile(
    r"^\s*-?\s*durum\s*(?:\([^)\n]*\))?\s*:\s*(.+)",
    re.IGNORECASE | re.MULTILINE,
)


def _kucult(metin: str) -> str:
    """Türkçe 'İ'.casefold() -> 'i\\u0307' birleşik noktasını temizler."""
    return metin.casefold().replace("\u0307", "")


def _gizli_satir_temizle(metin: str) -> str:
    """Gizli kalıpla eşleşen satırları çıktının dışında bırakır."""
    return "\n".join(s for s in metin.splitlines() if not GIZLI.search(s)).strip()


def _siradaki_adim(govde: str) -> str:
    """Kart gövdesinden en güncel sıradaki adım/durum cümlesini çıkarır."""
    temiz = "\n".join(s.replace("**", "") for s in govde.splitlines() if not GIZLI.search(s))
    eslesme = _ADIM_RE.search(temiz) or _DURUM_RE.search(temiz)
    if eslesme:
        ham = eslesme.group(1).strip()
        ham = re.split(r"(?<=[.!?])\s+", ham, maxsplit=1)[0]
    else:
        satirlar = [s.strip().lstrip("- ").strip() for s in temiz.splitlines() if s.strip()]
        ham = satirlar[0] if satirlar else ""
    adim = " ".join(ham.replace("**", "").split())
    if len(adim) > 110:
        adim = adim[:107].rstrip() + "..."
    return adim


def harita(butce: int = 1400) -> str:
    """Puan sırasıyla bütçe içine sığan kısa hafıza haritası üretir."""
    baslik = 'Hafıza haritası (puan sırası; ayrıntı: `hafiza ac "<başlık parçası>"`)'
    if butce <= 0:
        return ""
    if butce <= len(baslik):
        return baslik[:butce]
    if not ortak.TOPICS.is_file():
        return baslik

    _, kartlar, _ = ortak.kartlari_ayir(ortak.TOPICS.read_text(encoding="utf-8"))
    kartlar = [k for k in kartlar if not GIZLI.search(k.baslik)]
    if not kartlar:
        return baslik

    bugun = ortak.simdi().date()
    kullanimlar = puan.kullanim_say([k.baslik for k in kartlar])
    sirali = sorted(
        (
            (idx, k, puan.kart_puani(k, bugun, kullanimlar.get(k.baslik, 0)))
            for idx, k in enumerate(kartlar)
        ),
        key=lambda x: (-x[2], x[0]),
    )

    satirlar = [baslik]
    toplam = len(baslik)
    tam_mod = True
    for i, (_, kart, skor) in enumerate(sirali):
        kalan_sonra = len(sirali) - i - 1
        ek_rezerv = len(f"\n+{kalan_sonra} konu daha") if kalan_sonra > 0 else 0
        tam_satir = f"- {kart.baslik} [{skor:.3f}] → {_siradaki_adim(kart.govde)}"
        kisa_satir = f"- {kart.baslik}"
        if tam_mod and toplam + 1 + len(tam_satir) + ek_rezerv <= butce:
            satirlar.append(tam_satir)
            toplam += 1 + len(tam_satir)
        else:
            tam_mod = False
            if toplam + 1 + len(kisa_satir) + ek_rezerv <= butce:
                satirlar.append(kisa_satir)
                toplam += 1 + len(kisa_satir)
            else:
                kalan_not = f"+{len(sirali) - i} konu daha"
                if toplam + 1 + len(kalan_not) <= butce:
                    satirlar.append(kalan_not)
                break
    return "\n".join(satirlar)


def _arsiv_ara(aranan: str) -> list[str]:
    """Arşiv markdown dosyalarında ## / ### başlıklı eşleşen bölümleri toplar."""
    if not ortak.ARSIV.is_dir():
        return []
    bulunan: list[str] = []
    for yol in sorted(ortak.ARSIV.glob("*.md")):
        satirlar = yol.read_text(encoding="utf-8", errors="ignore").splitlines()
        i = 0
        while i < len(satirlar):
            satir = satirlar[i]
            if satir.startswith("## ") or satir.startswith("### "):
                seviye = 2 if satir.startswith("## ") else 3
                baslik_metni = satir[seviye + 1 :].strip()
                if not GIZLI.search(baslik_metni) and aranan in _kucult(baslik_metni):
                    j = i + 1
                    while j < len(satirlar):
                        if satirlar[j].startswith("## ") or (seviye == 3 and satirlar[j].startswith("### ")):
                            break
                        j += 1
                    bolum = _gizli_satir_temizle("\n".join(satirlar[i:j]))
                    if bolum:
                        bulunan.append(f"[{yol.name}]\n{bolum}")
                    i = j
                    continue
            i += 1
    return bulunan


def ac(parca: str) -> str:
    """Konu dosyasında ya da Arşiv'de başlığı eşleşen kartların tam metnini döndürür."""
    aranan = _kucult(parca.strip())
    if not aranan:
        return "bulunamadı"

    if ortak.TOPICS.is_file():
        _, kartlar, _ = ortak.kartlari_ayir(ortak.TOPICS.read_text(encoding="utf-8"))
        eslesen = [
            _gizli_satir_temizle(k.metin())
            for k in kartlar
            if not GIZLI.search(k.baslik) and aranan in _kucult(k.baslik)
        ]
        eslesen = [m for m in eslesen if m]
        if eslesen:
            return "\n\n".join(eslesen)

    arsiv_eslesen = _arsiv_ara(aranan)
    if arsiv_eslesen:
        return "\n\n".join(arsiv_eslesen)
    return "bulunamadı"


def main(argv: list[str] | None = None) -> int:
    """acilis CLI giriş noktası (`acilis` ve `ac` alt akışı)."""
    arg_list = list(sys.argv[1:] if argv is None else argv)
    if arg_list and arg_list[0] == "ac":
        p_ac = argparse.ArgumentParser(prog="hafiza ac")
        p_ac.add_argument("parca", nargs="+")
        args = p_ac.parse_args(arg_list[1:])
        print(ac(" ".join(args.parca)))
        return 0

    parser = argparse.ArgumentParser(prog="hafiza acilis")
    parser.add_argument("--hook", choices=("claude", "duz"), default="duz")
    parser.add_argument("--butce", type=int, default=1400)
    try:
        args = parser.parse_args(arg_list)
        metin = harita(butce=args.butce)
        try:
            uyari = ram.uyari()
        except Exception:
            uyari = ""
        if uyari:
            metin = f"{metin}\n{uyari}" if metin else uyari
        try:
            import ders  # kendini geliştiren döngü: bekleyen düzeltme adaylarını göster

            bekleyen = ders.sayi()
        except Exception:
            bekleyen = 0
        if bekleyen:
            metin += f"\nDers adayı: {bekleyen} bekliyor → `hafiza ders liste`, sonra kabul/reddet."
        if args.hook == "claude":
            cikti = {
                "hookSpecificOutput": {
                    "hookEventName": "SessionStart",
                    "additionalContext": metin,
                }
            }
            print(json.dumps(cikti, ensure_ascii=False))
        else:
            print(metin)
    except Exception:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
