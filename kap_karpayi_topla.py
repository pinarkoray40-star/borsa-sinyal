"""KAP 'Kar Payi Dagitim Islemlerine Iliskin Bildirim' kayitlarini toplar ve detay sayfalarini cozer.
Her bildirim icin: yayin zamani, hisse, ozet, karar tarihi, genel kurul tarihi, odeme sekli,
brut TL/pay, hak kullanim (ex) / odeme / kayit tarihleri, tarih araligi.
Kullanim: python kap_karpayi_topla.py --bas 2025-02-10 --bit 2025-07-10 --out kap_karpayi_2025.csv
kap_probe2 ayni klasorde olmali. Yatirim tavsiyesi degildir."""
import argparse
import csv
import functools
import html
import re
import time
from datetime import date, timedelta

import requests

import kap_probe2 as kp

print = functools.partial(print, flush=True)

KONU = "kar payi dagitim islemlerine iliskin"
TARIH = re.compile(r"\b(\d{2})\.(\d{2})\.(\d{4})\b")
KOLONLAR = ["no", "yayin", "kod", "ad", "ozet", "ozetbilgi", "guncelleme", "duzeltme",
            "karar", "gk", "sekil", "pay_sekil", "brut_tl", "satir_sayisi",
            "hak_teklif", "hak_kesin", "odeme", "kayit", "hak_teklif_son", "hak_kesin_son",
            "odeme_son", "kayit_son", "aralik"]


def fold(x):
    return x.translate(str.maketrans("İıŞşĞğÜüÖöÇç", "IiSsGgUuOoCc")).lower()


def duz(h):
    h = re.sub(r"(?is)<(script|style).*?</\1>", " ", h)
    h = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d)>", "\n", h)
    h = re.sub(r"(?i)</t[dh]>", " | ", h)
    h = re.sub(r"<[^>]+>", " ", h)
    h = html.unescape(h)
    sat = [re.sub(r"\s+", " ", x).strip() for x in h.split("\n")]
    return [x for x in sat if x]


def tarih_iso(s):
    m = TARIH.search(s or "")
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else ""


def sayi(s):
    s = (s or "").replace(".", "").replace(",", ".") if "," in (s or "") else (s or "")
    try:
        return float(s)
    except ValueError:
        return None


def ilk(sat, f, etiket, baslangic=0):
    for i in range(baslangic, len(f)):
        if f[i].startswith(etiket):
            return i
    return -1


def deger_sonraki(sat, f, etiket):
    i = ilk(sat, f, etiket)
    if i < 0 or i + 1 >= len(sat):
        return ""
    return sat[i + 1].lstrip("| ").strip()


def coz(sat, ana_kod=""):
    f = [fold(x).lstrip("| ") for x in sat]
    o = {}
    i = ilk(sat, f, "ozet bilgi")
    o["ozetbilgi"] = sat[i + 1].lstrip("| ").strip() if i >= 0 and i + 1 < len(sat) else ""
    o["guncelleme"] = deger_sonraki(sat, f, "yapilan aciklama guncelleme")
    o["duzeltme"] = deger_sonraki(sat, f, "yapilan aciklama duzeltme")
    o["karar"] = tarih_iso(deger_sonraki(sat, f, "karar tarihi"))
    o["gk"] = tarih_iso(deger_sonraki(sat, f, "konunun gundemde yer aldigi genel kurul tarihi"))
    o["sekil"] = deger_sonraki(sat, f, "nakit kar payi odeme sekli")
    o["pay_sekil"] = deger_sonraki(sat, f, "pay biciminde odeme")

    # tutar tablosu
    a = ilk(sat, f, "nakit kar payi odeme tutar ve oranlari")
    brut, satir = None, 0
    if a >= 0:
        b = len(sat)
        for j in range(a + 1, len(sat)):
            if f[j].startswith("pay olarak kar payi odeme") or f[j].startswith("kar payi odeme tarihleri") or f[j].startswith("ek aciklamalar"):
                b = j
                break
        satirlar = []
        j = a + 1
        while j < b:
            if ", TR" in sat[j] and not sat[j].startswith("|"):
                kod = sat[j].split(",")[0].strip()
                hucre = []
                j += 1
                while j < b and sat[j].startswith("|"):
                    hucre.append(sat[j].lstrip("| ").strip())
                    j += 1
                satirlar.append((kod, hucre))
            else:
                j += 1
        satir = len(satirlar)
        secili = [s for s in satirlar if s[0] == ana_kod] or satirlar
        if secili:
            kod0 = secili[0][0]
            grup = [s for s in secili if s[0] == kod0]
            top = [s for s in grup if s[1] and s[1][0].upper().startswith("TOPLAM")]
            if top and len(top[0][1]) > 1:
                brut = sayi(top[0][1][1])
            else:
                toplam, ok = 0.0, False
                for s in grup:
                    if len(s[1]) > 1 and sayi(s[1][1]) is not None:
                        toplam += sayi(s[1][1])
                        ok = True
                brut = toplam if ok else None
    o["brut_tl"] = "" if brut is None else brut
    o["satir_sayisi"] = satir

    # tarih tablosu
    k = ilk(sat, f, "kayit tarihi (4)")
    satirlar = []
    if k >= 0:
        j = k + 1
        while j < len(sat) and not f[j].startswith("(1)"):
            if sat[j].startswith("|"):
                if satirlar:
                    satirlar[-1].append(tarih_iso(sat[j]))
            else:
                satirlar.append([])
            j += 1
    def al(row, n):
        return row[n] if row is not None and len(row) > n else ""
    ilk_s = satirlar[0] if satirlar else None
    son_s = satirlar[-1] if satirlar else None
    o["hak_teklif"], o["hak_kesin"], o["odeme"], o["kayit"] = al(ilk_s, 0), al(ilk_s, 1), al(ilk_s, 2), al(ilk_s, 3)
    o["hak_teklif_son"], o["hak_kesin_son"], o["odeme_son"], o["kayit_son"] = al(son_s, 0), al(son_s, 1), al(son_s, 2), al(son_s, 3)

    # zaman araligi (yetkilendirme)
    z = ilk(sat, f, "nakit kar payi odeme zaman araligi")
    ar = []
    if z >= 0:
        for j in range(z, min(z + 12, len(sat))):
            if f[j].startswith("pay olarak"):
                break
            t = tarih_iso(sat[j])
            if t:
                ar.append(t)
    o["aralik"] = ";".join(ar)
    return o


