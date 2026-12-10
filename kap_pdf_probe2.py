"""KAP MKK 'Pay Alim Satim Bildirimi' EK dosyasi kesfi (file/download baglantilari).
Amac: ek PDF mi/resim mi, metin cikiyor mu, icinde alim-satim, adet, fiyat, kisi, gorev var mi.
kap_probe2.py ayni klasorde olmali. Yatirim tavsiyesi degildir."""
import functools
import io
import re
import time

import requests

import kap_probe2 as kp
from kap_pdf_probe import duz, pdf_metin

print = functools.partial(print, flush=True)

GUNLER = ["2026-11-10", "2026-11-11", "2026-10-14", "2026-05-12", "2025-06-10"]
HEDEF = 10


def main():
    s = requests.Session()
    s.headers.update({"User-Agent": kp.UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    try:
        s.get(kp.PAGE_URL, timeout=30)
    except Exception as e:  # noqa: BLE001
        print("sayfa hata", e)
    secilen = []
    for iso in GUNLER:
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
        print(f"{iso}: {len(data)} kayit, MKK tipi {len(pas)}")
        secilen += pas[:3]
    secilen = secilen[:HEDEF]

    for r in secilen:
        idx = r["disclosureIndex"]
        print(f"\n=== {idx} {r.get('publishDate')} ===")
        time.sleep(1.5)
        try:
            resp = s.get(f"https://www.kap.org.tr/tr/Bildirim/{idx}", timeout=40)
        except Exception as e:  # noqa: BLE001
            print("hata", e)
            continue
        ham = resp.text
        sat = duz(ham)
        # tablo bolumu
        for i, x in enumerate(sat):
            if "Pay Alım Satım Bilgileri" in x or "Pay Alim Satim Bilgileri" in x:
                print("  SAYFA TABLO BOLUMU:")
                for y in sat[i:i + 25]:
                    print("    ~", y[:160])
                break
        linkler = sorted(set(re.findall(r'/tr/api/file/download/[0-9a-fA-F]+', ham)))
        print("  EK SAYISI:", len(linkler))
        for u in linkler[:3]:
            time.sleep(1.2)
            try:
                rr = s.get("https://www.kap.org.tr" + u, timeout=40)
            except Exception as e:  # noqa: BLE001
                print("  GET", u, "hata", e)
                continue
            ct = rr.headers.get("content-type", "")
            cd = rr.headers.get("content-disposition", "")
            print(f"  GET {u} -> {rr.status_code} {ct} {len(rr.content)} bayt {cd[:100]}")
            b = rr.content
            if b[:4] == b"%PDF" or "pdf" in ct.lower():
                t = pdf_metin(b)
                print(f"  PDF metin uzunluk: {len(t)}")
                for x in t.splitlines()[:40]:
                    print("    |", x[:200])
            elif b[:2] == b"PK":
                print("  (zip/docx/xlsx benzeri)")
            else:
                print("  ilk 200 bayt:", b[:200])


if __name__ == "__main__":
    main()
