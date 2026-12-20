"""KAP "Ozel Durum Aciklamasi (Genel)" kesfi.

Son ~60 gunun hafta ici gunlerini tarar, konusu ozel durum aciklamasi olan kayitlari toplar ve sunlari yazar:
- liste kaydindaki "summary" ne kadar bilgili (konuyla ayni mi, uzunluk dagilimi, en sik tekrar edenler)
- rastgele 40 ozet ornegi (hisse kodu + ozet)
- ek (attachment) orani
- birkac kaydin PDF metni (liste ozeti yetersizse detay metni cikiyor mu)
kap_probe2 ile ayni altyapi; ayni klasorde olmali.
Kullanim: python kap_ozel_probe.py [--bas 2026-10-01 --bit 2026-12-18] [--sure-dk 40]
Yatirim tavsiyesi degildir.
"""
import argparse
import csv
import functools
import io
import random
import re
import time
from collections import Counter
from datetime import date, timedelta

import requests

import kap_probe2 as kp

print = functools.partial(print, flush=True)

PDF_URL = "https://www.kap.org.tr/tr/api/BildirimPdf/{}"
ANAHTAR = "ozel durum aciklamasi"


def konu_uyar(r):
    return ANAHTAR in kp.norm(r.get("subject") or "")


def gun_al(s, iso, durum):
    for deneme in range(1, 7):
        junk = []
        data = kp.fetch_window(s, iso, iso, junk)
        if data is not None:
            return data, ""
        son = junk[-1] if junk else ""
        if "429" in son:
            durum["bekle"] = min(durum["bekle"] + 0.5, 4.0)
            durum["n429"] += 1
            time.sleep(30 * deneme)
        else:
            time.sleep(3.0 * deneme)
    return None, son


def yuzdelik(liste, p):
    if not liste:
        return 0
    liste = sorted(liste)
    i = min(len(liste) - 1, int(round(p * (len(liste) - 1))))
    return liste[i]


