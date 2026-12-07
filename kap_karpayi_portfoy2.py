"""KAP kar payi portfoy 2: bosta kalan dilimler XU100'de.

kap_karpayi_portfoy.py'de bosta kalan sermaye sifir getirili nakitti. Burada her dilim,
kar payi sinyali yokken XU100'de (endeks fonu/ETF varsayimi) bekler:
  sinyal gelince  : XU100'u sat, hisseyi al
  ex-1'de         : hisseyi sat, XU100'u geri al
Maliyet: hisse tarafi her yon %0,4 (gidis-donus %0,8); XU100 tarafi her yon icin iki senaryo:
%0,1 (ETF) ve %0,4 (kotumser).
Baslangicta her dilim XU100'de (maliyetsiz). Kiyas: XU100 al-tut ve ayni sinyalin nakit surumu.
Plasebo: ayni giris/cikis gunleri, her olay icin rastgele baska hisse (100 cekilis).
Yatirim tavsiyesi degildir.
"""
import sys

import numpy as np
import pandas as pd
import yfinance as yf

import kap_karpayi_portfoy as kp
import kap_karpayi_test as kt

HISSE_YON = kt.MALIYET / 200.0
XU_YONLER = [0.001, 0.004]
NLER = [5, 10, 20]
FILTRELER = [("v>=3 L>=20", 3, 20), ("v>=4 L>=20", 4, 20), ("v>=6 L>=20", 6, 20)]
PLASEBO_N = 100
RNG = np.random.default_rng(23)


def simule_xu(ev, n, V, xuv, bas, son, xu_yon):
    """Gunluk portfoy degeri (baslangic 1.0). Dilim: 'xu' birimi veya hisse adedi."""
    giris = {}
    for k, o in enumerate(ev):
        giris.setdefault(o["e"], []).append(k)
    xu_birim = np.ones(n) / n / xuv[bas]       # idle iken XU100 birimi
    poz = [None] * n                            # (olay k, adet)
    deger = np.zeros(son - bas + 1)
    islem, atlanan = 0, 0
    for d in range(bas, son + 1):
        for i in range(n):
            if poz[i] is not None:
                k, adet = poz[i]
                if ev[k]["x"] == d:
                    nakit = adet * V[d, ev[k]["j"]] * (1 - HISSE_YON)
                    xu_birim[i] = nakit * (1 - xu_yon) / xuv[d]
                    poz[i] = None
        adaylar = sorted(giris.get(d, []), key=lambda k: -ev[k]["verim"])
        for k in adaylar:
            bos = [i for i in range(n) if poz[i] is None]
            if not bos:
                atlanan += 1
                continue
            i = bos[0]
            nakit = xu_birim[i] * xuv[d] * (1 - xu_yon)
            p = V[d, ev[k]["j"]]
            poz[i] = (k, nakit * (1 - HISSE_YON) / p)
            xu_birim[i] = 0.0
            islem += 1
        toplam = 0.0
        for i in range(n):
            if poz[i] is None:
                toplam += xu_birim[i] * xuv[d]
            else:
                k, adet = poz[i]
                toplam += adet * V[d, ev[k]["j"]]
        deger[d - bas] = toplam
    return deger, islem, atlanan


def yillik(d):
    yil = (len(d) - 1) / 252.0
    return ((d[-1] / d[0]) ** (1 / yil) - 1) * 100 if yil > 0 and d[-1] > 0 else np.nan


def mdd(d):
    return ((d / np.maximum.accumulate(d)) - 1).min() * 100


def yil_yil(deger, xd, idx):
    out = []
    for yl in sorted(set(idx.year)):
        m = np.where(idx.year == yl)[0]
        if len(m) < 5:
            continue
        a0, a1 = deger[max(m[0] - 1, 0)], deger[m[-1]]
        x0, x1 = xd[max(m[0] - 1, 0)], xd[m[-1]]
        out.append(f"{yl}: {(a1 / a0 - 1) * 100:+.0f}% (XU {(x1 / x0 - 1) * 100:+.0f}%)")
    return " | ".join(out)