def gun_al(s, iso, durum):
    son = ""
    for deneme in range(1, 7):
        junk = []
        data = kp.fetch_window(s, iso, iso, junk)
        if data is not None:
            return data
        son = junk[-1] if junk else ""
        if "429" in son:
            durum["bekle"] = min(durum["bekle"] + 0.5, 4.0)
            time.sleep(30 * deneme)
        else:
            time.sleep(3.0 * deneme)
    print(f"  {iso}: gun alinamadi {son}")
    return None


def detay_al(s, idx, durum):
    url = f"https://www.kap.org.tr/tr/Bildirim/{idx}"
    for deneme in range(1, 6):
        try:
            r = s.get(url, timeout=40)
            if r.status_code == 200:
                return duz(r.text)
            if r.status_code == 429:
                durum["bekle"] = min(durum["bekle"] + 0.5, 4.0)
                time.sleep(30 * deneme)
                continue
            time.sleep(3 * deneme)
        except Exception:  # noqa: BLE001
            time.sleep(3 * deneme)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bas", default="2025-02-10")
    ap.add_argument("--bit", default="2025-07-10")
    ap.add_argument("--out", default="kap_karpayi_olay.csv")
    ap.add_argument("--sure-dk", type=int, default=100)
    args = ap.parse_args()

    s = requests.Session()
    s.headers.update({"User-Agent": kp.UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    try:
        s.get(kp.PAGE_URL, timeout=30)
    except Exception as e:  # noqa: BLE001
        print("sayfa hata", e)

    bas, bit = date.fromisoformat(args.bas), date.fromisoformat(args.bit)
    gunler, d = [], bit
    while d >= bas:
        if d.weekday() < 5:
            gunler.append(d)
        d -= timedelta(days=1)
    print(f"gun: {len(gunler)} ({args.bas} .. {args.bit})")

    t0 = time.time()
    durum = {"bekle": 1.2}
    yazilan, bos, hata = 0, 0, 0
    with open(args.out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=KOLONLAR)
        w.writeheader()
        for n, g in enumerate(gunler, 1):
            if time.time() - t0 > args.sure_dk * 60:
                print(f"SURE LIMITI: {n - 1}/{len(gunler)} gun, son tarih {gunler[n - 2]}")
                break
            time.sleep(durum["bekle"])
            iso = g.isoformat()
            data = gun_al(s, iso, durum)
            if data is None:
                hata += 1
                continue
            for r in data:
                if KONU not in kp.norm(r.get("subject", "")):
                    continue
                idx = r.get("disclosureIndex")
                kodlar = (r.get("stockCodes") or "").replace(" ", "")
                kod = kodlar.split(",")[0]
                time.sleep(durum["bekle"])
                sat = detay_al(s, idx, durum)
                kayit = {"no": idx, "yayin": r.get("publishDate", ""), "kod": kodlar, "ad": r.get("kapTitle", ""),
                         "ozet": (r.get("summary") or "").replace("\n", " ")}
                if sat is None:
                    bos += 1
                else:
                    kayit.update(coz(sat, kod))
                w.writerow({k: kayit.get(k, "") for k in KOLONLAR})
                yazilan += 1
            if n % 10 == 0:
                fh.flush()
                print(f"  {n}/{len(gunler)} gun ({iso}) yazilan {yazilan} detay_yok {bos} gun_hata {hata} "
                      f"gecen {int((time.time() - t0) / 60)} dk")
    print(f"Bitti: yazilan {yazilan}, detay alinamayan {bos}, gun hatasi {hata} -> {args.out}")


if __name__ == "__main__":
    main()