def pdf_metin(s, no):
    try:
        resp = s.get(PDF_URL.format(no), timeout=60)
    except Exception as exc:  # noqa: BLE001
        return f"ISTEK HATASI {type(exc).__name__}: {exc}"
    tip = resp.headers.get("Content-Type", "")
    if resp.status_code != 200:
        return f"HTTP {resp.status_code} {tip}"
    try:
        from pypdf import PdfReader
        rd = PdfReader(io.BytesIO(resp.content))
        metin = " ".join((p.extract_text() or "") for p in rd.pages[:2])
        metin = re.sub(r"\s+", " ", metin).strip()
        return f"PDF {len(resp.content)} bayt, {len(rd.pages)} sayfa, metin {len(metin)} karakter: {metin[:600]}"
    except Exception as exc:  # noqa: BLE001
        return f"PDF AYRISTIRMA HATASI {type(exc).__name__}: {exc} ({tip}, {len(resp.content)} bayt)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bas", type=str, default=None)
    ap.add_argument("--bit", type=str, default=None)
    ap.add_argument("--sure-dk", type=int, default=40)
    ap.add_argument("--pdf-n", type=int, default=6)
    args = ap.parse_args()

    bit = date.fromisoformat(args.bit) if args.bit else date.today() - timedelta(days=1)
    bas = date.fromisoformat(args.bas) if args.bas else bit - timedelta(days=60)

    s = requests.Session()
    s.headers.update({"User-Agent": kp.UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    try:
        s.get(kp.PAGE_URL, timeout=30)
    except Exception as exc:  # noqa: BLE001
        print(f"Sayfa istegi hata verdi (devam): {type(exc).__name__}: {exc}")

    gunler, d = [], bas
    while d <= bit:
        if d.weekday() < 5:
            gunler.append(d)
        d += timedelta(days=1)
    print(f"taranacak gun {len(gunler)} ({bas} .. {bit})")

    t0 = time.time()
    durum = {"bekle": 1.5, "n429": 0}
    toplam, hata = 0, 0
    kayitlar = []
    konular = Counter()
    for n, g in enumerate(gunler, 1):
        if time.time() - t0 > args.sure_dk * 60:
            print(f"SURE LIMITI: {n - 1}/{len(gunler)} gun tarandi")
            break
        time.sleep(durum["bekle"])
        iso = g.isoformat()
        data, son = gun_al(s, iso, durum)
        if data is None:
            hata += 1
            print(f"  {iso}: alinamadi {son}")
            continue
        toplam += len(data)
        for r in data:
            if not konu_uyar(r):
                continue
            konular[(r.get("subject") or "").strip()] += 1
            kayitlar.append({
                "yayin": r.get("publishDate", ""),
                "kodlar": r.get("stockCodes", ""),
                "ilgili": r.get("relatedStocks", ""),
                "ad": r.get("kapTitle", ""),
                "konu": (r.get("subject") or "").strip(),
                "ozet": (r.get("summary") or "").replace("\n", " ").strip(),
                "ek": r.get("attachmentCount", ""),
                "duzeltme": r.get("modifyStatus", ""),
                "no": r.get("disclosureIndex", ""),
            })
        if n % 20 == 0:
            print(f"  {n}/{len(gunler)} gun ({iso}), tarandi {toplam}, uyan {len(kayitlar)}, hata {hata}, "
                  f"429 {durum['n429']}, gecen {int((time.time() - t0) / 60)} dk")

    cikti = "ozel_probe_kayit.csv"
    with open(cikti, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=["yayin", "kodlar", "ilgili", "ad", "konu", "ozet", "ek", "duzeltme", "no"])
        w.writeheader()
        w.writerows(kayitlar)

    print(f"\nBitti: {toplam} kayit tarandi, ozel durum {len(kayitlar)}, alinamayan gun {hata} -> {cikti}")
    print("\nKonu basliklari:")
    for k, v in konular.most_common():
        print(f"  {v} x {k}")
    if not kayitlar:
        return

    # 1) ozet ne kadar bilgili
    uz = [len(k["ozet"]) for k in kayitlar]
    bos = sum(1 for k in kayitlar if not k["ozet"])
    ayni = sum(1 for k in kayitlar if k["ozet"] and kp.norm(k["ozet"]) == kp.norm(k["konu"]))
    bilgili = [k for k in kayitlar if len(k["ozet"]) >= 40 and kp.norm(k["ozet"]) != kp.norm(k["konu"])]
    print(f"\nOzet uzunlugu: medyan {yuzdelik(uz, 0.5)}, %25 {yuzdelik(uz, 0.25)}, %75 {yuzdelik(uz, 0.75)}, "
          f"%90 {yuzdelik(uz, 0.9)}, en uzun {max(uz)}")
    print(f"Ozeti bos {bos} ({100 * bos / len(kayitlar):.0f}%), konuyla ayni {ayni} ({100 * ayni / len(kayitlar):.0f}%), "
          f"bilgili (>=40 karakter) {len(bilgili)} ({100 * len(bilgili) / len(kayitlar):.0f}%)")

    # 2) ek orani
    ekli = sum(1 for k in kayitlar if str(k["ek"]).strip() not in ("", "0", "None"))
    print(f"Ekli kayit {ekli} ({100 * ekli / len(kayitlar):.0f}%)")

    # 3) en sik tekrar eden ozetler
    print("\nEn sik tekrar eden ozetler (ilk 15):")
    for ozet, v in Counter(k["ozet"] for k in kayitlar).most_common(15):
        print(f"  {v} x {ozet[:120]}")

    # 4) rastgele ornekler
    random.seed(7)
    ornek = random.sample(kayitlar, min(40, len(kayitlar)))
    print("\nRastgele 40 ornek (yayin | kod | ek | ozet):")
    for k in ornek:
        print(f"  {k['yayin'][:16]} | {k['kodlar'] or k['ilgili']} | ek {k['ek']} | {k['ozet'][:220]}")

    # 5) PDF testi
    kisa = [k for k in kayitlar if k not in bilgili and k["no"]]
    uzun = [k for k in bilgili if k["no"]]
    secim = random.sample(kisa, min(args.pdf_n - 2, len(kisa))) + random.sample(uzun, min(2, len(uzun)))
    print(f"\nPDF testi ({len(secim)} kayit):")
    for k in secim:
        time.sleep(1.5)
        print(f"\n  no {k['no']} | {k['kodlar'] or k['ilgili']} | liste ozeti: {k['ozet'][:100]}")
        print(f"  -> {pdf_metin(s, k['no'])}")


if __name__ == "__main__":
    main()
