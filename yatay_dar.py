# -*- coding: utf-8 -*-
"""
Yatay hacim - dar bant sinavi (yatay_hacim.py ve yatay_saglam.py ayni klasorde olmali)

Soru: sessiz birikimde bant daraldikca (%25 -> %10) 120 ve 252 gun farki gercekten
artiyor mu? Onceki testte W60 K5 icin 120g fark: B40 +3, B35 +5, B30 +11, B25 +13, B20 +30 (n=84).

Her pencere (W60/120/250) x bant (%10/15/20/25) x hacim kati (3/4/5), yon = sessiz birikim:
  - stop %25 / 252 gun: sinyal ort - rastgele ort, gecen/20, plasebo, iki yari, 2022 haric
  - sabit vade 120 ve 252 gun: evren farki, t (ay kumelemeli)
  - 'siralama uyumu': bant genisledikce fark azaliyor mu (rank korelasyonu)
"""
import sys

import numpy as np
import pandas as pd

import yatay_hacim as yh
from yatay_hacim import (MALIYET, MAXD, VOL_PENCERE, ADV_MIN, kume_t, stop_sonuc, semboller, veri_yukle)
import yatay_saglam as ys

PENC = (60, 120, 250)
BANTLAR = (0.10, 0.15, 0.20, 0.25)
KATLAR = (3, 4, 5)
SEED = 41


def hazirla(C, V):
    T, N = C.shape
    prev = C.shift(1)
    R1 = (C / prev - 1).values
    vmed = V.shift(1).rolling(VOL_PENCERE, min_periods=40).median()
    VK = (V / vmed.where(vmed > 0)).values
    adv = (C * V).shift(1).rolling(20, min_periods=15).median()
    OK = (adv >= ADV_MIN) & C.notna()
    env = dict(T=T, N=N, Cn=C.values.astype(float), OKn=OK.values, R1=R1, VK=VK,
               dates=C.index, tick=list(C.columns), BAND={}, F={}, UH={})
    for h in (120, 252):
        F = C.shift(-h) / C - 1
        env["F"][h] = F.values
        env["UH"][h] = F.where(OK).mean(axis=1).values
    env["F120"] = env["F"][120]
    env["U"] = env["UH"][120]
    for W in PENC:
        hi = prev.rolling(W, min_periods=int(W * 0.9)).max()
        lo = prev.rolling(W, min_periods=int(W * 0.9)).min()
        env["BAND"][W] = (hi / lo - 1).values
    return env


def vade_fark(env, ev, h):
    T, dates = env["T"], env["dates"]
    ex, dt = [], []
    for (e, j) in ev:
        if e + h < T:
            r = env["F"][h][e, j]
            u = env["UH"][h][e]
            if np.isfinite(r) and np.isfinite(u):
                ex.append(r - MALIYET - u)
                dt.append(dates[e])
    if len(ex) < 8:
        return len(ex), np.nan, np.nan
    ex = np.array(ex) * 100
    return len(ex), ex.mean(), kume_t(ex, pd.DatetimeIndex(dt).strftime("%Y-%m"))


def sira_uyumu(xs, ys_):
    """Bant (xs) ile fark (ys_) arasi rank korelasyonu; -1 = bant daraldikca fark artiyor."""
    p = [(x, y) for x, y in zip(xs, ys_) if np.isfinite(y)]
    if len(p) < 3:
        return np.nan
    a = pd.Series([q[0] for q in p]).rank().values
    b = pd.Series([q[1] for q in p]).rank().values
    if a.std() == 0 or b.std() == 0:
        return np.nan
    return float(np.corrcoef(a, b)[0, 1])


