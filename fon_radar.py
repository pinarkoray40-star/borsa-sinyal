"""
fon_radar.py - sitedeki "Fon Radari" sekmesinin verisini (fon_radar.json) uretir.

Kural: bir onceki aya gore hisseyi artiran fon sayisi - azaltan fon sayisi >= 5.
Giris: liste gorulebilir olduktan sonraki ilk kapanis. Sure: 21 islem gunu. Maliyet %0,8.
Seri: bu ay net >= 5 olup onceki ay(lar)da da net > 0 olanlar (2 ya da 3+ ay).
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


def seri(hisse, gecmis_alim):
    """Kac aydir ust uste aliniyor (en cok 3): bu ay + geriye dogru net > 0 aylar."""
    n = 1
    for kume in reversed(gecmis_alim):
        if hisse not in kume:
            break
        n += 1
    return n


def main():
    aylar = ft.veri_oku()
    fiyat = ft.fiyat_indir()
    # Yahoo bazen son gunu (or. yarim gun 31.12) bos verir; hisselerin cogunda fiyat olmayan gunleri at
    fiyat = fiyat[fiyat.notna().sum(axis=1) > fiyat.shape[1] * 0.5]
    # tek tuk eksik gunde son bilinen fiyati kullan
    fiyat = fiyat.ffill(limit=3)
    donmus = eski_canli()
    bugun = dt.date.today().isoformat()
    sirali = sorted(aylar)
    listeler = []
    alinanlar = []      # her ayin net > 0 olan hisseleri
    for onceki, ay in zip(sirali, sirali[1:]):
        tum = ft.degisim(aylar, onceki, ay, fiyat)
        gecmis_alim = alinanlar[-2:]
        alinanlar.append(set(tum[tum.net > 0].index))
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
            d = tum[tum.net >= ESIK_NET].sort_values(["net", "oran"], ascending=False)
            kayit = bugun if canli else yayin.date().isoformat()
            hisseler = [{"s": k, "net": int(r.net), "artiran": int(r.artiran), "azaltan": int(r.azaltan),
                         "giren": int(r.giren), "tutan": int(r.tutan), "seri": seri(k, gecmis_alim)}
                        for k, r in d.iterrows()]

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
        x["gruplar"] = {}
        for n in (2, 3):
            if len(gecmis_alim) < n - 1:      # bu uzunlukta seri olcecek gecmis yok
                continue
            r = ret.reindex([h["s"] for h in hisseler if h.get("seri", 1) >= n]).dropna()
            g = {"n": sum(h.get("seri", 1) >= n for h in hisseler), "getiri": None, "fark": None}
            if x["gun"] and len(r):
                g.update(getiri=yuvarla(r.mean() - 0.8), fark=yuvarla(r.mean() - 0.8 - ret.mean()))
            x["gruplar"][str(n)] = g
        x["hisseler"] = [dict(h, ret=yuvarla(ret.get(h["s"])) if x["gun"] else None) for h in hisseler]
        listeler.append(x)

    def topla(farklar):
        f = [v for v in farklar if v is not None]
        return {"n": len(f), "fark": round(sum(f) / len(f), 2) if f else None, "arti": int(sum(v > 0 for v in f))}

    ozet = {}
    for ad, canli in (("gecmis", False), ("canli", True)):
        biten = [x for x in listeler if x["canli"] == canli and x["bitti"]]
        ozet[ad] = topla([x["fark"] for x in biten])
        for n in ("2", "3"):
            ozet[ad + n] = topla([x["gruplar"].get(n, {}).get("fark") for x in biten])
    cikti = json.dumps({"updated": fiyat.index[-1].date().isoformat(), "ozet": ozet,
                        "lists": listeler[::-1]}, ensure_ascii=False, allow_nan=False)
    with open(DOSYA, "w", encoding="utf-8") as f:
        f.write(cikti)
    print("yazildi:", len(listeler), "liste", ozet)


if __name__ == "__main__":
    main()
