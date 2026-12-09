"""KAP 'Finansal Rapor' bildirimlerini (bilanco aciklama gun ve saati) toplar.
Kayit alanlari listede hazir: publishDate (saatli), stockCodes, year, period, modifyStatus.
Detay sayfasina gerek yok. kap_probe2.py ayni klasorde olmali.
Kullanim: python kap_bilanco_topla.py --bas 2025-01-01 --bit 2025-12-31 --out kap_bilanco_2025.csv
Yatirim tavsiyesi degildir."""
import argparse
import csv
import functools
import time
from collections import Counter
from datetime import date, timedelta

import requests

import kap_probe2 as kp

print = functools.partial(print, flush=True)

KOLONLAR = ["no", "yayin", "kod", "ad", "yil", "donem", "duzeltme", "ozet"]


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bas", default="2022-01-01")
    ap.add_argument("--bit", default="2022-12-31")
    ap.add_argument("--out", default="kap_bilanco.csv")
    ap.add_argument("--sure-dk", type=int, default=100)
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
    yazilan, hata = 0, 0
    aylar, donemler = Counter(), Counter()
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
                hata += 1
                continue
            for r in data:
                if kp.norm(r.get("subject", "")) != "finansal rapor":
                    continue
                kayit = {"no": r.get("disclosureIndex"), "yayin": r.get("publishDate", ""),
                         "kod": (r.get("stockCodes") or "").replace(" ", ""),
                         "ad": r.get("kapTitle", ""), "yil": r.get("year"), "donem": r.get("period"),
                         "duzeltme": r.get("modifyStatus") or "",
                         "ozet": (r.get("summary") or "").replace("\n", " ")}
                w.writerow(kayit)
                yazilan += 1
                aylar[iso[:7]] += 1
                donemler[(kayit["yil"], kayit["donem"])] += 1
            if n % 20 == 0:
                fh.flush()
                print(f"  {n}/{len(gunler)} gun ({iso}) yazilan {yazilan} gun_hata {hata} "
                      f"gecen {int((time.time() - t0) / 60)} dk")
    print(f"Bitti: yazilan {yazilan}, gun hatasi {hata} -> {args.out}")
    print("Aylara gore:", dict(sorted(aylar.items())))
    print("Yil/donem:", dict(sorted(donemler.items(), key=lambda x: str(x[0]))))


if __name__ == "__main__":
    main()
