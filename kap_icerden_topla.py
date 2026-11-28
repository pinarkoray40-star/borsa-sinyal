"""KAP 'Pay Alim Satim Bildirimi' kayitlarini toplar (2023-11'den bugune).

tur A: sirket kendi adina (stockCodes dolu) -> detay sayfasi cekilir, hedef/fiyat/nominal/pay orani ayrilir
tur B: MKK'dan gelen kisi/kurum bildirimi (stockCodes bos, icerik PDF ekte) -> sadece liste bilgisi
tur T: pay alim teklifi -> sadece liste bilgisi
Yatirim tavsiyesi degildir.
"""
import argparse
import csv
import functools
import html
import re
import time
from collections import Counter
from datetime import date, timedelta

import requests

import kap_probe2 as kp
from kap_icerden_probe import gun_al

print = functools.partial(print, flush=True)

SAYI = r"([\d.]*\d(?:,\d+)?)"


def sayi(s):
    try:
        return float(s.replace(".", "").replace(",", "."))
    except Exception:  # noqa: BLE001
        return ""


def duz(h):
    h = re.sub(r"(?is)<(script|style).*?</\1>", " ", h)
    h = re.sub(r"(?s)<[^>]+>", " ", h)
    h = html.unescape(h)
    return re.sub(r"\s+", " ", h).strip()


def detay_al(s, no):
    for d in range(1, 5):
        try:
            r = s.get(f"https://www.kap.org.tr/tr/Bildirim/{no}", timeout=30)
        except Exception:  # noqa: BLE001
            time.sleep(5 * d)
            continue
        if r.status_code == 429:
            time.sleep(30 * d)
            continue
        if r.status_code != 200:
            time.sleep(3 * d)
            continue
        return duz(r.text)
    return None


