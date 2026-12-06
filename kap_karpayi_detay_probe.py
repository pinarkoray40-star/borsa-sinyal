"""KAP kar payi bildirimlerinin DETAY sayfasinda ex-tarihi (hak kullanim) ve odeme tarihi var mi?
Birkac gun tarar, kar payi bildirimlerinden ornek secer, detay sayfasini indirir,
anahtar satirlari (hak kullanim, odeme, brut, net, tarih) yazdirir.
kap_probe2 ayni klasorde olmali. Yatirim tavsiyesi degildir."""
import functools
import html
import re
import time

import requests

import kap_probe2 as kp

print = functools.partial(print, flush=True)

GUNLER = ["2026-03-30", "2026-04-02", "2026-05-20", "2026-05-27"]
KONU = "kar payi dagitim islemlerine iliskin"
ANAHTAR = ("hak kullan", "odeme", "ödeme", "brut", "brüt", "net", "tarih", "oran", "tutar", "tl")


def duz(h):
    h = re.sub(r"(?is)<(script|style).*?</\1>", " ", h)
    h = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d)>", "\n", h)
    h = re.sub(r"(?i)</t[dh]>", " | ", h)
    h = re.sub(r"<[^>]+>", " ", h)
    h = html.unescape(h)
    satirlar = [re.sub(r"\s+", " ", x).strip() for x in h.split("\n")]
    return [x for x in satirlar if x]


def main():
    s = requests.Session()
    s.headers.update({"User-Agent": kp.UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    try:
        s.get(kp.PAGE_URL, timeout=30)
    except Exception as e:  # noqa: BLE001
        print("sayfa hata", e)
    secilen = []
    for g in GUNLER:
        time.sleep(2)
        junk = []
        data = kp.fetch_window(s, g, g, junk)
        if not data:
            print(g, "veri yok", junk[-1:] )
            continue
        for r in data:
            k = kp.norm(r.get("subject", ""))
            if KONU in k and len([x for x in secilen if x[0] == g]) < 3:
                secilen.append((g, r))
    print("secilen:", len(secilen))
    for g, r in secilen:
        idx = r.get("disclosureIndex")
        print("\n=====", g, r.get("stockCodes"), "|", r.get("kapTitle"), "| idx", idx, "| ozet:", (r.get("summary") or "")[:100])
        for url in (f"https://www.kap.org.tr/tr/Bildirim/{idx}",):
            time.sleep(2)
            try:
                resp = s.get(url, timeout=30)
            except Exception as e:  # noqa: BLE001
                print("  hata", type(e).__name__, e)
                continue
            print("  ", url, resp.status_code, len(resp.text))
            sat = duz(resp.text)
            gosterilen = 0
            for x in sat:
                xl = x.lower()
                if any(a in xl for a in ANAHTAR) and len(x) < 220:
                    print("   >", x)
                    gosterilen += 1
                    if gosterilen >= 28:
                        break


if __name__ == "__main__":
    main()
