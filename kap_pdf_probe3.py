"""KAP MKK Pay Alim Satim bildirimi: kim bildiriyor? (Sirket / Isim / Unvan) toplu ornek.
Amac: B tipi (kodsuz) bildirimlerin ne kadari banka/fon/kurum, ne kadari gercek yonetici/ortak.
Her kayit icin ek PDF'ten Sirket, Isim Soyisim, Unvan satirlarini ve alis/satis ifadelerini ceker.
kap_probe2.py ve kap_pdf_probe.py ayni klasorde olmali. Yatirim tavsiyesi degildir."""
import functools
import re
import time
from collections import Counter

import requests

import kap_probe2 as kp
from kap_pdf_probe import pdf_metin

print = functools.partial(print, flush=True)

GUNLER = ["2026-11-10", "2026-11-11", "2026-10-14", "2026-05-12", "2025-06-10", "2025-02-12"]
GUN_BASI = 12


def al(rx, t):
    m = re.search(rx, t, re.I)
    return re.sub(r"\s+", " ", m.group(1)).strip()[:60] if m else ""


def main():
    s = requests.Session()
    s.headers.update({"User-Agent": kp.UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    try:
        s.get(kp.PAGE_URL, timeout=30)
    except Exception as e:  # noqa: BLE001
        print("sayfa hata", e)
    sirket_say, unvan_say = Counter(), Counter()
    n = n_ek = n_metin = 0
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
        print(f"\n## {iso}: MKK tipi {len(pas)}, ornek {min(GUN_BASI, len(pas))}")
        for r in pas[:GUN_BASI]:
            idx = r["disclosureIndex"]
            n += 1
            time.sleep(1.2)
            try:
                ham = s.get(f"https://www.kap.org.tr/tr/Bildirim/{idx}", timeout=40).text
            except Exception as e:  # noqa: BLE001
                print(idx, "sayfa hata", e)
                continue
            hisse = al(r"[İI]lgili [ŞS]irketler\s*\[?\s*([A-Z0-9, ]+?)\s*\]?\s*(?:<|\|)", ham) or \
                al(r"[İI]lgili\s+[ŞS]irketler[^A-Z]{0,40}([A-Z]{4,5})", ham)
            ekler = sorted(set(re.findall(r'/tr/api/file/download/[0-9a-fA-F]+', ham)))
            if not ekler:
                print(idx, "EK YOK")
                continue
            n_ek += 1
            time.sleep(1.2)
            try:
                rr = s.get("https://www.kap.org.tr" + ekler[0], timeout=40)
            except Exception as e:  # noqa: BLE001
                print(idx, "ek hata", e)
                continue
            if not (rr.content[:4] == b"%PDF" or b"%PDF" in rr.content[:1024] or "pdf" in rr.headers.get("content-type", "").lower()):
                print(idx, "PDF degil", rr.headers.get("content-type", ""), len(rr.content))
                continue
            t = pdf_metin(rr.content)
            if len(t) < 50:
                print(idx, "METIN YOK (taranmis?)", len(t))
                continue
            n_metin += 1
            sirket = al(r"[ŞS]irket\s*:\s*([^\n|]+)", t)
            isim = al(r"[İI]sim\s*Soyisim\s*:\s*([^\n|]+)", t)
            unvan = al(r"Unvan\s*:\s*([^\n|]+)", t)
            ek_adet = len(ekler)
            sirket_say[sirket or "?"] += 1
            unvan_say[unvan or "?"] += 1
            kisa = re.sub(r"\s+", " ", t)[:140]
            print(f"{idx} | hisse={hisse} | sirket={sirket} | isim={isim} | unvan={unvan} | ek={ek_adet} | len={len(t)}")
            print(f"     {kisa}")
    print(f"\n=== OZET: kayit {n}, ekli {n_ek}, metinli {n_metin} ===")
    print("SIRKET (ilk 20):")
    for k, v in sirket_say.most_common(20):
        print(f"  {v:3d} {k}")
    print("UNVAN (ilk 15):")
    for k, v in unvan_say.most_common(15):
        print(f"  {v:3d} {k}")


if __name__ == "__main__":
    main()
