"""Fon Radari teshis: okunamayan / eksik / eki bulunamayan hisse yogun fon raporlarindan
her sirket ve hata turu icin bir ornek indirir, fon_hata/ klasorune kaydeder.
fon_topla.py, kap_probe2.py ve fon_veri/ ayni yerde olmali. Yatirim tavsiyesi degildir."""
import csv
import glob
import os
import re

import requests

import fon_topla as ft
import kap_probe2 as kp

CIKTI = "fon_hata"


def ornek_sec():
    secilen = {}   # (sirket, durum) -> en yeni satir
    for yol in sorted(glob.glob("fon_veri/*_durum.csv")):
        with open(yol, encoding="utf-8") as f:
            for s in csv.DictReader(f):
                if s["durum"] == "tamam" or "HİSSE SENEDİ YOĞUN" not in s["unvan"]:
                    continue
                sirket = kp.norm(s["unvan"]).split(" portfoy")[0].split(" pys")[0].strip()
                secilen[(sirket, s["durum"])] = s
    return secilen


def kaydet(ad, veri):
    with open(os.path.join(CIKTI, ad), "wb") as f:
        f.write(veri)


def incele(s, idx, ad):
    r = ft.istek(s, "GET", f"{kp.BASE}/tr/Bildirim/{idx}")
    if r is None:
        return "sayfa indirilemedi"
    linkler = sorted(set(re.findall(r"/tr/api/file/download/[0-9a-fA-F]+", r.text)))
    if not linkler:
        izler = [r.text[max(0, m.start() - 150):m.end() + 150]
                 for m in re.finditer(r"(?i)\.pdf|\.xlsx?|file/", r.text)][:15]
        kaydet(f"{ad}_sayfa.txt", ("\n----\n".join(izler) or r.text[:5000]).encode("utf-8"))
        return f"ek linki yok (sayfa {len(r.text)} karakter)"
    notlar = [f"{len(linkler)} ek"]
    for n, u in enumerate(linkler[:4], 1):
        e = ft.istek(s, "GET", kp.BASE + u)
        if e is None:
            notlar.append(f"ek{n}: indirilemedi")
            continue
        bas = e.content.find(b"%PDF", 0, 2048)
        if bas < 0:
            notlar.append(f"ek{n}: PDF degil {e.content[:60]!r}")
            continue
        pdf = e.content[bas:]
        try:
            metin = ft.pdf_metin(pdf)
            hisse, toplam = ft.oku(metin)
        except Exception as hata:  # noqa: BLE001
            notlar.append(f"ek{n}: acilmadi {type(hata).__name__}")
            continue
        kaydet(f"{ad}_ek{n}.txt", metin[:150000].encode("utf-8"))
        if len(pdf) < 1_000_000:
            kaydet(f"{ad}_ek{n}.pdf", pdf)
        notlar.append(f"ek{n}: {len(metin)} karakter, {len(hisse)} hisse, {ft.kontrol(hisse, toplam)}")
    return "; ".join(notlar)


def main():
    os.makedirs(CIKTI, exist_ok=True)
    s = requests.Session()
    s.headers.update({"User-Agent": kp.UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    ft.istek(s, "GET", kp.PAGE_URL)
    ozet = []
    for (sirket, durum), satir in sorted(ornek_sec().items()):
        idx = satir["bildirim"]
        ad = f"{sirket.replace(' ', '_')}_{durum.replace(' ', '_')}_{idx}"
        sonuc = f"{sirket} | {durum} | {satir['donem']} {satir['fon']} {idx} | {incele(s, idx, ad)}"
        print(sonuc, flush=True)
        ozet.append(sonuc)
        kaydet("ozet.txt", "\n".join(ozet).encode("utf-8"))
    print("BITTI", len(ozet))


if __name__ == "__main__":
    main()
