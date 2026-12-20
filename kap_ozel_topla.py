"""KAP'ta "Ozel Durum Aciklamasi (Genel)" bildirimlerini toplar.

Bir yilin hafta ici gunlerini gun gun tarar, konusu ozel durum aciklamasi olan kayitlari
kap_ozel_<yil>.csv dosyasina yazar. kap_probe2 ile ayni altyapi; ayni klasorde olmali.
"baslik" kolonu liste kaydindaki ozet (genelde bildirimin basligi); "etiket" kolonu
BIAS 2 kat net aktif deger gibi yatirim ortakligi gurultusunu isaretler (bias2x).
Kullanim: python kap_ozel_topla.py --yil 2026 [--sure-dk 85]
Yatirim tavsiyesi degildir.
"""
import argparse
import csv
import functools
import time
from collections import Counter
from datetime import date, timedelta

import requests

import kap_probe2 as kp

print = functools.partial(print, flush=True)

ANAHTAR = "ozel durum aciklamasi"


def konu_uyar(r):
    return ANAHTAR in kp.norm(r.get("subject") or "")


def etiket(baslik):
    n = kp.norm(baslik or "")
    if "net aktif deger" in n and ("2 kat" in n or "2 katini" in n):
        return "bias2x"
    return ""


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--yil", type=int, required=True)
    ap.add_argument("--sure-dk", type=int, default=85)
    args = ap.parse_args()

    bas = date(args.yil, 1, 1)
    bit = min(date(args.yil, 12, 31), date.today() - timedelta(days=1))
    out = f"kap_ozel_{args.yil}.csv"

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
    print(f"yil {args.yil}: taranacak gun {len(gunler)} ({bas} .. {bit})")

    t0 = time.time()
    toplam, yazilan, hata = 0, 0, 0
    etiketler = Counter()
    durum = {"bekle": 1.5, "n429": 0}
    with open(out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["yayin", "kodlar", "ilgili", "ad", "baslik", "etiket", "duzeltme", "ek", "no"])
        for n, g in enumerate(gunler, 1):
            if time.time() - t0 > args.sure_dk * 60:
                print(f"SURE LIMITI: {n - 1}/{len(gunler)} gun tarandi, son tarih {gunler[n - 2]}")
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
                baslik = (r.get("summary") or "").replace("\n", " ").strip()
                et = etiket(baslik)
                etiketler[et or "diger"] += 1
                w.writerow([r.get("publishDate", ""), r.get("stockCodes", ""), r.get("relatedStocks", ""),
                            r.get("kapTitle", ""), baslik, et,
                            r.get("modifyStatus", ""), r.get("attachmentCount", ""),
                            r.get("disclosureIndex", "")])
                yazilan += 1
            fh.flush()
            if n % 25 == 0:
                print(f"  {n}/{len(gunler)} gun ({iso}), toplam {toplam} kayit, uyan {yazilan}, hata {hata}, "
                      f"429 {durum['n429']}, gecen {int((time.time() - t0) / 60)} dk")

    print(f"\nBitti yil {args.yil}: {toplam} kayit tarandi, uyan {yazilan}, alinamayan gun {hata} -> {out}")
    for k, v in etiketler.most_common():
        print(f"  {v} x {k}")


if __name__ == "__main__":
    main()
