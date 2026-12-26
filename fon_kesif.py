"""Fon Radari kesfi: KAP'taki aylik fon "Portfoy Dagilim Raporu" PDF'lerinden hisse okunabiliyor mu?
1) Kasim 2026 raporlarinin yayinlandigi gunleri tarar (iki liste adresini de dener).
2) Farkli portfoy sirketlerinden hisse fonu raporu secer.
3) PDF'i indirir, hisse kodu ve ISIN satirlarini sayar, ornek satir basar.
Ornek PDF ve metinleri fon_ornek/ klasorune kaydeder.
kap_probe2.py ve bist_symbols.txt ayni klasorde olmali. Yatirim tavsiyesi degildir."""
import functools
import io
import logging
import os
import re
import time
from collections import Counter

import pdfplumber
import requests

import kap_probe2 as kp

print = functools.partial(print, flush=True)
logging.getLogger("pdfminer").setLevel(logging.ERROR)

GUNLER = ["2026-12-03", "2026-12-04", "2026-12-07", "2026-12-08", "2026-12-09"]
HEDEF = 12
ORNEK = "fon_ornek"
ADRESLER = {
    "uye": kp.BASE + "/tr/api/disclosure/members/byCriteria",
    "fon": kp.BASE + "/tr/api/disclosure/funds/byCriteria",
}
ISIN = re.compile(r"\bTR[AE][A-Z0-9]{8}\d\b")


def sembol_oku():
    metin = open("bist_symbols.txt", encoding="utf-8").read()
    return {t.upper().replace(".IS", "") for t in re.split(r"[\s,;]+", metin) if t.strip()}


def istek(s, yontem, url, **kw):
    for deneme in range(1, 5):
        time.sleep(1.2)
        try:
            r = s.request(yontem, url, timeout=60, **kw)
        except Exception as e:  # noqa: BLE001
            print("  hata", type(e).__name__, str(e)[:100])
            continue
        if r.status_code == 429:
            time.sleep(20 * deneme)
            continue
        return r
    return None


def liste(s, url, gun):
    govde = {"fromDate": gun, "toDate": gun, "mkkMemberOidList": [], "subjectList": []}
    r = istek(s, "POST", url, json=govde,
              headers={"Referer": kp.PAGE_URL, "Origin": kp.BASE, "Accept": "application/json"})
    if r is None:
        print("  cevap yok")
        return []
    if r.status_code != 200:
        print("  HTTP", r.status_code, r.text[:120])
        return []
    try:
        veri = r.json()
    except ValueError:
        print("  JSON degil")
        return []
    return veri if isinstance(veri, list) else []


def rapor_mu(kayit):
    return "portfoy dagilim" in kp.norm(f"{kayit.get('subject')} {kayit.get('summary')}")


def satir_analiz(metin, semboller):
    """Hisse kodu gecen satirlar. Guclu sayim: satirda ISIN ya da KOD.E olanlar."""
    bulunan, ornek = set(), []
    for satir in metin.splitlines():
        adaylar = re.findall(r"\b([A-Z][A-Z0-9]{3,5})(\.E)?\b", satir)
        guclu = bool(ISIN.search(satir))
        kodlar = [k for k, e in adaylar if k in semboller and (e or guclu)]
        if kodlar:
            bulunan.update(kodlar)
            if len(ornek) < 3:
                ornek.append(satir[:170])
    return bulunan, ornek


def pdf_ayikla(icerik):
    """KAP eki Java serilestirmis byte dizisi olarak verebiliyor: icindeki PDF'i ayir."""
    bas = icerik.find(b"%PDF", 0, 2048)
    return icerik[bas:] if bas >= 0 else None


def pdf_metin(icerik):
    with pdfplumber.open(io.BytesIO(icerik)) as pdf:
        return "\n".join((sayfa.extract_text() or "") for sayfa in pdf.pages[:25])


def kaydet(ad, veri):
    with open(os.path.join(ORNEK, ad), "wb") as f:
        f.write(veri)


def main():
    os.makedirs(ORNEK, exist_ok=True)
    semboller = sembol_oku()
    print("sembol sayisi:", len(semboller))
    s = requests.Session()
    s.headers.update({"User-Agent": kp.UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    istek(s, "GET", kp.PAGE_URL)

    raporlar = {}
    ornek_kayit = None
    for gun in GUNLER:
        for ad, url in ADRESLER.items():
            veri = liste(s, url, gun)
            uyan = [k for k in veri if rapor_mu(k)]
            print(f"{gun} [{ad}]: {len(veri)} kayit, portfoy dagilim {len(uyan)}")
            for k in uyan:
                raporlar[k.get("disclosureIndex")] = k
                ornek_kayit = ornek_kayit or k
    print("\nTOPLAM RAPOR:", len(raporlar))
    if not raporlar:
        print("Liste adreslerinde rapor bulunamadi, baska adres gerekecek.")
        return
    print("kayit alanlari:", ", ".join(sorted(ornek_kayit)))

    hisse = [k for k in raporlar.values() if "hisse" in kp.norm(k.get("kapTitle"))]
    print("basliginda 'hisse' gecen:", len(hisse))
    secilen, sirketler = [], Counter()
    for k in hisse or list(raporlar.values()):
        sirket = kp.norm(k.get("kapTitle")).split(" portfoy")[0]
        if sirketler[sirket] == 0:
            sirketler[sirket] += 1
            secilen.append(k)
        if len(secilen) >= HEDEF:
            break

    sonuc = []
    for k in secilen:
        idx, baslik = k.get("disclosureIndex"), str(k.get("kapTitle"))[:60]
        print(f"\n=== {idx} {baslik}")
        r = istek(s, "GET", f"{kp.BASE}/tr/Bildirim/{idx}")
        linkler = sorted(set(re.findall(r"/tr/api/file/download/[0-9a-fA-F]+", r.text))) if r else []
        print("  ek sayisi:", len(linkler))
        kodlar, ornek, durum = set(), [], "ek yok"
        for u in linkler[:2]:
            e = istek(s, "GET", kp.BASE + u)
            pdf = pdf_ayikla(e.content) if e is not None else None
            if pdf is None:
                durum = "PDF degil"
                print("  PDF degil:", None if e is None else e.content[:20])
                continue
            try:
                metin = pdf_metin(pdf)
            except Exception as hata:  # noqa: BLE001
                durum = "PDF acilmadi"
                print("  PDF acilmadi", type(hata).__name__)
                continue
            kaydet(f"{idx}.pdf", pdf)
            kaydet(f"{idx}.txt", metin.encode("utf-8"))
            kodlar, ornek = satir_analiz(metin, semboller)
            durum = f"metin {len(metin)} karakter"
            if kodlar:
                break
        print(f"  {durum}, hisse {len(kodlar)}: {' '.join(sorted(kodlar)[:12])}")
        for x in ornek:
            print("   |", x)
        sonuc.append((baslik, len(kodlar), durum, idx))

    satirlar = [f"{idx} | {n:3d} hisse | {baslik[:40]} | {durum}" for baslik, n, durum, idx in sonuc]
    okunan = sum(1 for _, n, _, _ in sonuc if n >= 5)
    satirlar.append(f"OKUNAN (en az 5 hisse): {okunan}/{len(sonuc)}")
    satirlar.append(f"Toplam rapor ({len(GUNLER)} gun): {len(raporlar)}, hisse baslikli: {len(hisse)}")
    print("\n===== OZET =====")
    print("\n".join(satirlar))
    kaydet("ozet.txt", "\n".join(satirlar).encode("utf-8"))


if __name__ == "__main__":
    main()
