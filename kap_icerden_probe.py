"""KAP'ta yonetici/ortak (iceriden) pay alim-satim bildirimlerini kesfeder.

Son N is gunu + 2023-11'den bugune dagitilmis eski gunleri tarar; tum kayitlarin
konu basliklarini sayar, anahtar kelimeyle aday konulari ayirir, ornek basar.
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

ANAHTAR = ["yonetim", "sorumlulu", "icerden", "pay alim", "pay satim",
           "alim satim", "ortak", "kontrol", "idari"]
BILINEN = ["geri alinmasina", "geri alinan paylarin"]


def gun_al(s, iso, durum):
    son = ""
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


def aday_mi(konu_norm):
    if any(b in konu_norm for b in BILINEN):
        return False
    return any(a in konu_norm for a in ANAHTAR)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bas", default="2023-11-01")
    ap.add_argument("--son", type=int, default=60)
    ap.add_argument("--eski", type=int, default=40)
    ap.add_argument("--out", default="kap_icerden_probe.csv")
    args = ap.parse_args()

    s = requests.Session()
    s.headers.update({"User-Agent": kp.UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    try:
        s.get(kp.PAGE_URL, timeout=30)
    except Exception as exc:  # noqa: BLE001
        print(f"Sayfa istegi hata verdi (devam): {type(exc).__name__}: {exc}")

    bas = date.fromisoformat(args.bas)
    gunler, d = [], date.today()
    while d >= bas:
        if d.weekday() < 5:
            gunler.append(d)
        d -= timedelta(days=1)

    yakin = gunler[:args.son]
    kalan = gunler[args.son:]
    adim = max(1, len(kalan) // max(1, args.eski))
    eski = kalan[::adim][:args.eski]
    secim = [(g, "yakin") for g in yakin] + [(g, "eski") for g in eski]
    print(f"taranacak gun: {len(secim)} (yakin {len(yakin)}, eski {len(eski)})")

    durum = {"bekle": 1.5, "n429": 0}
    konu_say = Counter()
    konu_ornek = {}
    aday_satir = []
    toplam, alinamayan = 0, []
    ilk_alanlar = None
    gun_say = {"yakin": 0, "eski": 0}
    aday_say = {"yakin": 0, "eski": 0}

    for n, (g, grup) in enumerate(secim, 1):
        time.sleep(durum["bekle"])
        iso = g.isoformat()
        data, son = gun_al(s, iso, durum)
        if data is None:
            alinamayan.append(iso)
            print(f"  {iso}: alinamadi {son}")
            continue
        gun_say[grup] += 1
        toplam += len(data)
        for r in data:
            ham = (r.get("subject") or "").strip()
            k = kp.norm(ham)
            konu_say[k] += 1
            konu_ornek.setdefault(k, ham)
            if aday_mi(k):
                aday_say[grup] += 1
                if ilk_alanlar is None:
                    ilk_alanlar = sorted(r.keys())
                aday_satir.append((
                    r.get("publishDate", ""), r.get("stockCodes", ""),
                    r.get("kapTitle", ""), ham,
                    (r.get("summary") or "").replace("\n", " "),
                    r.get("disclosureIndex", ""), grup,
                ))
        if n % 25 == 0:
            print(f"  {n}/{len(secim)} gun, kayit {toplam}, aday {len(aday_satir)}, "
                  f"429: {durum['n429']}")

    with open(args.out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["yayin", "kodlar", "ad", "konu", "baslik", "no", "grup"])
        w.writerows(aday_satir)

    print("\n" + "=" * 90)
    print(f"Taranan gun yakin {gun_say['yakin']} eski {gun_say['eski']}  "
          f"alinamayan {len(alinamayan)}  toplam kayit {toplam}  429 sayisi {durum['n429']}")
    print(f"Aday kayit: yakin {aday_say['yakin']}  eski {aday_say['eski']}  -> {args.out}")
    if ilk_alanlar:
        print("Adayda gelen alanlar:", ", ".join(ilk_alanlar))

    print("\nEN SIK 40 KONU (tum kayitlar):")
    for k, v in konu_say.most_common(40):
        print(f"  {v:>5} x {konu_ornek[k][:80]}")

    print("\nADAY KONULAR (anahtar kelime eslesen, geri alim haric):")
    aday_konu = Counter()
    for _, _, _, ham, _, _, _ in aday_satir:
        aday_konu[ham] += 1
    for ham, v in aday_konu.most_common(15):
        print(f"  {v:>4} x {ham[:80]}")

    print("\nORNEKLER (ilk 3 aday konudan 4'er kayit):")
    per = defaultdict(list)
    for yay, kod, ad, ham, ozet, no, grup in aday_satir:
        if len(per[ham]) < 4:
            per[ham].append((yay, kod, ad, ozet))
    for ham, v in aday_konu.most_common(3):
        print(f"\n[{ham[:80]}]")
        for yay, kod, ad, ozet in per[ham]:
            print(f"  {yay} | {kod} | {ad[:30]} | {ozet[:140]}")
    if not aday_satir:
        print("  aday bulunamadi: anahtar kelimeler tutmadi, EN SIK KONU listesine bak")


if __name__ == "__main__":
    main()
