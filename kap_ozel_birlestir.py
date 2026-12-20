"""indirilen/kap_ozel_<yil>.csv dosyalarini birlestirir, kap_ozel_olaylar.csv yazar."""
import csv
import glob
import sys
from datetime import datetime

KOLONLAR = ["yayin", "kodlar", "ilgili", "ad", "baslik", "etiket", "duzeltme", "ek", "no"]


def yayin_anahtar(s):
    try:
        return datetime.strptime(s.strip(), "%d.%m.%Y %H:%M")
    except ValueError:
        return datetime.min


def main():
    dosyalar = sorted(glob.glob("indirilen/**/kap_ozel_20*.csv", recursive=True))
    if not dosyalar:
        print("HATA: indirilen klasorunde kap_ozel_*.csv yok")
        sys.exit(1)
    kayit, gorulen = [], set()
    for f in dosyalar:
        with open(f, newline="", encoding="utf-8-sig") as fh:
            satirlar = list(csv.DictReader(fh))
        print(f"{f}: {len(satirlar)} satir")
        for r in satirlar:
            no = (r.get("no") or "").strip()
            if no and no in gorulen:
                continue
            if no:
                gorulen.add(no)
            kayit.append(r)
    kayit.sort(key=lambda r: yayin_anahtar(r.get("yayin", "")))
    with open("kap_ozel_olaylar.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=KOLONLAR, extrasaction="ignore")
        w.writeheader()
        w.writerows(kayit)
    yil = {}
    for r in kayit:
        y = (r.get("yayin") or "")[6:10]
        yil[y] = yil.get(y, 0) + 1
    bias = sum(1 for r in kayit if r.get("etiket") == "bias2x")
    print(f"birlesik kayit {len(kayit)} (bias2x {bias}); yil: {dict(sorted(yil.items()))}")


if __name__ == "__main__":
    main()
