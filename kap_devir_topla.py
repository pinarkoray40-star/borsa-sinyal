"""KAP'ta pay alim teklifi / zorunlu pay alim / gonullu pay alim bildirimlerini toplar.

Konu veya ozette anahtar gecen tum kayitlari (liste alanlari) yazar:
no, yayin, kod, ilgili, ad, ozet, konu, sinif, durum, anahtar.
Detay sayfasina girmez, hizlidir. Olay testi icin hedef sirket kodu ve yayin zamani yeterli.

Kullanim: python kap_devir_topla.py --bas 2025-01-01 --bit 2025-12-31 --out kap_devir_2025.csv
kap_probe2 ayni klasorde olmali. Yatirim tavsiyesi degildir."""
import argparse
import csv
import functools
import time
from datetime import date, timedelta

import requests

import kap_probe2 as kp

print = functools.partial(print, flush=True)

ANAHTARLAR = ("pay alim teklifi", "zorunlu pay", "gonullu pay")
KOLONLAR = ["no", "yayin", "kod", "ilgili", "ad", "ozet", "konu", "sinif", "durum", "anahtar"]


def bulunan(r):
    metin = kp.norm((r.get("subject") or "") + " " + (r.get("summary") or ""))
    return [a for a in ANAHTARLAR if a in metin]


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
            durum["n429"] += 1
            time.sleep(30 * deneme)
        else:
            time.sleep(3.0 * deneme)
    print(f"  {iso}: gun alinamadi {son}")
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bas", default="2025-01-01")
    ap.add_argument("--bit", default="2025-12-31")
    ap.add_argument("--out", default="kap_devir_olay.csv")
    ap.add_argument("--sure-dk", type=int, default=100)
    args = ap.parse_args()

    s = requests.Session()
    s.headers.update({"User-Agent": kp.UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    try:
        s.get(kp.PAGE_URL, timeout=30)
    except Exception as exc:  # noqa: BLE001
        print(f"Sayfa istegi hata verdi (devam): {type(exc).__name__}: {exc}")

    bas, bit = date.fromisoformat(args.bas), date.fromisoformat(args.bit)
    gunler, d = [], bit
    while d >= bas:
        if d.weekday() < 5:
            gunler.append(d)
        d -= timedelta(days=1)
    print(f"gun: {len(gunler)} ({args.bas} .. {args.bit})")

    t0 = time.time()
    durum = {"bekle": 1.2, "n429": 0}
    toplam, yazilan, hata = 0, 0, 0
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
            toplam += len(data)
            for r in data:
                b = bulunan(r)
                if not b:
                    continue
                w.writerow({
                    "no": r.get("disclosureIndex", ""),
                    "yayin": r.get("publishDate", ""),
                    "kod": (r.get("stockCodes") or "").replace(" ", ""),
                    "ilgili": str(r.get("relatedStocks") or "").replace(" ", ""),
                    "ad": r.get("kapTitle", ""),
                    "ozet": (r.get("summary") or "").replace("\n", " "),
                    "konu": (r.get("subject") or "").strip(),
                    "sinif": r.get("disclosureClass", ""),
                    "durum": r.get("modifyStatus", ""),
                    "anahtar": "|".join(b),
                })
                yazilan += 1
            if n % 20 == 0:
                fh.flush()
                print(f"  {n}/{len(gunler)} gun ({iso}) taranan {toplam} yazilan {yazilan} gun_hata {hata} "
                      f"429 {durum['n429']} gecen {int((time.time() - t0) / 60)} dk")
    print(f"Bitti: taranan {toplam}, yazilan {yazilan}, gun hatasi {hata} -> {args.out}")


if __name__ == "__main__":
    main()
