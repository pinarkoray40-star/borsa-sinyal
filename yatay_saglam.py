# -*- coding: utf-8 -*-
"""
Yatay hacim - saglamlik testi (yatay_hacim.py'yi ice aktarir; ayni klasorde olmali)

Soru: 'sessiz birikim' (yatay bant + hacim patlamasi + gun getirisi |x|<%2) ailesinde
komsu ayarlar da tutarli mi, yoksa 3 ADAY sansla mi cikti?

Her ayar icin (izleyen stop %25, azami 252 gun, tam sureli islemler):
  - sinyal ort vs ayni giris gunu rastgele likit hisse (20 cekilis)  -> gecen/20
  - PLASEBO: ayni hisseler, rastgele giris gunleri (20 cekilis)      -> plasebo gecen/20
  - iki yari (2024-07-01), 2022 haric, en iyi 5 islem cikarilinca
  - 120 gun sabit vade evren farki (t, ay kumelemeli)
Kontrol: ayni ayarlar 'asagi' ve 'yukari' yonde (aile gercekse bunlar zayif olmali).
"""
import sys

import numpy as np
import pandas as pd

import yatay_hacim as yh
from yatay_hacim import (MALIYET, MAXD, RANDOM_N, GUNLUK, LIMIT_GUNLUK, YARI, ADV_MIN,
                         VOL_PENCERE, olaylar, kume_t, stop_sonuc, semboller, veri_yukle)

PENC = (60, 120)
BANTLAR = (0.20, 0.25, 0.30, 0.35, 0.40)
KATLAR = (3, 4, 5, 7, 10)
KONTROL_B = (0.25, 0.30, 0.35)
KONTROL_K = (5, 7)
SEED = 23


def hazirla(C, V):
    T, N = C.shape
    prev = C.shift(1)
    R1 = (C / prev - 1).values
    vmed = V.shift(1).rolling(VOL_PENCERE, min_periods=40).median()
    VK = (V / vmed.where(vmed > 0)).values
    adv = (C * V).shift(1).rolling(20, min_periods=15).median()
    OK = (adv >= ADV_MIN) & C.notna()
    F = C.shift(-120) / C - 1
    U = F.where(OK).mean(axis=1).values
    BAND = {}
    for W in PENC:
        hi = prev.rolling(W, min_periods=int(W * 0.9)).max()
        lo = prev.rolling(W, min_periods=int(W * 0.9)).min()
        BAND[W] = (hi / lo - 1).values
    return dict(T=T, N=N, Cn=C.values.astype(float), OKn=OK.values, R1=R1, VK=VK,
                BAND=BAND, F120=F.values, U=U, dates=C.index, tick=list(C.columns))


def ayar_olaylari(env, W, B, K, yon):
    R1 = env["R1"]
    with np.errstate(invalid="ignore"):
        if yon == "sakin":
            dm = np.abs(R1) < GUNLUK
        elif yon == "asagi":
            dm = (R1 <= -GUNLUK) & (R1 > -LIMIT_GUNLUK)
        else:
            dm = (R1 >= GUNLUK) & (R1 < LIMIT_GUNLUK)
        mask = (env["BAND"][W] <= B) & (env["VK"] >= K) & dm & env["OKn"]
    T, Cn = env["T"], env["Cn"]
    out = []
    for (i, j) in olaylar(mask):
        e = i + 1
        if e < T and np.isfinite(Cn[e, j]):
            out.append((e, j))
    return out


def alt(sig, mat, mask):
    if mask.sum() < 10:
        return np.nan, np.nan, -1
    s = sig[mask].mean() * 100
    r = np.nanmean(mat[mask], axis=0) * 100
    return s, float(np.nanmean(r)), int((r < s).sum())


