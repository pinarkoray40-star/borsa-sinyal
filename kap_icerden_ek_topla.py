"""KAP MKK 'Pay Alim Satim Bildirimi' (kodsuz, kisi/kurum bildirimleri) toplayici.
Her kayit icin: bildirim sayfasi (Ilgili Sirketler = hisse kodu, Aciklamalar = bildiren) + ek PDF metni.
Bank of America bildirimleri (gurultu) icin ek indirilmez, sadece isaretlenir.
Kullanim: python kap_icerden_ek_topla.py --bas 2024-01-01 --bit 2024-12-31 --out kap_ek_2024.csv
kap_probe2.py ve kap_pdf_probe.py ayni klasorde olmali. Yatirim tavsiyesi degildir."""
import argparse
import csv
import functools
import logging
import re
import time
from collections import Counter
from datetime import date, timedelta

import requests

import kap_probe2 as kp
from kap_pdf_probe import duz, pdf_metin

logging.disable(logging.CRITICAL)
print = functools.partial(print, flush=True)

KOLONLAR = ["no", "yayin", "ilgili", "bildiren", "bofa", "ek_sayi", "ek_uzun", "metin"]
MAX_METIN = 4000


def gun_al(s, iso, durum):
    son = ""
    for deneme in range(1, 7):
        junk = []
        data = kp.fetch_window(s, iso, iso, junk)
        if data is not None:
            return data
        son = junk[-1] if junk else ""
        if "429" in son:
            durum["bekle"] = min(durum["bekle"] + 0.5, 4.0)
            time.sleep(30 * deneme)
        else:
            time.sleep(3.0 * deneme)
    print(f"  {iso}: gun alinamadi {son}")
    return None


def get(s, url, durum, tekrar=3):
    for d in range(1, tekrar + 1):
        try:
            r = s.get(url, timeout=45)
        except Exception:  # noqa: BLE001
            time.sleep(3 * d)
            continue
        if r.status_code == 429:
            durum["bekle"] = min(durum["bekle"] + 0.5, 4.0)
            time.sleep(30 * d)
            continue
        if r.status_code == 200:
            return r
        time.sleep(2 * d)
    return None


def sayfa_ayrisir(ham):
    """(ilgili hisse kodlari, bildiren ozeti, ek yollari)"""
    sat = duz(ham)
    ilgili, bildiren = [], ""
    for i, x in enumerate(sat):
        nx = kp.norm(x)
        if nx.startswith("ilgili sirketler") and not ilgili:
            kalan = x.split("irketler", 1)[-1]
            ilgili = [k for k in re.findall(r"\b[A-Z][A-Z0-9]{2,5}\b", kalan)]
        if nx == "aciklamalar" and not bildiren:
            bildiren = re.sub(r"\s+", " ", " ".join(sat[i + 1:i + 4]))[:400]
    ekler = sorted(set(re.findall(r"/tr/api/file/download/[0-9a-fA-F]+", ham)))
    return ilgili, bildiren, ekler


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bas", default="2024-01-01")
    ap.add_argument("--bit", default="2024-12-31")
    ap.add_argument("--out", default="kap_ek.csv")
    ap.add_argument("--sure-dk", type=int, default=150)
    ap.add_argument("--sadece-liste", action="store_true",
                    help="sayfa/ek indirme yok; sadece no -> relatedStocks eslemesi (hizli)")
    args = ap.parse_args()

    s = requests.Session()
    s.headers.update({"User-Agent": kp.UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    try:
        s.get(kp.PAGE_URL, timeout=30)
    except Exception as e:  # noqa: BLE001
        print("sayfa hata", e)

    bas, bit = date.fromisoformat(args.bas), date.fromisoformat(args.bit)
    gunler, d = [], bit
    while d >= bas:
        gunler.append(d)
        d -= timedelta(days=1)
    print(f"gun: {len(gunler)} ({args.bas} .. {args.bit})")

    t0 = time.time()
    durum = {"bekle": 1.1}
    toplam = bofa = ekli = metinli = hata_gun = hata_kayit = 0
    aylar = Counter()
    with open(args.out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=KOLONLAR)
        w.writeheader()
        for n, g in enumerate(gunler, 1):
            if time.time() - t0 > args.sure_dk * 60:
                print(f"SURE LIMITI: {n - 1}/{len(gunler)} gun, son tarih {gunler[n - 2]}")
                break
            time.sleep(durum["bekle"])
            iso = g.isoformat()
            data = gun_al(s, iso, durum)
            if data is None:
                hata_gun += 1
                continue
            for r in data:
                if kp.norm(r.get("subject", "")) != "pay alim satim bildirimi":
                    continue
                if str(r.get("stockCodes") or "").strip():
                    continue
                idx = r.get("disclosureIndex")
                kodlar = re.findall(r"[A-Z][A-Z0-9]{2,5}", str(r.get("relatedStocks") or ""))
                if args.sadece_liste:
                    w.writerow({"no": idx, "yayin": r.get("publishDate", ""), "ilgili": ",".join(kodlar),
                                "bildiren": "", "bofa": 0, "ek_sayi": 0, "ek_uzun": 0, "metin": ""})
                    toplam += 1
                    aylar[iso[:7]] += 1
                    continue
                time.sleep(durum["bekle"])
                resp = get(s, f"https://www.kap.org.tr/tr/Bildirim/{idx}", durum)
                if resp is None:
                    hata_kayit += 1
                    continue
                ilgili, bildiren, ekler = sayfa_ayrisir(resp.text)
                if kodlar:
                    ilgili = kodlar
                kayit = {"no": idx, "yayin": r.get("publishDate", ""), "ilgili": ",".join(ilgili),
                         "bildiren": bildiren, "bofa": 0, "ek_sayi": len(ekler), "ek_uzun": 0, "metin": ""}
                toplam += 1
                aylar[iso[:7]] += 1
                if "bank of america" in bildiren.lower():
                    kayit["bofa"] = 1
                    bofa += 1
                elif ekler:
                    time.sleep(durum["bekle"])
                    rr = get(s, "https://www.kap.org.tr" + ekler[0], durum)
                    if rr is not None:
                        ekli += 1
                        t = pdf_metin(rr.content)
                        t = re.sub(r"[ \t]+", " ", t)
                        t = re.sub(r"\s*\n\s*", " / ", t).strip()
                        kayit["ek_uzun"] = len(t)
                        kayit["metin"] = t[:MAX_METIN]
                        if len(t) >= 50:
                            metinli += 1
                w.writerow(kayit)
            if n % 10 == 0:
                fh.flush()
                print(f"  {n}/{len(gunler)} gun ({iso}) kayit {toplam} bofa {bofa} ekli {ekli} metinli {metinli} "
                      f"gun_hata {hata_gun} kayit_hata {hata_kayit} gecen {int((time.time() - t0) / 60)} dk")
    print(f"Bitti: kayit {toplam}, bofa {bofa}, ekli {ekli}, metinli {metinli}, gun hatasi {hata_gun}, "
          f"kayit hatasi {hata_kayit} -> {args.out}")
    print("Aylara gore:", dict(sorted(aylar.items())))


if __name__ == "__main__":
    main()
