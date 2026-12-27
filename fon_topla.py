"""Fon Radari veri toplayici: KAP'taki aylik hisse fonu "Portfoy Dagilim Raporu" PDF'lerinden
her fonun elindeki hisseleri okur.
durum sutunu: tamam = satirlarin toplami rapordaki toplamla tutuyor; eksik = tutmuyor.
yuzde sutunu = hissenin tutari / fonun toplam degeri. bist_symbols.txt ayni klasorde olmali.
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

TARIH = re.compile(r"\d{1,2}[./]\d\d[./](?:20\d\d|\d\d)")
ISIN = re.compile(r"\bTR[AET][A-Z0-9]{8,9}\b")
SAYI = {
    "tr": re.compile(r"-?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,(?:\d{6}|\d{1,5}(?!\d)|\d+))?"),
    "en": re.compile(r"-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.(?:\d{6}|\d{1,5}(?!\d)|\d+))?"),
}
ZIRAAT = re.compile(r"^[A-Z][A-Z0-9]{3,5}\.E .*?(?<= )((?:\d )?\d{1,3}(?:\.\d{3})+(?:,\d*)?) \d+,\d{5,6} (\d+,\d{4,6}) \d{1,3}\.\d{3}\.\d*(?= )")
BASLIK = re.compile(r"H[İIi]SSE SENETLER[İIi]|^A\s?[.)-]\s?PAY\b|^HİSSE\b|^Hisse Senedi$|PORTFÖY DEĞER[İI] TABLOSU", re.M)
TOPLAM_SATIRI = re.compile(r"TOPLAM|Toplam")


def semboller_oku():
    with open("bist_symbols.txt", encoding="utf-8") as f:
        kodlar = {t.upper().replace(".IS", "") for t in re.split(r"[\s,;]+", f.read()) if t.strip()}
    return kodlar


SEMBOLLER = semboller_oku()


def bicim(metin):
    """Rapor Turkce (1.234,56) mi Ingilizce (1,234.56) mi yaziyor."""
    if len(re.findall(r"^[A-Z0-9]{4,6}\.E .* \d+,\d{4,6} ", metin, re.M)) > 3:
        return "tr"
    tr = len(re.findall(r"\d\.\d{3},\d\d(?!\d)", metin))
    en = len(re.findall(r"\d,\d{3}\.\d\d(?!\d)", metin))
    tr += len(re.findall(r"\d,\d{6}(?!\d)", metin))     # 6 haneli ondalik fiyat (Ziraat)
    en += len(re.findall(r"\d\.\d{6}(?!\d)", metin))
    return "en" if en > tr else "tr"


def cevir(x, dil):
    x = x.replace(".", "").replace(",", ".") if dil == "tr" else x.replace(",", "")
    try:
        return float(x)
    except ValueError:
        return float("nan")


def kod_bul(satir):
    # yeni halka arzlar sembol listesinde olmayabilir: kesin bicimlerde listeye bakma
    m = (re.match(r"^(?:Tem\.Ver\. )?([A-Z][A-Z0-9]{3,5}) (?:TL|TRY) ", satir)
         or re.match(r"^([A-Z][A-Z0-9]{3,5})\.E ", satir)
         or re.match(r"^TRY .*? 0 ([A-Z][A-Z0-9]{3,5}) [\d.,]+ \d+ ", satir))
    if m:
        return m.group(1)
    for desen in (r"^(?:Tem\.Ver\. |Pay )?([A-Z][A-Z0-9]{3,5})(?:\.E)?(?= )", r" \d+ ([A-Z][A-Z0-9]{3,5}) "):
        m = re.search(desen, satir)
        if m and m.group(1) in SEMBOLLER:
            return m.group(1)
    for m in re.finditer(r"\b([A-Z][A-Z0-9]{3,5})(?:\.E)?\b", satir):
        if m.group(1) in SEMBOLLER and (ISIN.search(satir) or satir.startswith(("TRY", "TL"))):
            return m.group(1)
    return None


def satir_oku(satir, dil):
    """(adet, tutar) ya da None. Temel kural: adet x gunluk fiyat = toplam deger."""
    z = ZIRAAT.match(satir)     # sutunlar alt satira tasiyor: deger = adet x gunluk fiyat
    if z:
        adet = float(z.group(1).split(",")[0].replace(".", "").replace(" ", ""))
        return adet, round(adet * float(z.group(2).replace(",", ".")), 2)
    kod_siz = TARIH.sub(" ", ISIN.sub(" ", satir))
    ham = SAYI[dil].findall(kod_siz)
    try:
        s = [cevir(x, dil) for x in ham]
    except ValueError:
        return None
    ondalik = "," if dil == "tr" else "."
    n = len(s)
    for k in range(n - 1, 1, -1):                 # deger
        if abs(s[k]) < 10 or ondalik not in ham[k]:
            continue
        for j in range(k - 1, 0, -1):             # fiyat
            if s[j] <= 0 or ondalik not in ham[j]:
                continue
            for i in range(j):                    # adet
                if abs(s[i]) >= 1 and abs(s[i] * s[j] - s[k]) <= max(0.02, abs(s[k]) * 2e-5):
                    return s[i], s[k]
    # sonda yuzdeler: ... deger grup% toplam% [net%]
    m = re.search(r"(-?[\d.,]*\d[.,]\d\d)\s+%?\s?-?\d{1,3}[.,]\d\d\s?%?(?:\s+-?\d{1,3}[.,]\d\d\s?%?){0,2}$", kod_siz)
    if m and n >= 3:
        tutar = cevir(m.group(1), dil)
        adet = next((x for x in s if abs(x) >= 1), None)
        if adet is not None and adet != tutar and abs(tutar) >= 100:
            return adet, tutar
    # yalniz adet ve deger veren listeler (kod, ad, adet, tutar, [yuzde])
    m = re.search(r" (-?[\d.,]*\d[.,]\d\d) (-?[\d.,]*\d[.,]\d\d)(?: %?-?\d{1,3}[.,]\d+%?)?$", kod_siz)
    if m:
        adet, tutar = cevir(m.group(1), dil), cevir(m.group(2), dil)
        if adet and 0.3 < tutar / adet < 100000:
            return adet, tutar
    return None


def toplam_tutuyor(satir, toplam, dil):
    for x in SAYI[dil].findall(satir):
        try:
            v = cevir(x, dil)
        except ValueError:
            continue
        if abs(v - toplam) <= max(1.0, abs(toplam) * 0.005):
            return True
    # Ziraat: toplam sag taraftan kesik yazilmis (orn "436.874.")
    bas = str(int(abs(toplam)))
    return any(len(p) >= 6 and bas.startswith(p) and len(bas) - len(p) <= 3
               for p in (re.sub(r"\D", "", t) for t in re.findall(r"\d{1,3}(?:\.\d{3})+\.(?!\d)", satir)))


def fon_degeri(metin, dil):
    m = re.search(r"(?:TOPLAM DEĞER\s?/\s?NET|Toplam Değer\s?/\s?Net|FON TOPLAM DEĞERİ|D\. TOPLAM DEĞER: \(TL\))"
                  r"[^\d\n]*(\d[\d.,]*\d)", metin)
    if not m:
        return None
    try:
        return cevir(m.group(1), dil)
    except ValueError:
        return None


def oku(metin):
    """({kod: [adet, tutar, yuzde]}, durum). durum: tamam / eksik / okunamadi."""
    dil = bicim(metin)
    satirlar = [x.strip() for x in metin.replace("Ġ", "İ").splitlines()]
    en_iyi = {}
    for bas, s0 in enumerate(satirlar):
        if not (BASLIK.search(s0) and len(s0) < 60):
            continue
        hisse, toplam = {}, 0.0
        for satir in satirlar[bas + 1:]:
            if TOPLAM_SATIRI.search(satir):
                if hisse and toplam_tutuyor(satir, toplam, dil):
                    return yuzdele(hisse, metin, dil), "tamam"
                continue
            kod = kod_bul(satir)
            sonuc = satir_oku(satir, dil) if kod else None
            if sonuc:
                d = hisse.setdefault(kod, [0.0, 0.0, 0.0])
                d[0] += sonuc[0]
                d[1] += sonuc[1]
                toplam += sonuc[1]
        if len(hisse) > len(en_iyi):
            en_iyi = hisse
    if not en_iyi:
        return {}, "okunamadi"
    return yuzdele(en_iyi, metin, dil), "eksik"


def yuzdele(hisse, metin, dil):
    """Yuzde = hissenin tutari / fonun toplam degeri."""
    deger = fon_degeri(metin, dil) or sum(v[1] for v in hisse.values())
    for v in hisse.values():
        v[2] = v[1] / deger * 100 if deger else 0.0
    return hisse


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
    """Hisse toplami tutunca durur (buyuk PDF'lerde sure kazandirir)."""
    parcalar = []
    with pdfplumber.open(io.BytesIO(icerik)) as pdf:
        for sayfa in pdf.pages[:AZAMI_SAYFA]:
            parcalar.append(sayfa.extract_text() or "")
            sayfa.close()
            if oku("\n".join(parcalar))[1] == "tamam":
                break
    return "\n".join(parcalar)


def rapor_oku(s, idx):
    for deneme in range(3):       # KAP bazen sayfayi ek linki olmadan donduruyor
        r = istek(s, "GET", f"{kp.BASE}/tr/Bildirim/{idx}")
        if r is None:
            return {}, "indirilemedi"
        linkler = sorted(set(re.findall(r"/tr/api/file/download/[0-9a-fA-F]+", r.text)))
        if linkler:
            break
        time.sleep(5 * (deneme + 1))
    else:
        return {}, "ek yok"
    en_iyi, en_durum = {}, "okunamadi"
    for u in linkler[:4]:
        e = istek(s, "GET", kp.BASE + u)
        if e is None:
            en_durum = en_durum if en_iyi else "indirilemedi"
            continue
        bas = e.content.find(b"%PDF", 0, 2048)   # KAP eki Java sarmaliyla veriyor
        if bas < 0:
            en_durum = en_durum if en_iyi else "PDF degil"
            continue
        try:
            metin = pdf_metin(e.content[bas:])
        except Exception as hata:  # noqa: BLE001
            en_durum = en_durum if en_iyi else "PDF acilmadi"
            print("  PDF acilmadi", idx, type(hata).__name__)
            continue
        hisse, durum = oku(metin)
        if durum == "tamam":
            return hisse, durum
        if len(hisse) > len(en_iyi):
            en_iyi, en_durum = hisse, durum
        elif not en_iyi and len(metin.strip()) < 50:
            en_durum = "taranmis PDF"
    return en_iyi, en_durum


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
