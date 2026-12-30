"""
sinyal_kaydi.py - yayınlanan Kuyruk 2 / Kuyruk 3 sinyallerini sinyal_kaydi.csv'ye yazar.
signals.yml, signals.py'den sonra çalıştırır:  python sinyal_kaydi.py _site/signals.json
Sadece ekler; yazılmış satırı silmez ve değiştirmez.
"""
import csv
import json
import os
import sys
from datetime import datetime, timedelta, timezone

DOSYA = "sinyal_kaydi.csv"
ALANLAR = ["sekme", "tarih", "hisse", "kapanis", "hacim_mn", "kayit_zamani"]


def main(yol):
    with open(yol, encoding="utf-8") as f:
        data = json.load(f)
    var = set()
    if os.path.exists(DOSYA):
        with open(DOSYA, encoding="utf-8", newline="") as f:
            var = {(r["sekme"], r["tarih"], r["hisse"]) for r in csv.DictReader(f)}
    zaman = datetime.now(timezone(timedelta(hours=3))).strftime("%Y-%m-%d %H:%M")
    yeni = []
    for sekme in ("kuyruk2", "kuyruk3"):
        for w in (data.get(sekme) or {}).get("waiting", []):
            if (sekme, w["date"], w["symbol"]) not in var:
                yeni.append([sekme, w["date"], w["symbol"], w["sig_px"], w["vol_mn"], zaman])
    bos = not os.path.exists(DOSYA) or os.path.getsize(DOSYA) == 0
    with open(DOSYA, "a", encoding="utf-8", newline="") as f:
        yaz = csv.writer(f, lineterminator="\n")
        if bos:
            yaz.writerow(ALANLAR)
        yaz.writerows(yeni)
    print(f"sinyal kaydı: {len(yeni)} yeni satır")


if __name__ == "__main__":
    main(sys.argv[1])