def degerlendir(env, ev, rng, tek, gecerli):
    T, Cn, OKn, dates = env["T"], env["Cn"], env["OKn"], env["dates"]
    qe, qj, sig, f, fd = [], [], [], [], []
    for (e, j) in ev:
        if e + MAXD <= T - 1:
            s = tek(e, j)
            if np.isfinite(s):
                qe.append(e)
                qj.append(j)
                sig.append(s - MALIYET)
        if e + 120 < T:
            r = env["F120"][e, j]
            u = env["U"][e]
            if np.isfinite(r) and np.isfinite(u):
                f.append(r - MALIYET - u)
                fd.append(dates[e])
    res = dict(n=len(sig))
    if len(f) >= 8:
        fa = np.array(f) * 100
        res["f_n"] = len(f)
        res["f_ort"] = fa.mean()
        res["f_t"] = kume_t(fa, pd.DatetimeIndex(fd).strftime("%Y-%m"))
    if len(sig) < 10:
        return res
    sig = np.array(sig)
    rnd = np.full((len(sig), RANDOM_N), np.nan)
    pls = np.full((len(sig), RANDOM_N), np.nan)
    for q, (e, j) in enumerate(zip(qe, qj)):
        ad = np.flatnonzero(OKn[e, :] & np.isfinite(Cn[e, :]) & np.isfinite(Cn[e + MAXD, :]))
        if len(ad):
            for z, jj in enumerate(rng.choice(ad, size=RANDOM_N, replace=True)):
                s2 = tek(e, int(jj))
                if np.isfinite(s2):
                    rnd[q, z] = s2 - MALIYET
        ge = gecerli(j)
        if len(ge):
            for z, ee in enumerate(rng.choice(ge, size=RANDOM_N, replace=True)):
                s2 = tek(int(ee), j)
                if np.isfinite(s2):
                    pls[q, z] = s2 - MALIYET
    ents = np.array([dates[e] for e in qe])
    yrs = np.array([d.year for d in ents])
    tum = np.ones(len(sig), bool)
    s_all, r_all, g_all = alt(sig, rnd, tum)
    _, p_all, pg_all = alt(sig, pls, tum)
    srt = np.sort(sig)[::-1]
    res.update(
        ort=s_all, med=float(np.median(sig) * 100), kaz=(sig > 0).mean() * 100,
        top5=(srt[:5].sum() / sig.sum() * 100) if sig.sum() > 0 else np.nan,
        ex5=srt[5:].mean() * 100 if len(srt) > 10 else np.nan,
        r_ort=r_all, gecen=g_all, p_ort=p_all, p_gecen=pg_all,
        y1=alt(sig, rnd, ents < np.datetime64(YARI)),
        y2=alt(sig, rnd, ents >= np.datetime64(YARI)),
        h22=alt(sig, rnd, yrs >= 2023),
        yil={y: alt(sig, rnd, yrs == y) for y in range(2022, 2027)},
    )
    return res


def bayrak(r):
    if r.get("n", 0) < 30 or "gecen" not in r:
        return False
    for k in ("y1", "y2"):
        s, rr, g = r[k]
        if not np.isfinite(s) or not (s > rr):
            return False
    return r["gecen"] >= 15 and r["p_gecen"] >= 15 and r["ort"] > r["r_ort"]


