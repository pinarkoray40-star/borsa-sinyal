"""Fon Radari veri toplayici: KAP'taki aylik hisse fonu "Portfoy Dagilim Raporu" PDF'lerinden
her fonun elindeki hisseleri okur.
Kullanim: python fon_topla.py --donem 2026-11
Cikti: fon_veri/<donem>.csv (fon-hisse satirlari), fon_veri/<donem>_durum.csv (hangi fon okundu).
kap_probe2.py ayni klasorde olmali. Yatirim tavsiyesi degildir."""
import argparse
import csv
import datetime as dt
import functools
import io
import logging
import os
import re
import time

import pdfplumber
import requests

import kap_probe2 as kp

print = functools.partial(print, flush=True)
logging.getLogger("pdfminer").setLevel(logging.ERROR)

LISTE = kp.BASE + "/tr/api/disclosure/funds/byCriteria"
TARAMA_GUN = 16          # donemi izleyen ayin ilk kac gunu taranacak
AZAMI_SAYFA = 40

# Yaygin bicim: "AKBNK TL AKBANK TRAAKBNK91N6 8.000,00 54,170093 27/11/26 80100511 59,45 475.627,00 25,94 24,09 23,94"
SATIR_A = re.compile(
    r"^([A-Z][A-Z0-9]{2,5})(?:\.E)? (?:TL|TRY) .*?(-?[\d.]*\d,\d\d) [\d.]*\d,\d{4,} \d\d/\d\d/\d\d \S+ "
    r"[\d.]*\d,\d+ (-?[\d.]*\d,\d\d) -?[\d.]*\d,\d\d -?[\d.]*\d,\d\d (-?[\d.]*\d,\d\d)\b")
# Ikinci bicim: "TRY AKBANK T.A.S. 0 AKBNK 0.00 0 424,300.00 70.32 29/09/2026 ... 25,224,635.00 4.79% 4.70% 4.78"
SATIR_B = re.compile(
    r"^TRY .*? \d+ ([A-Z][A-Z0-9]{2,5}) [\d.]+ \d+ (-?[\d,]*\d\.\d\d) [\d,]*\d\.\d+ \d\d/\d\d/\d{4} .*?"
    r"(-?[\d,]*\d\.\d\d) -?[\d.]+% -?[\d.]+% (-?[\d.]+)$")
BASLIK = re.compile(r"H[İIi]SSE SENETLER[İIi]")
TOPLAM = re.compile(r"^GRUP TOPLAMI (-?[\d.,]+) (-?[\d.,]+)")


def sayi_tr(x):
    return float(x.replace(".", "").replace(",", "."))


def sayi_en(x):
    return float(x.replace(",", ""))


def oku(metin):
    """Hisse bolumunu okur: ({kod: [adet, tutar, yuzde]}, rapordaki grup toplami)."""
    hisse, icinde, rapor_toplami = {}, False, None
    for satir in metin.splitlines():
        satir = satir.strip()
        if not icinde:
            # tablo basligi "A) HİSSE SENETLERİ" ya da tek basina "HİSSE SENETLERİ"
            if BASLIK.search(satir) and len(satir) < 25:
                icinde = True
            continue
        t = TOPLAM.match(satir)
        if t:
            ham = t.group(2)
            rapor_toplami = sayi_tr(ham) if re.search(r",\d\d$", ham) else sayi_en(ham)
            break
        m, cevir = SATIR_A.match(satir), sayi_tr
        if not m:
            m, cevir = SATIR_B.match(satir), sayi_en
        if m:
            d = hisse.setdefault(m.group(1), [0.0, 0.0, 0.0])
            d[0] += cevir(m.group(2))     # eksi satirlar (valorde satis) net dusulur
            d[1] += cevir(m.group(3))
            d[2] += cevir(m.group(4))
    return hisse, rapor_toplami


def kontrol(hisse, rapor_toplami):
    if not hisse or not rapor_toplami:
        return "okunamadi"
    fark = abs(sum(v[1] for v in hisse.values()) - rapor_toplami) / abs(rapor_toplami)
    return "tamam" if fark < 0.01 else "eksik"


def istek(s, yontem, url, **kw):
    for deneme in range(1, 6):
        time.sleep(1.2)
        try:
            r = s.request(yontem, url, timeout=90, **kw)
        except Exception as e:  # noqa: BLE001
            print("  hata", type(e).__name__, str(e)[:100])
            time.sleep(10 * deneme)
            continue
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(20 * deneme)
            continue
        return r if r.status_code == 200 else None
    return None


