"""Kodsuz MKK Pay Alim Satim kayitlarinda hisse kodu NEREDE? (liste alani relatedStocks mi, sayfa HTML mi, PDF mi)
kap_probe2.py ve kap_pdf_probe.py ayni klasorde olmali. Yatirim tavsiyesi degildir."""
import functools
import re
import time

import requests

import kap_probe2 as kp
from kap_pdf_probe import pdf_metin

print = functools.partial(print, flush=True)

GUNLER = ["2026-11-10", "2025-06-10", "2024-05-14"]


def main():
    s = requests.Session()
    s.headers.update({"User-Agent": kp.UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    try:
        s.get(kp.PAGE_URL, timeout=30)
    except Exception as e:  # noqa: BLE001
        print("sayfa hata", e)
    dolu = toplam = 0
    for iso in GUNLER:
        time.sleep(1.5)
        junk = []
        data = None
        for d in range(1, 5):
            data = kp.fetch_window(s, iso, iso, junk)
            if data is not None:
                break
            time.sleep(10 * d)
        if data is None:
            print(iso, "alinamadi")
            continue
        pas = [r for r in data if kp.norm(r.get("subject", "")) == "pay alim satim bildirimi"
               and not str(r.get("stockCodes") or "").strip()]
        rel = [r for r in pas if str(r.get("relatedStocks") or "").strip()]
        toplam += len(pas)
        dolu += len(rel)
        print(f"\n## {iso}: kodsuz {len(pas)}, relatedStocks dolu {len(rel)}")
        for r in pas[:4]:
            idx = r["disclosureIndex"]
            print(f"\n--- {idx} relatedStocks={r.get('relatedStocks')!r} stockCodes={r.get('stockCodes')!r} "
                  f"anahtarlar={sorted(r.keys())}")
            time.sleep(1.2)
            try:
                ham = s.get(f"https://www.kap.org.tr/tr/Bildirim/{idx}", timeout=40).text
            except Exception as e:  # noqa: BLE001
                print("sayfa hata", e)
                continue
            for m in list(re.finditer(r"lgili\s*(?:&nbsp;|\s)*[ŞS]irket", ham))[:2]:
                a = max(0, m.start() - 150)
                print("  HTML:", re.sub(r"\s+", " ", ham[a:m.end() + 350]))
            time.sleep(1.2)
            try:
                rr = s.get(f"https://www.kap.org.tr/tr/api/BildirimPdf/{idx}", timeout=40)
                t = pdf_metin(rr.content)
                for x in t.splitlines():
                    if "lgili" in x:
                        print("  PDF:", x[:160])
            except Exception as e:  # noqa: BLE001
                print("pdf hata", e)
    print(f"\nOZET: kodsuz {toplam}, relatedStocks dolu {dolu}")


if __name__ == "__main__":
    main()