def fx(x, d=0):
    return "  - " if x is None or not np.isfinite(x) else f"{x:+.{d}f}"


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
    for W in PENC:
        for B in BANTLAR:
            for K in KATLAR:
                ev = ayar_olaylari(env, W, B, K, "sakin")
                sonuc[(W, B, K, "sakin")] = degerlendir(env, ev, rng, tek, gecerli)
    for yon in ("asagi", "yukari"):
        for W in PENC:
            for B in KONTROL_B:
                for K in KONTROL_K:
                    ev = ayar_olaylari(env, W, B, K, yon)
                    sonuc[(W, B, K, yon)] = degerlendir(env, ev, rng, tek, gecerli)

    # ---------------- 1) matris
    print("\n" + "=" * 90)
    print("1) SESSIZ BIRIKIM matrisi: hucre = (sinyal ort - rastgele ort) puan / rastgeleyi gecen cekilis")
    print("   '*' = SAGLAM (gecen>=15, plasebo>=15, iki yarida da rastgele ustu, n>=30)")
    print("=" * 90)
    for W in PENC:
        print(f"\nW{W}   hacim katı K ->   " + "".join(f"{K:>9}" for K in KATLAR))
        for B in BANTLAR:
            hucre = []
            for K in KATLAR:
                r = sonuc[(W, B, K, "sakin")]
                if "gecen" not in r:
                    hucre.append(f"{'n<10':>9}")
                else:
                    hucre.append(f"{r['ort'] - r['r_ort']:+4.0f}/{r['gecen']:>2}{'*' if bayrak(r) else ' '}".rjust(9))
            print(f"  bant %{int(B*100):<2}           " + "".join(hucre))
    print("\nIslem sayisi (n, tam sureli):")
    for W in PENC:
        for B in BANTLAR:
            print(f"  W{W} B{int(B*100):<2}: " + " ".join(f"K{K}={sonuc[(W,B,K,'sakin')]['n']}" for K in KATLAR))

    # ---------------- 2) ayrinti
    print("\n" + "=" * 90)
    print("2) AYRINTI (sessiz birikim, n>=30)  ort/med/kaz%/-top5 | rastgele | gecen plas | Y1 Y2 22haric fark | 120g")
    print("=" * 90)
    for (W, B, K, yon), r in sonuc.items():
        if yon != "sakin" or r.get("n", 0) < 30 or "gecen" not in r:
            continue
        print(f" W{W:<3}B{int(B*100):<2}K{K:<2} n{r['n']:>4} | {fx(r['ort'])} {fx(r['med'])} {r['kaz']:.0f}% {fx(r['ex5'])} | "
              f"{fx(r['r_ort'])} | {r['gecen']:>2} {r['p_gecen']:>2} | "
              f"{fx(r['y1'][0]-r['y1'][1])} {fx(r['y2'][0]-r['y2'][1])} {fx(r['h22'][0]-r['h22'][1])} | "
              f"{fx(r.get('f_ort'),1)} t{fx(r.get('f_t'),1)}{' *' if bayrak(r) else ''}")

    # ---------------- 3) kontrol yonler
    print("\n" + "=" * 90)
    print("3) KONTROL: ayni ayarlar asagi ve yukari yonde (aile gercekse bunlar zayif olmali)")
    print("=" * 90)
    for yon in ("sakin", "asagi", "yukari"):
        liste = [r for (W, B, K, y), r in sonuc.items()
                 if y == yon and (yon == "sakin" and B in KONTROL_B and K in KONTROL_K or yon != "sakin")
                 and r.get("n", 0) >= 30 and "gecen" in r]
        if not liste:
            print(f" {yon}: yeterli ayar yok")
            continue
        g = [r["gecen"] for r in liste]
        print(f" {yon:<7} ayar {len(liste):>2}  bayrak {sum(bayrak(r) for r in liste):>2}  "
              f"ort gecen {np.mean(g):.1f}/20  ort fark {np.mean([r['ort']-r['r_ort'] for r in liste]):+.1f} puan")
    print("\nKontrol ayrintisi:")
    for (W, B, K, yon), r in sonuc.items():
        if yon == "sakin" or r.get("n", 0) < 30 or "gecen" not in r:
            continue
        print(f" {yon:<6} W{W:<3}B{int(B*100):<2}K{K} n{r['n']:>4} ort {fx(r['ort'])} rast {fx(r['r_ort'])} "
              f"gecen {r['gecen']:>2} plas {r['p_gecen']:>2}{' *' if bayrak(r) else ''}")

    # ---------------- 4) yil yil
    print("\n" + "=" * 90)
    print("4) YIL YIL (giris yili): sinyal ort / rastgele ort / n degil, fark puan")
    print("=" * 90)
    for key in [(60, 0.30, 5, "sakin"), (120, 0.30, 5, "sakin"), (60, 0.30, 3, "sakin"), (120, 0.30, 3, "sakin")]:
        r = sonuc.get(key)
        if not r or "yil" not in r:
            continue
        print(f" W{key[0]} B{int(key[1]*100)} K{key[2]}: " +
              "  ".join(f"{y}:{fx(v[0]-v[1])}" if np.isfinite(v[0]) else f"{y}:-" for y, v in r["yil"].items()))

    # ---------------- 5) ozet
    sak = [r for (W, B, K, y), r in sonuc.items() if y == "sakin" and r.get("n", 0) >= 30 and "gecen" in r]
    kon = [r for (W, B, K, y), r in sonuc.items() if y != "sakin" and r.get("n", 0) >= 30 and "gecen" in r]
    bs = sum(bayrak(r) for r in sak)
    bk = sum(bayrak(r) for r in kon)
    print("\n" + "=" * 90)
    print("OZET")
    print("=" * 90)
    print(f"Sessiz birikim: {len(sak)} ayarin {bs} tanesi SAGLAM ({100*bs/max(len(sak),1):.0f}%)")
    print(f"Kontrol yonler: {len(kon)} ayarin {bk} tanesi SAGLAM ({100*bk/max(len(kon),1):.0f}%)")
    if sak and bs / len(sak) >= 0.5 and (not kon or bk / len(kon) <= 0.2):
        print("SONUC: AILE TUTARLI - komsu ayarlar da isliyor, kontrol yonler zayif. Portfoy testine gecilebilir.")
    elif sak and bs / len(sak) >= 0.3:
        print("SONUC: KISMEN - bazi komsular isliyor ama aile tam tutarli degil; temkinli ol.")
    else:
        print("SONUC: TUTARSIZ - ilk testteki ADAY'lar buyuk ihtimalle sans / birkac buyuk kazanan.")
    return sonuc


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
