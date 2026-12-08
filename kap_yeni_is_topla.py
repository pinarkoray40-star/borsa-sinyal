"""KAP 'Yeni İş İlişkisi' bildirimlerini toplar (tarih, hisse, özet). Detay sayfası açmaz.
Topla    : python kap_yeni_is_topla.py --bas 2025-01-01 --bit 2025-12-31 --out parca_2025.csv
Birleştir: python kap_yeni_is_topla.py --birlestir parcalar --out kap_yeni_is.csv
kap_probe2.py ve kap_karpayi_probe.py aynı klasörde olmalı. Yatırım tavsiyesi değildir."""
import argparse
import csv
import functools
import glob
import time
from collections import Counter
from datetime import date, timedelta

import requests

import kap_karpayi_probe as KP
import kap_probe2 as kp

print = functools.partial(print, flush=True)

ANAHTARLAR = ("yeni is iliskisi", "ihale")
KOLONLAR = ["yayin", "kod", "ad", "konu", "ozet", "no", "alinamayan_gun"]


def topla(args):
    s = requests.Session()
    s.headers.update({"User-Agent": kp.UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    try:
        s.get(kp.PAGE_URL, timeout=30)
    except Exception as exc:  # noqa: BLE001
        print("sayfa hata", exc)
    d, bit = date.fromisoformat(args.bas), date.fromisoformat(args.bit)
    gunler = []
    while d <= bit:
        gunler.append(d.isoformat())
        d += timedelta(days=1)
    t0, durum, n_kayit, hata = time.time(), {"bekle": 1.5, "n429": 0}, 0, 0
    with open(args.out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=KOLONLAR)
        w.writeheader()
        for n, iso in enumerate(gunler, 1):
            if time.time() - t0 > args.sure_dk * 60:
                print(f"SÜRE LİMİTİ: {len(gunler) - n + 1} gün alınamadı")
                for g in gunler[n - 1:]:
                    w.writerow({"alinamayan_gun": g})
                break
            time.sleep(durum["bekle"])
            data, son = KP.gun_al(s, iso, durum)
            if data is None:
                hata += 1
                w.writerow({"alinamayan_gun": iso})
                print(f"  {iso}: alınamadı {son}")
                continue
            for r in data:
                konu = (r.get("subject") or "").strip()
                if not any(a in kp.norm(konu) for a in ANAHTARLAR):
                    continue
                w.writerow({"yayin": r.get("publishDate", ""), "kod": (r.get("stockCodes") or "").replace(" ", ""),
                            "ad": r.get("kapTitle", ""), "konu": konu,
                            "ozet": (r.get("summary") or "").replace("\n", " "), "no": r.get("disclosureIndex", "")})
                n_kayit += 1
            if n % 25 == 0:
                fh.flush()
                print(f"  {n}/{len(gunler)} gün, kayıt {n_kayit}, hata {hata}, 429 {durum['n429']}")
    print(f"Bitti: {n_kayit} kayıt, alınamayan gün {hata}")


def birlestir(args):
    satirlar, goruldu, eksik = [], set(), []
    dosyalar = sorted(glob.glob(f"{args.birlestir}/*.csv"))
    for f in dosyalar:
        with open(f, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                if r["alinamayan_gun"]:
                    eksik.append(r["alinamayan_gun"])
                elif r["no"] not in goruldu:
                    goruldu.add(r["no"])
                    satirlar.append(r)
    if not satirlar:
        raise SystemExit("Hiç kayıt yok, dosya yazılmadı.")
    with open(args.out, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=KOLONLAR[:-1], extrasaction="ignore")
        w.writeheader()
        w.writerows(satirlar)
    print(f"parça: {len(dosyalar)} | toplam kayıt: {len(satirlar)} | alınamayan gün: {len(eksik)}")
    print("Yıla göre:", dict(sorted(Counter(r["yayin"][6:10] for r in satirlar).items())))
    print("Konu başlıkları:")
    for k, v in Counter(r["konu"] for r in satirlar).most_common(10):
        print(f"  {v} x {k}")
    print("Örnekler:")
    for r in satirlar[:: max(1, len(satirlar) // 10)][:10]:
        print(f"  {r['yayin']} | {r['kod']} | {r['ozet'][:100]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bas")
    ap.add_argument("--bit")
    ap.add_argument("--out", required=True)
    ap.add_argument("--birlestir")
    ap.add_argument("--sure-dk", type=int, default=110)
    args = ap.parse_args()
    if args.birlestir:
        birlestir(args)
    else:
        topla(args)


if __name__ == "__main__":
    main()
