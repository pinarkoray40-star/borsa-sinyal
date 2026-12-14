"""Bayrak formasyonu saglamlik testi. harmonik_test.py ve formasyon_test.py ayni klasorde olmali."""
import numpy as np
import pandas as pd
import harmonik_test as ht
import formasyon_test as ft


def indir(semboller):
    import yfinance as yf
    for k in range(0, len(semboller), 50):
        grup = semboller[k:k + 50]
        v = yf.download([s + ".IS" for s in grup], period="5y", interval="1d",
                        group_by="ticker", auto_adjust=True, progress=False, threads=True)
        for s in grup:
            try:
                d = v[s + ".IS"][["Open", "High", "Low", "Close", "Volume"]].dropna()
            except KeyError:
                continue
            if len(d) >= 100:
                yield s, d


def dene(a, i, stop_oran, hedef_oran):
    """i. gunun acilisinda al."""
    o, h, l, c = a
    g = o[i]
    x = ht.islem(o, h, l, c, i, g, g * stop_oran, [g * r for r in hedef_oran])
    return x if x["durum"] == "kapandi" else None


def satir(ad, x):
    if len(x) == 0:
        print(f"{ad:<28} n=0")
        return
    print(f"{ad:<28} n={len(x):<6} T2'de sat {x.hepsi_T2.mean():+.2f} (ortanca {x.hepsi_T2.median():+.2f})"
          f"  kademeli {x.kademeli.mean():+.2f} (ortanca {x.kademeli.median():+.2f})")


def main():
    with open("bist_symbols.txt", encoding="utf-8") as f:
        semboller = [s.split("#")[0].strip().upper().replace(".IS", "") for s in f]
    veri = {}
    for s, d in indir([x for x in semboller if x]):
        a = tuple(d[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
        tl = (d.Close * d.Volume).rolling(20).median().to_numpy()
        veri[s] = (d.index, a, tl, {t: i for i, t in enumerate(d.index)})
    print("hisse:", len(veri))

    rng = np.random.default_rng(1)
    likit = {}  # gun -> o gun likit hisseler
    for s, (idx, a, tl, _) in veri.items():
        for i in range(len(idx) - 1):
            if tl[i] >= 20e6:
                likit.setdefault(idx[i], []).append(s)

    sat, kiyas = [], []
    for s, (idx, a, tl, _) in veri.items():
        o, h, l, c = a
        for t, ad, stop, yuk in ft.bul(h, l, c):
            if ad != "Bayrak" or t + 1 >= len(c):
                continue
            g = o[t + 1]
            stop_oran = stop / g
            hedef = [1 + k * yuk / g for k in (.5, 1.0, 1.5)]
            x = dene(a, t + 1, stop_oran, hedef)
            if x is None:
                continue
            kimlik = len(sat)
            x.update({"id": kimlik, "tarih": idx[t], "yil": idx[t].year,
                      "tavan": g >= c[t] * 1.095, "likit": tl[t] >= 20e6})
            sat.append(x)
            havuz = likit.get(idx[t], [])
            for r in rng.choice(havuz, min(5, len(havuz)), replace=False) if havuz else []:
                ri, ra, _, yer = veri[r]
                y = dene(ra, yer[idx[t]] + 1, stop_oran, hedef)
                if y is not None:
                    y.update({"id": kimlik, "yil": idx[t].year})
                    kiyas.append(y)

    x, k = pd.DataFrame(sat), pd.DataFrame(kiyas)

    def karsi(ad, sec):
        print(f"\n--- {ad}")
        satir("Bayrak", sec)
        satir("Ayni gun rastgele hisse", k[k.id.isin(sec.id)])

    karsi("TUMU", x)
    alinabilir = x[~x.tavan]
    karsi("Tavandan acilanlar haric", alinabilir)
    karsi("Likit (20 gun ortanca >= 20 mn TL) ve tavan degil", alinabilir[alinabilir.likit])
    zor = alinabilir[alinabilir.likit].copy()
    zk = k[k.id.isin(zor.id)].copy()
    for tablo in (zor, zk):
        tablo[["hepsi_T2", "kademeli"]] -= 0.7
    print("\n--- Likit, maliyet %1,5")
    satir("Bayrak", zor)
    satir("Ayni gun rastgele hisse", zk)
    n = max(1, len(zor) // 20)
    print("\n--- En iyi %5 islem cikarilinca (likit, maliyet %1,5)")
    satir("Bayrak", zor.sort_values("kademeli").iloc[:-n])
    satir("Ayni gun rastgele hisse",
          zk.sort_values("kademeli").iloc[:-max(1, len(zk) // 20)])
    for yil, g in alinabilir[alinabilir.likit].groupby("yil"):
        karsi(f"YIL {yil} (likit)", g)


if __name__ == "__main__":
    main()
