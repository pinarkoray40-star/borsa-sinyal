"""kap_is_<yil>.csv dosyalarini birlestirir, bildirim numarasina gore tekrarlari atar,
yayin tarihine gore siralar ve kap_is_olaylar.csv olarak yazar."""
import csv
import glob
from collections import Counter
from datetime import datetime

satirlar, goruldu = [], set()
basliklar = None
for yol in sorted(glob.glob("**/kap_is_20*.csv", recursive=True)):
    with open(yol, newline="", encoding="utf-8-sig") as fh:
        okuyucu = csv.reader(fh)
        ilk = next(okuyucu, None)
        if ilk is None:
            continue
        basliklar = basliklar or ilk
        for satir in okuyucu:
            if len(satir) != len(basliklar):
                continue
            no = satir[-1]
            if no in goruldu:
                continue
            goruldu.add(no)
            satirlar.append(satir)


def tarih(s):
    try:
        return datetime.strptime(s[0], "%d.%m.%Y %H:%M:%S")
    except Exception:  # noqa: BLE001
        return datetime.min


satirlar.sort(key=tarih)
with open("kap_is_olaylar.csv", "w", newline="", encoding="utf-8-sig") as fh:
    w = csv.writer(fh)
    w.writerow(basliklar)
    w.writerows(satirlar)

print(f"birlesik kayit: {len(satirlar)}")
yil = Counter(s[0][6:10] for s in satirlar)
konu = Counter(s[5] for s in satirlar)
print("yil:", dict(sorted(yil.items())))
for k, v in konu.most_common():
    print(f"  {v} x {k}")