def calistir(C, V):
    env = hazirla(C, V)
    T, Cn = env["T"], env["Cn"]
    rng = np.random.default_rng(SEED)
    cache = {}

    def tek(e, j):
        k = (e, j)
        if k not in cache:
            seg = Cn[e:e + MAXD + 1, j]
            cache[k] = stop_sonuc(seg) if np.isfinite(seg).all() else np.nan
        return cache[k]

    gc = {}

    def gecerli(j):
        if j not in gc:
            v = env["OKn"][:T - MAXD, j] & np.isfinite(Cn[:T - MAXD, j]) & np.isfinite(Cn[MAXD:, j])
            gc[j] = np.flatnonzero(v)
        return gc[j]

    print(f"\nHisse {env['N']}, gun {T}, {env['dates'][0].date()} .. {env['dates'][-1].date()}")
    sonuc = {}
    f252 = {}
    for W in PENC:
        for B in BANTLAR:
            for K in KATLAR:
                ev = ys.ayar_olaylari(env, W, B, K, "sakin")
                sonuc[(W, B, K)] = ys.degerlendir(env, ev, rng, tek, gecerli)
                f252[(W, B, K)] = vade_fark(env, ev, 252)

    print("\n" + "=" * 90)
    print("1) MATRIS: hucre = (stop ort - rastgele ort) puan / gecen cekilis; '*' = SAGLAM; n<30 ise 'k' ekli")
    print("=" * 90)
    for W in PENC:
        print(f"\nW{W}    hacim kati K ->  " + "".join(f"{K:>10}" for K in KATLAR))
        for B in BANTLAR:
            hucre = []
            for K in KATLAR:
                r = sonuc[(W, B, K)]
                if "gecen" not in r:
                    hucre.append(f"{'n<10':>10}")
                else:
                    ek = "*" if ys.bayrak(r) else ("k" if r["n"] < 30 else " ")
                    hucre.append(f"{r['ort'] - r['r_ort']:+4.0f}/{r['gecen']:>2}{ek}".rjust(10))
            print(f"  bant %{int(B*100):<2}               " + "".join(hucre))
        print("  n (tam sureli stop): " + "  ".join(
            f"B{int(B*100)}:" + "/".join(str(sonuc[(W, B, K)]['n']) for K in KATLAR) for B in BANTLAR))

    print("\n" + "=" * 90)
    print("2) BANT DARALDIKCA (vade farki puan, t): bant %25 -> %20 -> %15 -> %10")
    print("   120g ve 252g = ayni giris gunu likit evren ortalamasina gore fark")
    print("=" * 90)
    uyum120, uyum252, uyum_stop = [], [], []
    for W in PENC:
        for K in KATLAR:
            s120, s252, sst, ns = [], [], [], []
            for B in BANTLAR[::-1]:  # 0.25 -> 0.10
                r = sonuc[(W, B, K)]
                s120.append(r.get("f_ort", np.nan))
                s252.append(f252[(W, B, K)][1])
                sst.append(r["ort"] - r["r_ort"] if "gecen" in r else np.nan)
                ns.append(r.get("f_n", 0))
            xs = list(range(len(s120)))  # 0=en genis ... 3=en dar
            # bant genisledikce fark azalmali -> en dar indeksi buyuk; korelasyon (genislik, fark) negatif beklenir
            gen = [3 - x for x in xs]
            u1, u2, u3 = sira_uyumu(gen, s120), sira_uyumu(gen, s252), sira_uyumu(gen, sst)
            uyum120.append(u1)
            uyum252.append(u2)
            uyum_stop.append(u3)
            print(f" W{W:<3}K{K}  120g: " + " ".join(f"{fx(v,1):>6}" for v in s120) +
                  f" | 252g: " + " ".join(f"{fx(v,1):>6}" for v in s252) +
                  f" | uyum {fx(u1,1)}/{fx(u2,1)}  n120: " + "/".join(str(n) for n in ns))

    print("\n" + "=" * 90)
    print("3) AYRINTI (n>=30): ort/med/kaz% | rastgele | gecen plas | Y1 Y2 22haric | 120g t | 252g t")
    print("=" * 90)
    for (W, B, K), r in sonuc.items():
        if r.get("n", 0) < 30 or "gecen" not in r:
            continue
        n2, f2, t2 = f252[(W, B, K)]
        print(f" W{W:<3}B{int(B*100):<2}K{K} n{r['n']:>4} | {ys.fx(r['ort'])} {ys.fx(r['med'])} {r['kaz']:.0f}% | "
              f"{ys.fx(r['r_ort'])} | {r['gecen']:>2} {r['p_gecen']:>2} | "
              f"{ys.fx(r['y1'][0]-r['y1'][1])} {ys.fx(r['y2'][0]-r['y2'][1])} {ys.fx(r['h22'][0]-r['h22'][1])} | "
              f"{ys.fx(r.get('f_ort'),1)} t{ys.fx(r.get('f_t'),1)} | {ys.fx(f2,1)} t{ys.fx(t2,1)}{' *' if ys.bayrak(r) else ''}")

    # ---------------- ozet
    dar = [(k, r) for k, r in sonuc.items() if k[1] <= 0.20 and r.get("n", 0) >= 30 and "gecen" in r]
    bay = sum(ys.bayrak(r) for _, r in dar)
    poz120 = sum(1 for _, r in dar if np.isfinite(r.get("f_ort", np.nan)) and r["f_ort"] > 0)
    t2 = [k for k, r in dar if np.isfinite(r.get("f_t", np.nan)) and r["f_t"] >= 2]
    t252 = [k for k in f252 if k[1] <= 0.20 and sonuc[k].get("n", 0) >= 30 and np.isfinite(f252[k][2]) and f252[k][2] >= 2]
    gecerli_u = [u for u in uyum120 if np.isfinite(u)]
    print("\n" + "=" * 90)
    print("OZET")
    print("=" * 90)
    print(f"Dar bant (%10-20, n>=30) ayar: {len(dar)}; SAGLAM: {bay}; 120g fark pozitif: {poz120}")
    print(f"120g t>=2: {len(t2)} ayar {t2}")
    print(f"252g t>=2: {len(t252)} ayar {t252}")
    if gecerli_u:
        print(f"Siralama uyumu 120g (negatif = daraldikca artiyor): ortalama {np.mean(gecerli_u):+.2f}, "
              f"{sum(u <= -0.8 for u in gecerli_u)}/{len(gecerli_u)} ayar <= -0.8")
    guclu = len(dar) > 0 and bay / len(dar) >= 0.5 and (t2 or t252)
    kismen = len(dar) > 0 and bay / len(dar) >= 0.3
    if guclu:
        print("SONUC: IZ SURUYOR - dar bantta fark artiyor ve t>=2 var; portfoy simulasyonuna degebilir.")
    elif kismen:
        print("SONUC: KISMEN - bir miktar iz var ama t<2 / ornek kucuk; temkinli.")
    else:
        print("SONUC: KAPAT - dar bantta iz surmuyor (ya da ornek cok kucuk).")
    print("Not: bant daraldikca n dusuyor; 'k' isaretli hucreler 30'dan az islem, guvenme.")
    return sonuc


def fx(x, d=0):
    return ys.fx(x, d)


def main():
    syms = semboller()
    print(f"{len(syms)} sembol okundu")
    C, V = veri_yukle(syms)
    print(f"{C.shape[1]} hisse yuklendi")
    if C.shape[1] < 50:
        print("Yetersiz veri; durduruldu")
        sys.exit(1)
    calistir(C, V)


if __name__ == "__main__":
    main()
