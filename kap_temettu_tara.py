"""KAP kar payi duyurularini gunluk tarar, kap_temettu_canli.json dosyasina ekler.
Kullanim: python kap_temettu_tara.py [--gun 10] [--bas 2026-02-01] [--out kap_temettu_canli.json]
Sadece 'nakit kar payi, tutari > 0, ex tarihli' kayitlar saklanir (kap_karpayi_olaylar.csv ile ayni kolonlar).
kap_probe2.py ve kap_karpayi_topla.py ayni klasorde olmali. Yatirim tavsiyesi degildir."""
import argparse
import json
import os
import time
from datetime import date, timedelta

import requests

import kap_karpayi_topla as kt
import kap_probe2 as kp


def oku(yol):
    if os.path.exists(yol):
        try:
            with open(yol, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception as exc:  # noqa: BLE001
            print("json okunamadi, bos baslaniyor:", exc)
    return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gun", type=int, default=10, help="bugunden geriye kac takvim gunu taransin")
    ap.add_argument("--bas", default="")
    ap.add_argument("--bit", default="")
    ap.add_argument("--out", default="kap_temettu_canli.json")
    ap.add_argument("--sure-dk", type=int, default=40)
    a = ap.parse_args()
    bit = date.fromisoformat(a.bit) if a.bit else date.today()
    bas = date.fromisoformat(a.bas) if a.bas else bit - timedelta(days=a.gun)

    kayitlar = {str(r["no"]): r for r in oku(a.out)}
    print(f"mevcut kayit: {len(kayitlar)}; tarama {bas} .. {bit}")
    s = requests.Session()
    s.headers.update({"User-Agent": kp.UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    try:
        s.get(kp.PAGE_URL, timeout=30)
    except Exception as exc:  # noqa: BLE001
        print("sayfa hata", exc)

    durum = {"bekle": 1.2}
    t0 = time.time()
    yeni = hata = 0
    d = bit
    while d >= bas:
        if d.weekday() < 5:
            if time.time() - t0 > a.sure_dk * 60:
                print("SURE LIMITI", d)
                break
            time.sleep(durum["bekle"])
            data = kt.gun_al(s, d.isoformat(), durum)
            if data is None:
                hata += 1
            else:
                for r in data:
                    if kt.KONU not in kp.norm(r.get("subject", "")):
                        continue
                    idx = str(r.get("disclosureIndex"))
                    kodlar = (r.get("stockCodes") or "").replace(" ", "")
                    if idx in kayitlar and kayitlar[idx].get("detay") == 1:
                        continue
                    time.sleep(durum["bekle"])
                    sat = kt.detay_al(s, idx, durum)
                    k = {"no": idx, "yayin": r.get("publishDate", ""), "kod": kodlar, "ad": r.get("kapTitle", ""),
                         "ozet": (r.get("summary") or "").replace("\n", " "), "detay": 0}
                    if sat is not None:
                        k.update(kt.coz(sat, kodlar.split(",")[0]))
                        k["detay"] = 1
                    kayitlar[idx] = k
                    yeni += 1
        d -= timedelta(days=1)

    # nakit odemesi olmayan kayitlari at (dosya kucuk kalsin); detayi alinamayanlar bir sonraki turda tekrar denenir
    cikti = []
    for k in kayitlar.values():
        if k.get("detay") != 1:
            cikti.append(k)
            continue
        try:
            brut = float(k.get("brut_tl") or 0)
        except ValueError:
            brut = 0
        if k.get("sekil") and k.get("sekil") != "Ödenmeyecek" and brut > 0:
            cikti.append(k)
    cikti.sort(key=lambda k: str(k.get("no")), reverse=True)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(cikti, fh, ensure_ascii=False, indent=0)
    print(f"yeni {yeni}, gun hatasi {hata}, dosyada {len(cikti)} kayit -> {a.out}")


if __name__ == "__main__":
    main()
