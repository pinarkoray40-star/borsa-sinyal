"""KAP bilanco (finansal rapor) bildirimi kesfi.
Amac: bilanco aciklama gunu/saati hangi bildirim konusunda, kayitta hangi alanlar var,
detay sayfasinda donem (3/6/9/12 ay) bilgisi nasil gorunuyor.
Ornek haftalar: 2025 yillik (Mart), 1. ceyrek (Mayis), 6 ay (Agustos), 9 ay (Kasim).
kap_probe2.py ayni klasorde olmali. Yatirim tavsiyesi degildir."""
import functools
import json
import re
import time
from collections import Counter
from datetime import date, timedelta

import requests

import kap_probe2 as kp

print = functools.partial(print, flush=True)

HAFTALAR = [("2025-03-03", "2025-03-07"), ("2025-05-05", "2025-05-09"),
            ("2025-08-04", "2025-08-08"), ("2025-11-03", "2025-11-07")]
ANAHTAR = ("finansal rapor", "bilanco", "faaliyet raporu")


def duz(h):
    import html
    h = re.sub(r"(?is)<(script|style).*?</\1>", " ", h)
    h = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d)>", "\n", h)
    h = re.sub(r"(?i)</t[dh]>", " | ", h)
    h = re.sub(r"<[^>]+>", " ", h)
    h = html.unescape(h)
    sat = [re.sub(r"\s+", " ", x).strip() for x in h.split("\n")]
    return [x for x in sat if x]


def main():
    s = requests.Session()
    s.headers.update({"User-Agent": kp.UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    try:
        s.get(kp.PAGE_URL, timeout=30)
    except Exception as e:  # noqa: BLE001
        print("sayfa hata", e)

    konu_say, baslik_say = Counter(), Counter()
    bul = []          # bilanco benzeri kayitlar
    gunluk = {}
    anahtarlar = set()
    for b1, b2 in HAFTALAR:
        d, d2 = date.fromisoformat(b1), date.fromisoformat(b2)
        while d <= d2:
            iso = d.isoformat()
            time.sleep(1.2)
            junk = []
            data = None
            for deneme in range(1, 5):
                data = kp.fetch_window(s, iso, iso, junk)
                if data is not None:
                    break
                time.sleep(20 * deneme if "429" in (junk[-1] if junk else "") else 3 * deneme)
            if data is None:
                print(iso, "alinamadi", junk[-1] if junk else "")
                d += timedelta(days=1)
                continue
            n_fin = 0
            for r in data:
                anahtarlar.update(r.keys())
                sub = kp.norm(r.get("subject", ""))
                konu_say[r.get("subject", "")] += 1
                if any(k in sub for k in ANAHTAR):
                    n_fin += 1
                    bul.append(r)
                    baslik_say[r.get("kapTitle", "")[:0] + sub] += 1
            gunluk[iso] = (len(data), n_fin)
            print(f"{iso}: {len(data)} kayit, bilanco benzeri {n_fin}")
            d += timedelta(days=1)

    print("\n=== KAYIT ALANLARI ===")
    print(", ".join(sorted(anahtarlar)))
    print("\n=== EN SIK KONULAR (ilk 30) ===")
    for k, v in konu_say.most_common(30):
        print(f"{v:6d}  {k}")
    print("\n=== BILANCO BENZERI KONULAR ===")
    for k, v in baslik_say.most_common():
        print(f"{v:6d}  {k}")
    print("\n=== GUNLUK (toplam, bilanco benzeri) ===")
    for k, v in gunluk.items():
        print(k, v)

    print("\n=== ORNEK KAYITLAR (12) ===")
    for r in bul[:12]:
        keep = {k: r.get(k) for k in ("publishDate", "stockCodes", "kapTitle", "subject", "summary",
                                      "disclosureClass", "disclosureType", "disclosureIndex",
                                      "modifyStatus", "year", "period", "donem")}
        print(json.dumps(keep, ensure_ascii=False)[:500])

    # detay sayfalari: her haftadan bir ornek
    secilen, goruldu = [], set()
    for r in bul:
        hf = str(r.get("publishDate", ""))[3:5]
        if hf not in goruldu and r.get("disclosureIndex"):
            goruldu.add(hf)
            secilen.append(r)
    for r in secilen[:4]:
        idx = r["disclosureIndex"]
        time.sleep(1.5)
        print(f"\n=== DETAY {idx} {r.get('stockCodes')} {r.get('publishDate')} {r.get('subject')} ===")
        try:
            resp = s.get(f"https://www.kap.org.tr/tr/Bildirim/{idx}", timeout=40)
        except Exception as e:  # noqa: BLE001
            print("hata", e)
            continue
        print("HTTP", resp.status_code, len(resp.content), "bayt")
        if resp.status_code != 200:
            continue
        sat = duz(resp.text)
        for x in sat[:70]:
            print("  ", x[:160])
        print("  ... toplam satir:", len(sat))
        for x in sat:
            fx = kp.norm(x)
            if any(k in fx for k in ("donem", "konsolide", "bagimsiz denetim", "sinirli denetim", "net donem")):
                print("  *", x[:160])


if __name__ == "__main__":
    main()