def liste(s, gun):
    govde = {"fromDate": gun, "toDate": gun, "mkkMemberOidList": [], "subjectList": []}
    r = istek(s, "POST", LISTE, json=govde,
              headers={"Referer": kp.PAGE_URL, "Origin": kp.BASE, "Accept": "application/json"})
    if r is None:
        raise RuntimeError(f"{gun} listesi alinamadi")
    veri = r.json()
    return veri if isinstance(veri, list) else []


def pdf_metin(icerik):
    """Hisse tablosu bitince durur (buyuk PDF'lerde sure kazandirir)."""
    parcalar = []
    with pdfplumber.open(io.BytesIO(icerik)) as pdf:
        for sayfa in pdf.pages[:AZAMI_SAYFA]:
            parcalar.append(sayfa.extract_text() or "")
            sayfa.close()
            if oku("\n".join(parcalar))[1] is not None:
                break
    return "\n".join(parcalar)


def rapor_oku(s, idx):
    r = istek(s, "GET", f"{kp.BASE}/tr/Bildirim/{idx}")
    if r is None:
        return {}, "indirilemedi"
    linkler = sorted(set(re.findall(r"/tr/api/file/download/[0-9a-fA-F]+", r.text)))
    sonuc, durum = {}, "ek yok"
    for u in linkler[:2]:
        e = istek(s, "GET", kp.BASE + u)
        if e is None:
            durum = "indirilemedi"
            continue
        bas = e.content.find(b"%PDF", 0, 2048)   # KAP eki Java sarmaliyla veriyor
        if bas < 0:
            durum = "PDF degil"
            continue
        try:
            hisse, toplam = oku(pdf_metin(e.content[bas:]))
        except Exception as hata:  # noqa: BLE001
            durum = "PDF acilmadi"
            print("  PDF acilmadi", idx, type(hata).__name__)
            continue
        durum = kontrol(hisse, toplam)
        if hisse:
            return hisse, durum
    return sonuc, durum


def tarama_gunleri(donem, bugun=None):
    yil, ay = map(int, donem.split("-"))
    ilk = dt.date(yil + ay // 12, ay % 12 + 1, 1)
    bugun = bugun or dt.date.today()
    gunler = (ilk + dt.timedelta(days=i) for i in range(TARAMA_GUN))
    return [g.isoformat() for g in gunler if g <= bugun]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--donem", required=True, help="rapor donemi, orn 2026-11")
    donem = p.parse_args().donem

    s = requests.Session()
    s.headers.update({"User-Agent": kp.UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    istek(s, "GET", kp.PAGE_URL)

    raporlar = {}     # fon kodu -> en son yayinlanan rapor (duzeltme gelirse o gecerli)
    for gun in tarama_gunleri(donem):
        for k in liste(s, gun):
            if "portfoy dagilim" not in kp.norm(f"{k.get('subject')} {k.get('summary')}"):
                continue
            if "hisse" not in kp.norm(k.get("kapTitle")):
                continue
            anahtar = k.get("fundCode") or k.get("kapTitle")
            eski = raporlar.get(anahtar)
            if eski is None or k.get("disclosureIndex") > eski.get("disclosureIndex"):
                raporlar[anahtar] = k
    print(donem, "hisse fonu raporu:", len(raporlar))
    if not raporlar:
        raise SystemExit("Rapor bulunamadi")

    os.makedirs("fon_veri", exist_ok=True)
    sayac = {}
    with open(f"fon_veri/{donem}.csv", "w", newline="", encoding="utf-8") as f1, \
         open(f"fon_veri/{donem}_durum.csv", "w", newline="", encoding="utf-8") as f2:
        veri, durumlar = csv.writer(f1), csv.writer(f2)
        veri.writerow(["donem", "yayin", "fon", "sirket", "hisse", "adet", "tutar", "yuzde"])
        durumlar.writerow(["donem", "fon", "unvan", "bildirim", "yayin", "hisse_sayisi", "durum"])
        for i, (fon, k) in enumerate(sorted(raporlar.items(), key=lambda x: str(x[0])), 1):
            idx, unvan = k.get("disclosureIndex"), str(k.get("kapTitle")).strip()
            yayin = str(k.get("publishDate"))
            sirket = kp.norm(unvan).split(" portfoy")[0].split(" pys")[0].strip()
            hisse, durum = rapor_oku(s, idx)
            sayac[durum] = sayac.get(durum, 0) + 1
            durumlar.writerow([donem, fon, unvan, idx, yayin, len(hisse), durum])
            for kod, (adet, tutar, yuzde) in sorted(hisse.items()):
                veri.writerow([donem, yayin, fon, sirket, kod, round(adet, 2), round(tutar, 2), round(yuzde, 2)])
            if i % 25 == 0:
                print(f"  {i}/{len(raporlar)} {sayac}")
    print("BITTI", donem, sayac)


if __name__ == "__main__":
    main()