def ayir(txt):
    out = {"hedef": "", "fiyat_alt": "", "fiyat_ust": "", "nominal": "",
           "pay_orani": "", "yon": "?", "metin": ""}
    m = re.search(r"Related Companies\s*\[([A-Z0-9, ]*)\]", txt)
    if m:
        out["hedef"] = m.group(1).replace(" ", "")
    i = txt.find("oda_ExplanationTextBlock|")
    if i >= 0:
        snip = txt[i + len("oda_ExplanationTextBlock|"):][:900]
    else:
        snip = txt[:900]
    out["metin"] = snip[:700]
    m = re.search(SAYI + r"\s*(?:TL)?\s*[-\u2013]\s*" + SAYI + r"\s*TL\s*fiyat", snip)
    if m:
        out["fiyat_alt"], out["fiyat_ust"] = sayi(m.group(1)), sayi(m.group(2))
    else:
        m = re.search(SAYI + r"\s*TL\s*fiyat", snip)
        if m:
            out["fiyat_alt"] = out["fiyat_ust"] = sayi(m.group(1))
    m = re.search(SAYI + r"\s*TL\s*(?:toplam\s*)?nominal", snip)
    if m:
        out["nominal"] = sayi(m.group(1))
    m = re.search(r"pay oran\w*\s*%\s*([\d.,]+)", snip, re.I)
    if m:
        out["pay_orani"] = sayi(m.group(1))
    k = snip.lower()
    alis = bool(re.search(r"al[iı][sş]|al[iı]m", k))
    satis = bool(re.search(r"sat[iı][sş]|sat[iı]m", k))
    out["yon"] = "alim" if alis and not satis else ("satim" if satis and not alis else "?")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bas", default="2023-11-01")
    ap.add_argument("--out", default="kap_icerden_kayit.csv")
    ap.add_argument("--sure-dk", type=int, default=300)
    args = ap.parse_args()
    t0 = time.time()

    s = requests.Session()
    s.headers.update({"User-Agent": kp.UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    try:
        s.get(kp.PAGE_URL, timeout=30)
    except Exception as exc:  # noqa: BLE001
        print(f"Sayfa istegi hata verdi (devam): {type(exc).__name__}: {exc}")

    bas = date.fromisoformat(args.bas)
    gunler, d = [], date.today()
    while d >= bas:
        if d.weekday() < 5:
            gunler.append(d)
        d -= timedelta(days=1)

    durum = {"bekle": 1.2, "n429": 0}
    satirlar, alinamayan = [], []
    scan_dk = int(args.sure_dk * 0.45)
    taranan = 0
    for n, g in enumerate(gunler, 1):
        if time.time() - t0 > scan_dk * 60:
            print(f"TARAMA SURE LIMITI: {n - 1}/{len(gunler)} gun, en eski {gunler[n - 2]}")
            break
        time.sleep(durum["bekle"])
        iso = g.isoformat()
        data, son = gun_al(s, iso, durum)
        if data is None:
            alinamayan.append(iso)
            continue
        taranan += 1
        for r in data:
            k = kp.norm(r.get("subject") or "")
            if "pay alim satim bildirimi" in k:
                kod = (r.get("stockCodes") or "").strip()
                ad = r.get("kapTitle") or ""
                tur = "A" if (kod and not ad.upper().startswith("KAMUYU")) else "B"
            elif "pay alim teklifi" in k:
                tur = "T"
            else:
                continue
            satirlar.append({
                "no": r.get("disclosureIndex", ""), "yayin": r.get("publishDate", ""),
                "kodlar": r.get("stockCodes") or "", "ilgili": r.get("relatedStocks") or "",
                "ad": ad if tur != "T" else (r.get("kapTitle") or ""),
                "baslik": (r.get("summary") or "").replace("\n", " ")[:120], "tur": tur,
                "hedef": "", "fiyat_alt": "", "fiyat_ust": "", "nominal": "",
                "pay_orani": "", "yon": "", "metin": "",
            })
        if n % 50 == 0:
            print(f"  {n}/{len(gunler)} gun ({iso}), kayit {len(satirlar)}, 429: {durum['n429']}, "
                  f"gecen {int((time.time() - t0) / 60)} dk")
    print(f"Tarama bitti: {taranan} gun, {len(satirlar)} kayit, alinamayan gun {len(alinamayan)}, "
          f"gecen {int((time.time() - t0) / 60)} dk")

    alanlar = ["no", "yayin", "kodlar", "ilgili", "ad", "baslik", "tur", "hedef",
               "fiyat_alt", "fiyat_ust", "nominal", "pay_orani", "yon", "metin"]

    def yaz():
        with open(args.out, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, fieldnames=alanlar)
            w.writeheader()
            w.writerows(satirlar)

    yaz()
    A = [x for x in satirlar if x["tur"] == "A"]
    print(f"Detay cekilecek (tur A): {len(A)}")
    ok, hata = 0, 0
    for i, x in enumerate(A, 1):
        if time.time() - t0 > args.sure_dk * 60:
            print(f"DETAY SURE LIMITI: {i - 1}/{len(A)}")
            break
        time.sleep(1.0)
        txt = detay_al(s, x["no"])
        if txt is None:
            hata += 1
            continue
        x.update(ayir(txt))
        ok += 1
        if i % 200 == 0:
            yaz()
            print(f"  detay {i}/{len(A)}, basarili {ok}, hata {hata}, gecen {int((time.time() - t0) / 60)} dk")
    yaz()

    print("\n" + "=" * 90)
    print(f"TOPLAM kayit {len(satirlar)}  (A {len(A)}, B {sum(1 for x in satirlar if x['tur'] == 'B')},"
          f" T {sum(1 for x in satirlar if x['tur'] == 'T')})")
    yil = Counter((x["yayin"][6:10], x["tur"]) for x in satirlar)
    for y in sorted({k[0] for k in yil}):
        print(f"  {y}: A {yil.get((y, 'A'), 0)}  B {yil.get((y, 'B'), 0)}  T {yil.get((y, 'T'), 0)}")
    Ad = [x for x in A if x["metin"]]
    print(f"Detay basarili {len(Ad)}/{len(A)}  hedef dolu {sum(1 for x in Ad if x['hedef'])}"
          f"  fiyat dolu {sum(1 for x in Ad if x['fiyat_alt'] != '')}"
          f"  nominal dolu {sum(1 for x in Ad if x['nominal'] != '')}"
          f"  pay orani dolu {sum(1 for x in Ad if x['pay_orani'] != '')}")
    print("Yon:", dict(Counter(x["yon"] for x in Ad)))
    print("En sik filer:", ", ".join(f"{k}({v})" for k, v in Counter(x["kodlar"] for x in A).most_common(12)))
    print("En sik hedef:", ", ".join(f"{k}({v})" for k, v in Counter(x["hedef"] for x in Ad if x["hedef"]).most_common(12)))
    print("\nORNEK 8 kayit (hedef | fiyat | nominal | pay orani | yon):")
    for x in Ad[:8]:
        print(f"  {x['yayin'][:10]} {x['kodlar']} -> {x['hedef']} | {x['fiyat_alt']}-{x['fiyat_ust']}"
              f" | {x['nominal']} | {x['pay_orani']} | {x['yon']}")


if __name__ == "__main__":
    main()