def main():
    f = kt.olaylari_oku()
    fiyat = kt.indir(sorted(set(f["kod"])))
    xu = yf.download("XU100.IS", period="5y", interval="1d", auto_adjust=False, progress=False)["Close"]
    if isinstance(xu, pd.DataFrame):
        xu = xu.iloc[:, 0]
    xu = xu.dropna()
    xu.index = kt.gunle(xu.index)
    tum = pd.DataFrame(fiyat).sort_index().ffill()
    gunler = tum.index
    V = tum.values
    xuv = xu.reindex(gunler).ffill().bfill().values
    kol = {s: i for i, s in enumerate(tum.columns)}
    print("hisse", len(fiyat), "gun", len(gunler), gunler[0].date(), "-", gunler[-1].date())
    yfd = kt.yf_temettu(list(fiyat))
    ev_tum = kp.olay_listesi(f, gunler, V, kol, yfd)
    print("dogrulanmis olay:", len(ev_tum))
    tum_j = np.arange(V.shape[1])

    for ad, vmin, lmin in FILTRELER:
        ev = [o for o in ev_tum if o["verim"] >= vmin and o["lead"] >= lmin]
        ev.sort(key=lambda o: o["e"])
        if len(ev) < 20:
            print(f"\n### {ad}: olay az ({len(ev)})")
            continue
        bas = min(o["e"] for o in ev) - 1
        son = max(o["x"] for o in ev)
        xd = xuv[bas:son + 1] / xuv[bas]
        idx = gunler[bas:son + 1]
        print(f"\n################ {ad}  olay {len(ev)}  donem {gunler[bas].date()} - {gunler[son].date()}  "
              f"XU100 +{(xd[-1] - 1) * 100:.0f}% yillik {yillik(xd):+.1f}% maxDD {mdd(xd):.1f}%")
        for xy in XU_YONLER:
            print(f"== XU100 gecis maliyeti her yon %{xy * 100:.1f}")
            for n in NLER:
                deger, islem, atl = simule_xu(ev, n, V, xuv, bas, son, xy)
                yl, xyl = yillik(deger), yillik(xd)
                print(f"-- N={n:2d}: toplam {(deger[-1] - 1) * 100:+6.0f}%  yillik {yl:+5.1f}%  maxDD {mdd(deger):5.1f}%  "
                      f"islem {islem} atlanan {atl} | XU100'e gore yillik fark {yl - xyl:+5.1f} puan")
                print("   " + yil_yil(deger, xd, idx))
                if n == 10 and xy == XU_YONLER[0]:
                    sonuc = []
                    for _ in range(PLASEBO_N):
                        ev2 = []
                        for o in ev:
                            for _ in range(20):
                                j2 = int(RNG.choice(tum_j))
                                if np.isfinite(V[o["e"], j2]) and np.isfinite(V[o["x"], j2]) and V[o["e"], j2] > 0:
                                    ev2.append(dict(o, j=j2))
                                    break
                        d2, _, _ = simule_xu(ev2, n, V, xuv, bas, son, xy)
                        sonuc.append(yillik(d2) - xyl)
                    sonuc = np.array(sonuc)
                    gercek = yl - xyl
                    print(f"   plasebo (N=10, ayni gunlerde rastgele hisse): XU100'e gore yillik fark ort {sonuc.mean():+.1f} "
                          f"med {np.median(sonuc):+.1f} | gercek {gercek:+.1f} | plaseboda >= gercek %{100 * (sonuc >= gercek).mean():.0f}")
    print("\nNot: XU100'u islem gorebilir (ETF/fon) varsayar; CSV Subat-Temmuz duyurularini kapsar.")


if __name__ == "__main__":
    sys.exit(main())
