"""KAP'ta kar payi (temettu) bildirimlerini kesfeder.

Amac: temettunun GERCEK ZAMANDA ne zaman belli oldugunu bulmak.
Belirli bir tarih araligini (varsayilan 2026-02-15 .. 2026-06-30, yani 2026 temettu sezonu)
gun gun tarar; konusu "kar payi", "temettu" veya "genel kurul" iceren kayitlari
kap_karpayi_kayit.csv dosyasina yazar ve sunlari yazdirir:
  - hangi konu basliklari var, kacar tane
  - her konudan ornek kayitlar (tarih, hisse, ozet)
  - kayitta hangi alanlar var

kap_geri_alim_topla.py ile ayni altyapiyi (kap_probe2) kullanir; ayni klasorde olmali.
Kullanim: python kap_karpayi_probe.py [--bas 2026-02-15] [--bit 2026-06-30] [--sure-dk 40]
Yatirim tavsiyesi degildir.
"""
import argparse
import csv
import functools
import time
from collections import Counter, defaultdict
from datetime import date, timedelta

import requests

import kap_probe2 as kp

print = functools.partial(print, flush=True)

ANAHTARLAR = ("kar payi", "temettu", "genel kurul")


def konu_uygun(r):
    k = kp.norm(r.get("subject", ""))
    return any(a in k for a in ANAHTARLAR)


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
    ap.add_argument("--bas", default="2026-02-15")
    ap.add_argument("--bit", default="2026-06-30")
    ap.add_argument("--out", default="kap_karpayi_kayit.csv")
    ap.add_argument("--sure-dk", type=int, default=40)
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
    print(f"taranacak gun: {len(gunler)} ({args.bas} .. {args.bit})")

    t0 = time.time()
    toplam, yazilan, hata = 0, 0, 0
    konular = Counter()
    ornek = defaultdict(list)
    alanlar = None
    durum = {"bekle": 1.5, "n429": 0}
    alinamayan = []
    with open(args.out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["yayin", "kodlar", "ad", "baslik", "konu", "no"])
        for n, g in enumerate(gunler, 1):
            if time.time() - t0 > args.sure_dk * 60:
                print(f"SURE LIMITI: {n - 1}/{len(gunler)} gun tarandi, en eski tarih {gunler[n - 2]}")
                break
            time.sleep(durum["bekle"])
            iso = g.isoformat()
            data, son = gun_al(s, iso, durum)
            if data is None:
                hata += 1
                alinamayan.append(iso)
                print(f"  {iso}: alinamadi {son}")
                continue
            toplam += len(data)
            for r in data:
                if not konu_uygun(r):
                    continue
                if alanlar is None:
                    alanlar = sorted(r.keys())
                konu = (r.get("subject") or "").strip()
                konular[konu] += 1
                if len(ornek[konu]) < 6:
                    ornek[konu].append((r.get("publishDate", ""), r.get("stockCodes", ""),
                                        (r.get("summary") or "").replace("\n", " ")[:140]))
                w.writerow([r.get("publishDate", ""), r.get("stockCodes", ""), r.get("kapTitle", ""),
                            (r.get("summary") or "").replace("\n", " "), konu, r.get("disclosureIndex", "")])
                yazilan += 1
            if n % 25 == 0:
                print(f"  {n}/{len(gunler)} gun ({iso}), toplam {toplam} kayit, uyan {yazilan}, hata {hata}, "
                      f"429 {durum['n429']}, gecen {int((time.time() - t0) / 60)} dk")

    print(f"\nBitti: {toplam} kayit tarandi, uyan {yazilan}, alinamayan gun {hata} -> {args.out}")
    if alanlar:
        print("Kayit alanlari:", ", ".join(alanlar))
    print("\nKonu basliklari (sayi):")
    for k, v in konular.most_common(30):
        print(f"  {v} x {k}")
    print("\nOrnekler (tarih | hisse | ozet):")
    for k, _v in konular.most_common(12):
        print(f"\n[{k}]")
        for o in ornek[k]:
            print(f"   {o[0]} | {o[1]} | {o[2]}")


if __name__ == "__main__":
    main()
