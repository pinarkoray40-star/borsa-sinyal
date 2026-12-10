"""KAP MKK 'Pay Alim Satim' bildirimlerinin BofA disi (kisi/sirket) ek metinlerini tam goster.
Amac: hisse kodu (sayfada 'Ilgili Sirketler'), alim/satim yonu, adet, fiyat, bildiren kisi/unvan
hangi kalibla yaziliyor; ayristirici icin ornek. Ayrica eski kayit CSV'sinin kolonlarini yazar.
kap_probe2.py ve kap_pdf_probe.py ayni klasorde olmali. Yatirim tavsiyesi degildir."""
import functools
import glob
import re
import time

import requests

import kap_probe2 as kp
from kap_pdf_probe import duz, pdf_metin

print = functools.partial(print, flush=True)

GUNLER = ["2026-11-10", "2026-11-11", "2025-06-10", "2026-05-12", "2025-02-12"]
HEDEF = 8


def main():
    for f in glob.glob("*.csv"):
        try:
            import pandas as pd
            d = pd.read_csv(f, nrows=3)
            print("CSV", f, "kolonlar:", list(d.columns))
            print(d.head(2).to_string()[:600])
        except Exception as e:  # noqa: BLE001
            print("CSV", f, "okunamadi", e)

    s = requests.Session()
    s.headers.update({"User-Agent": kp.UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    try:
        s.get(kp.PAGE_URL, timeout=30)
    except Exception as e:  # noqa: BLE001
        print("sayfa hata", e)
    say = 0
    for iso in GUNLER:
        if say >= HEDEF:
            break
        time.sleep(1.5)
        junk = []
        data = None
        for deneme in range(1, 5):
            data = kp.fetch_window(s, iso, iso, junk)
            if data is not None:
                break
            time.sleep(20 * deneme if "429" in (junk[-1] if junk else "") else 3 * deneme)
        if data is None:
            print(iso, "alinamadi")
            continue
        pas = [r for r in data if kp.norm(r.get("subject", "")) == "pay alim satim bildirimi"
               and not str(r.get("stockCodes") or "").strip()]
        print(f"\n## {iso}: MKK tipi {len(pas)}")
        for r in pas:
            if say >= HEDEF:
                break
            idx = r["disclosureIndex"]
            time.sleep(1.2)
            try:
                ham = s.get(f"https://www.kap.org.tr/tr/Bildirim/{idx}", timeout=40).text
            except Exception as e:  # noqa: BLE001
                continue
            ekler = sorted(set(re.findall(r'/tr/api/file/download/[0-9a-fA-F]+', ham)))
            if not ekler:
                continue
            time.sleep(1.2)
            try:
                rr = s.get("https://www.kap.org.tr" + ekler[0], timeout=40)
            except Exception as e:  # noqa: BLE001
                continue
            t = pdf_metin(rr.content)
            if "Bank of America" in t or len(t) < 50:
                continue
            say += 1
            ilgili = [x for x in duz(ham) if x.lower().startswith(("i̇lgili", "ilgili", "i̇lg", "İlgili"))]
            print(f"\n=========== {idx} {r.get('publishDate')} ek={len(ekler)} uzunluk={len(t)}")
            print("SAYFA ILGILI:", [x[:120] for x in ilgili][:4])
            print(t[:2600])
    print("\nbitti, ornek:", say)


if __name__ == "__main__":
    main()
