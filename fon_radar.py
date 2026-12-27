"""
fon_radar.py - sitedeki "Fon Radari" sekmesinin verisini (fon_radar.json) uretir.

Kural: bir onceki aya gore hisseyi artiran fon sayisi - azaltan fon sayisi >= 5.
Giris: liste gorulebilir olduktan sonraki ilk kapanis. Sure: 21 islem gunu. Maliyet %0,8.
2026-12 ve sonrasi "canli": liste ilk kaydedildigi gibi DONDURULUR, sonradan degismez.
fon_test.py, bist_symbols.txt ve fon_veri/ ayni yerde olmali. Yatirim tavsiyesi degildir.
"""
import datetime as dt
import json
import os
import warnings

import pandas as pd

import fon_test as ft

warnings.filterwarnings("ignore")
DOSYA = "fon_radar.json"
CANLI_BASLANGIC = "2026-12"
ESIK_NET = 5
SURE = 21
ASGARI_FON = 150    # iki ayda da okunan fon bundan azsa liste kaydedilmez (yarim toplama)


def eski_canli():
    if not os.path.exists(DOSYA):
        return {}
    with open(DOSYA, encoding="utf-8") as f:
        return {x["donem"]: x for x in json.load(f)["lists"] if x["canli"]}


def yuvarla(x):
    return None if pd.isna(x) else round(float(x), 2)


def main():
    aylar = ft.veri_oku()
    fiyat = ft.fiyat_indir()
    donmus = eski_canli()
    bugun = dt.date.today().isoformat()
    sirali = sorted(aylar)
    listeler = []
    for onceki, ay in zip(sirali, sirali[1:]):
        canli = ay >= CANLI_BASLANGIC
        yayin = aylar[ay][2]
        if canli and ay in donmus:
            kayit = donmus[ay]["kayit"]
            hisseler = donmus[ay]["hisseler"]
            n_fon = donmus[ay]["n_fon"]
        else:
            n_fon = len(aylar[onceki][0] & aylar[ay][0])
            if n_fon < ASGARI_FON:
                print(ay, "atlandi: ortak fon sayisi", n_fon)
                continue
            d = ft.degisim(aylar, onceki, ay, fiyat)
            d = d[d.net >= ESIK_NET].sort_values(["net", "oran"], ascending=False)
            kayit = bugun if canli else yayin.date().isoformat()
            hisseler = [{"s": k, "net": int(r.net), "artiran": int(r.artiran), "azaltan": int(r.azaltan),
                         "giren": int(r.giren), "tutan": int(r.tutan)} for k, r in d.iterrows()]

        giris = fiyat.index.searchsorted(pd.Timestamp(kayit), side="right")
        x = {"donem": ay, "canli": canli, "kayit": kayit, "n_fon": n_fon, "giris": None, "gun": 0,
             "bitti": False, "getiri": None, "piyasa": None, "fark": None}
        ret = pd.Series(dtype=float)
        if giris < len(fiyat):
            gun = int(min(SURE, len(fiyat) - 1 - giris))
            ret = (fiyat.iloc[giris + gun] / fiyat.iloc[giris] - 1) * 100
            x.update(giris=fiyat.index[giris].date().isoformat(), gun=gun, bitti=gun == SURE)
            r = ret.reindex([h["s"] for h in hisseler]).dropna()
            if gun > 0 and len(r):
                g, p = r.mean() - 0.8, ret.mean()
                x.update(getiri=yuvarla(g), piyasa=yuvarla(p), fark=yuvarla(g - p))
        x["hisseler"] = [dict(h, ret=yuvarla(ret.get(h["s"])) if x["gun"] else None) for h in hisseler]
        listeler.append(x)

    ozet = {}
    for ad, canli in (("gecmis", False), ("canli", True)):
        f = [x["fark"] for x in listeler if x["canli"] == canli and x["bitti"] and x["fark"] is not None]
        ozet[ad] = {"n": len(f), "fark": round(sum(f) / len(f), 2) if f else None,
                    "arti": int(sum(v > 0 for v in f))}
    cikti = json.dumps({"updated": fiyat.index[-1].date().isoformat(), "ozet": ozet,
                        "lists": listeler[::-1]}, ensure_ascii=False, allow_nan=False)
    with open(DOSYA, "w", encoding="utf-8") as f:
        f.write(cikti)
    print("yazildi:", len(listeler), "liste", ozet)


if __name__ == "__main__":
    main()
