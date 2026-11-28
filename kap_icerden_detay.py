"""KAP 'Pay Alim Satim Bildirimi' kayitlarinin dagilimini ve detay sayfalarini inceler.
Yatirim tavsiyesi degildir.
"""
import functools
import re
import time
from collections import Counter
from datetime import date, timedelta

import requests

import kap_probe2 as kp
from kap_icerden_probe import gun_al

print = functools.partial(print, flush=True)

HEDEF = ["pay alim satim bildirimi", "pay alim teklifi"]


def hedef_mi(k):
    return any(h in k for h in HEDEF)


def duz(html):
    html = re.sub(r"(?is)<(script|style).*?</\1>", " ", html)
    html = re.sub(r"(?s)<[^>]+>", " ", html)
    html = re.sub(r"&nbsp;", " ", html)
    return re.sub(r"\s+", " ", html).strip()


def main():
    s = requests.Session()
    s.headers.update({"User-Agent": kp.UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    try:
        s.get(kp.PAGE_URL, timeout=30)
    except Exception as exc:  # noqa: BLE001
        print(f"Sayfa istegi hata verdi (devam): {type(exc).__name__}: {exc}")

    gunler, d = [], date.today()
    while len(gunler) < 60:
        if d.weekday() < 5:
            gunler.append(d)
        d -= timedelta(days=1)

    durum = {"bekle": 1.5, "n429": 0}
    satirlar = []
    for n, g in enumerate(gunler, 1):
        time.sleep(durum["bekle"])
        data, son = gun_al(s, g.isoformat(), durum)
        if data is None:
            print(f"  {g}: alinamadi {son}")
            continue
        for r in data:
            ham = (r.get("subject") or "").strip()
            if hedef_mi(kp.norm(ham)):
                satirlar.append({
                    "no": r.get("disclosureIndex", ""),
                    "yay": r.get("publishDate", ""),
                    "kod": r.get("stockCodes", ""),
                    "ilgili": r.get("relatedStocks", ""),
                    "ad": r.get("kapTitle", ""),
                    "konu": ham,
                    "ozet": (r.get("summary") or "").replace("\n", " "),
                })
        if n % 20 == 0:
            print(f"  {n}/{len(gunler)} gun, hedef kayit {len(satirlar)}")

    pas = [x for x in satirlar if "satim bildirimi" in kp.norm(x["konu"])]
    print("\n" + "=" * 90)
    print(f"Hedef kayit {len(satirlar)}  (Pay Alim Satim Bildirimi: {len(pas)})")

    alim = sum(1 for x in pas if "alim" in kp.norm(x["ozet"]) and "satim" not in kp.norm(x["ozet"]))
    satim = sum(1 for x in pas if "satim" in kp.norm(x["ozet"]) and "alim" not in kp.norm(x["ozet"]))
    ikisi = sum(1 for x in pas if "alim" in kp.norm(x["ozet"]) and "satim" in kp.norm(x["ozet"]))
    print(f"Ozetinde sadece alim: {alim}  sadece satim: {satim}  ikisi: {ikisi}  "
          f"hicbiri: {len(pas) - alim - satim - ikisi}")

    kodlar = Counter(x["kod"] for x in pas)
    print(f"Farkli hisse: {len(kodlar)}  en sik 10: "
          + ", ".join(f"{k}({v})" for k, v in kodlar.most_common(10)))

    ozet_say = Counter()
    for x in pas:
        o = re.sub(r"\d+", "#", x["ozet"])[:60]
        ozet_say[o] += 1
    print("\nEn sik ozet kaliplari (ilk 20):")
    for o, v in ozet_say.most_common(20):
        print(f"  {v:>4} x {o}")

    print("\nDETAY SAYFALARI (ilk 10, yeni):")
    secilen = pas[:7] + [x for x in satirlar if x not in pas][:3]
    for x in secilen:
        no = x["no"]
        print("\n" + "-" * 90)
        print(f"{x['yay']} | {x['kod']} | {x['ad'][:40]} | {x['konu'][:40]} | no {no}")
        try:
            time.sleep(2.0)
            r = s.get(f"https://www.kap.org.tr/tr/Bildirim/{no}", timeout=30)
            txt = duz(r.text)
            print(f"HTTP {r.status_code}  uzunluk {len(r.text)}  metin {len(txt)}")
            i = max(0, txt.lower().find("pay"))
            print(txt[i:i + 1500])
        except Exception as exc:  # noqa: BLE001
            print(f"detay hata: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
