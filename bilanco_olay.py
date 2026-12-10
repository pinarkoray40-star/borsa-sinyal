"""Bilanco olay testi: GERCEK KAP aciklama gunu + saati ile.
1) Surpriz kovalari (net kar/marj/ROE ivmesi) -> aciklama sonrasi surukleme (20/60/120g, evrene gore)
2) Iyi bilanco verip UCANLAR vs UCMAYANLAR: aciklama ONCESI ozellikleri (ret, rs, zirve, bant, hacim...)
3) Aciklama oncesi ozellik -> aciklama penceresi getirisi (aciklama gunu onceden bilinirse islem yapilir mi)
Giris: tepki gununun KAPANISI (tepki gunu = aciklamadan sonraki ilk seans). Yatirim tavsiyesi degildir."""
import sys

import numpy as np
import pandas as pd

BOLUM = pd.Timestamp("2024-07-01")
HORIZON = (20, 60, 120)
KAPANIS_DK = 18 * 60
OZ = ["ret5", "ret20", "ret60", "rs60", "hi252", "band60", "volr", "vola20", "likr"]
SEED = 7
CIKTI = "bilanco_olay.csv"


def veri_yukle():
    import bilanco_test as bt
    from tavan_aday import sembol_oku
    w = bt.bilanco_yukle()
    closes, tl = bt.fiyatlar(sembol_oku())
    tl = tl.reindex(index=closes.index, columns=closes.columns)
    return w, closes, tl


def evren_ort(df, liq):
    A, L = df.values, liq.values
    out = np.full(len(df), np.nan)
    for i in range(len(df)):
        x = A[i][L[i] & ~np.isnan(A[i])]
        if len(x) >= 50:
            lo, hi = np.quantile(x, [0.01, 0.99])
            out[i] = np.clip(x, lo, hi).mean()
    return pd.Series(out, index=df.index)


def kume_t(d, kol, grp, a, b):
    """aylik kumelerde (grp==a) - (grp==b) ort farki, t."""
    farklar = []
    for _, g in d.groupby("kume"):
        ga, gb = g[g[grp] == a][kol].dropna(), g[g[grp] == b][kol].dropna()
        if len(ga) >= 3 and len(gb) >= 3:
            farklar.append(ga.mean() - gb.mean())
    if len(farklar) < 6:
        return np.nan, len(farklar)
    f = np.array(farklar)
    sd = f.std(ddof=1)
    return (f.mean() / (sd / np.sqrt(len(f))) if sd > 0 else 0.0), len(f)


def auc_z(x1, x0):
    x1, x0 = pd.Series(x1).dropna(), pd.Series(x0).dropna()
    n1, n0 = len(x1), len(x0)
    if n1 < 20 or n0 < 20:
        return np.nan, np.nan
    r = pd.concat([x1, x0]).rank().values
    auc = (r[:n1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)
    z = (auc - 0.5) / np.sqrt((n1 + n0 + 1) / (12 * n1 * n0))
    return auc, z


def olaylar_kur(kap_yol, w, closes, tl):
    idx = closes.index
    r1 = closes.pct_change()
    med60 = tl.rolling(60, min_periods=30).median()
    lik_rank = med60.rank(axis=1, pct=True)
    liq = lik_rank >= 0.3
    F = {"ret5": closes / closes.shift(5) - 1, "ret20": closes / closes.shift(20) - 1,
         "ret60": closes / closes.shift(60) - 1,
         "hi252": closes / closes.rolling(252, min_periods=200).max() - 1,
         "band60": closes.rolling(60).max() / closes.rolling(60).min() - 1,
         "volr": tl.rolling(5).mean() / med60, "vola20": r1.rolling(20).std(),
         "likr": lik_rank}
    mk60 = F["ret60"].where(liq).mean(axis=1)
    F["rs60"] = F["ret60"].sub(mk60, axis=0)
    fwd = {h: closes.shift(-h) / closes - 1 for h in (1, 3) + HORIZON}
    U = {h: evren_ort(fwd[h], liq).values for h in fwd}

    kap = pd.read_csv(kap_yol, dtype=str)
    kap["dt"] = pd.to_datetime(kap["yayin"], format="%d.%m.%Y %H:%M:%S", errors="coerce")
    kap["yil"] = pd.to_numeric(kap["yil"], errors="coerce")
    kap["donem"] = pd.to_numeric(kap["donem"], errors="coerce")
    kap = kap.dropna(subset=["dt", "yil", "donem"])
    kap = kap[kap["donem"].isin([1, 2, 3, 4])].copy()
    kap["yil"], kap["donem"] = kap["yil"].astype(int), kap["donem"].astype(int)
    kap["kod"] = kap["kod"].fillna("").str.split(",")
    kap = kap.explode("kod")
    kap["kod"] = kap["kod"].str.strip()
    kap = kap[kap["kod"].isin(closes.columns)]
    kap = kap.sort_values("dt").drop_duplicates(["kod", "yil", "donem"], keep="first")
    print(f"KAP bilanco kaydi (fiyati olan hisse, tekil): {len(kap)}")

    w = w.copy()
    w["yil"], w["ay"] = w["yil"].astype(int), w["ay"].astype(int)
    w["donem"] = w["ay"] // 3
    ev = kap.merge(w[["kod", "yil", "donem", "d_opm", "d_nm", "d_roe", "roe"]],
                   on=["kod", "yil", "donem"], how="inner")
    print(f"bilanco verisiyle eslesen olay: {len(ev)}")

    d0 = ev["dt"].dt.normalize().values
    sonra = (ev["dt"].dt.hour * 60 + ev["dt"].dt.minute >= KAPANIS_DK).values
    pr = np.where(sonra, idx.searchsorted(d0, side="right"), idx.searchsorted(d0, side="left"))
    ev["pr"] = pr
    ev = ev[(ev["pr"] < len(idx)) & (ev["pr"] - 1 >= 260)].copy()
    pr = ev["pr"].values
    pb = pr - 1
    ci = closes.columns.get_indexer(ev["kod"])
    ev["tarih"] = idx[pr]
    ev["kume"] = ev["tarih"].dt.to_period("M").astype(str)
    ev["yil_t"] = ev["tarih"].dt.year
    ev["ex1"] = (fwd[1].values[pb, ci] - U[1][pb]) * 100
    ev["ex3"] = (fwd[3].values[pb, ci] - U[3][pb]) * 100
    for h in HORIZON:
        ev[f"ex{h}"] = (fwd[h].values[pr, ci] - U[h][pr]) * 100
    for f in OZ:
        ev[f] = F[f].values[pb, ci]
    ev = ev[(ev["likr"] >= 0.3) & ev["ex3"].notna() & ev["ex1"].notna()].copy()

    # surpriz: ayni donemdeki olaylar icinde ivme siralamasi
    def sur(g):
        rk = g[["d_opm", "d_nm", "d_roe"]].rank(pct=True).mean(axis=1)
        return rk.rank(pct=True) if len(g) >= 60 else pd.Series(np.nan, index=g.index)
    ev["sur"] = ev.groupby(["yil", "donem"], group_keys=False).apply(sur)
    ev = ev.dropna(subset=["sur"]).copy()
    ev["q"] = np.ceil(ev["sur"] * 5).clip(1, 5).astype(int)
    for c in ["ex1", "ex3"] + [f"ex{h}" for h in HORIZON]:
        lo, hi = ev[c].quantile([0.01, 0.99])
        ev[c] = ev[c].clip(lo, hi)
    ev["yarim"] = np.where(ev["tarih"] < BOLUM, "Y1", "Y2")
    return ev


def tablo_surpriz(ev, out):
    out.append("=" * 88)
    out.append("1) SURPRIZ KOVALARI (Q5 = en iyi ivme): evrene gore fazla getiri, puan")
    out.append("   giris = tepki gunu kapanisi; tepki = aciklama oncesi kapanis -> tepki gunu kapanisi")
    out.append("=" * 88)
    out.append(" kova     n  tepki(1g)    3g     20g    60g   120g")
    for q in range(1, 6):
        g = ev[ev["q"] == q]
        out.append(f"  Q{q} {len(g):6d}  {g['ex1'].mean():+7.2f} {g['ex3'].mean():+7.2f} "
                   f"{g['ex20'].mean():+6.1f} {g['ex60'].mean():+6.1f} {g['ex120'].mean():+6.1f}")
    res = {}
    satir = "Q5-Q1      "
    for c in ["ex1", "ex3", "ex20", "ex60", "ex120"]:
        fark = ev[ev.q == 5][c].mean() - ev[ev.q == 1][c].mean()
        t, k = kume_t(ev, c, "q", 5, 1)
        res[c] = (fark, t)
        satir += f" {fark:+6.1f}(t{t:4.1f})" if not np.isnan(t) else f" {fark:+6.1f}(t -)"
    out.append(satir)
    for c in ["ex60", "ex120"]:
        s = f"  {c}: "
        for ad, d in [("Y1", ev[ev.yarim == "Y1"]), ("Y2", ev[ev.yarim == "Y2"]),
                      ("2022 haric", ev[ev.yil_t != 2022])]:
            f = d[d.q == 5][c].mean() - d[d.q == 1][c].mean()
            s += f"{ad} {f:+5.1f}  "
        out.append(s)
    s = "  yil yil Q5-Q1 (60g): "
    for y in sorted(ev["yil_t"].unique()):
        d = ev[ev.yil_t == y]
        s += f"{y}: {d[d.q == 5]['ex60'].mean() - d[d.q == 1]['ex60'].mean():+5.1f}(n{len(d)})  "
    out.append(s)
    # permütasyon
    rng = np.random.default_rng(SEED)
    gercek = ev[ev.q == 5]["ex60"].mean() - ev[ev.q == 1]["ex60"].mean()
    gruplar = [g["ex60"].values for _, g in ev.groupby(["yil", "donem"])]
    sayac, N = 0, 300
    for _ in range(N):
        d5, d1 = [], []
        for v in gruplar:
            p = np.ceil(rng.permutation(len(v)).argsort() / len(v) * 5 + 1e-9)
            p = np.clip(p, 1, 5)
            d5.append(v[p == 5])
            d1.append(v[p == 1])
        f = np.concatenate(d5).mean() - np.concatenate(d1).mean()
        sayac += f >= gercek
    out.append(f"  rastgele etiketle Q5-Q1 (60g) gercegi gecen: {sayac}/{N}  (p~{(sayac + 1) / (N + 1):.3f})")
    return res, (sayac + 1) / (N + 1)


def tablo_ucan(ev, out):
    out.append("=" * 88)
    iyi = ev[ev["sur"] >= 0.7].copy()
    ust = iyi["ex3"].quantile(0.75)
    alt = iyi["ex3"].median()
    iyi["grp"] = np.where(iyi["ex3"] >= ust, "ucan", np.where(iyi["ex3"] <= alt, "ucmayan", ""))
    ucan, ucmayan = iyi[iyi.grp == "ucan"], iyi[iyi.grp == "ucmayan"]
    out.append("2) IYI BILANCO (surpriz ilk %30) VERIP UCANLAR vs UCMAYANLAR - ACIKLAMA ONCESI OZELLIKLER")
    out.append(f"   ucan = 3 gunluk fazla getiri ilk %25 (>= {ust:+.1f}), ucmayan = alt yarisi (<= {alt:+.1f})")
    out.append(f"   iyi olay {len(iyi)}, ucan {len(ucan)}, ucmayan {len(ucmayan)}")
    out.append("   AUC>0.5: ozellik yuksek olan daha cok uciyor; |z|>=2.6 dikkate deger (9 ozellik)")
    out.append("=" * 88)
    out.append(f" {'ozellik':<8}{'ucan med':>10}{'ucmayan med':>13}{'AUC':>7}{'z':>7}")
    sonuc = []
    for f in OZ:
        a, z = auc_z(ucan[f], ucmayan[f])
        sonuc.append((f, a, z))
        out.append(f" {f:<8}{ucan[f].median():10.3f}{ucmayan[f].median():13.3f}"
                   f"{a:7.3f}{z:7.1f}")
    return sonuc


def tablo_onceden(ev, out):
    out.append("=" * 88)
    out.append("3) ACIKLAMA ONCESI OZELLIK KOVALARI -> aciklama penceresi (3g: oncesi kapanis -> tepki+2g)")
    out.append("   (aciklama gunu onceden biliniyorsa islem yapilabilir; yonu bilinmeyen haber, ortalamaya bakilir)")
    out.append("=" * 88)
    out.append(f"  tum olaylar ort 3g fazla getiri: {ev['ex3'].mean():+.2f}   1g: {ev['ex1'].mean():+.2f}")
    out.append(f" {'ozellik':<8} Q1     Q2     Q3     Q4     Q5   | Q5-Q1  t   | Y1    Y2   | n")
    sonuc = []
    for f in OZ:
        d = ev.dropna(subset=[f]).copy()
        d["fq"] = d.groupby(["yil", "donem"])[f].transform(
            lambda s: np.ceil(s.rank(pct=True) * 5).clip(1, 5)).astype(int)
        m = [d[d.fq == k]["ex3"].mean() for k in range(1, 6)]
        fark = m[4] - m[0]
        t, _ = kume_t(d, "ex3", "fq", 5, 1)
        fy = []
        for y in ("Y1", "Y2"):
            dd = d[d.yarim == y]
            fy.append(dd[dd.fq == 5]["ex3"].mean() - dd[dd.fq == 1]["ex3"].mean())
        sonuc.append((f, fark, t, fy[0], fy[1]))
        out.append(f" {f:<8}" + " ".join(f"{x:+6.2f}" for x in m) +
                   f" | {fark:+5.2f} {t:4.1f} | {fy[0]:+5.2f} {fy[1]:+5.2f} | {len(d)}")
    return sonuc


def calistir(w, closes, tl, kap_yol):
    ev = olaylar_kur(kap_yol, w, closes, tl)
    out = [f"olay (surprizli, likit): {len(ev)}  hisse: {ev['kod'].nunique()}  "
           f"{ev['tarih'].min().date()} -> {ev['tarih'].max().date()}"]
    out.append("yil: " + "  ".join(f"{y}:{n}" for y, n in ev["yil_t"].value_counts().sort_index().items()))
    res, p = tablo_surpriz(ev, out)
    ucan = tablo_ucan(ev, out)
    onc = tablo_onceden(ev, out)
    out.append("=" * 88)
    out.append("OZET")
    out.append("=" * 88)
    f60, t60 = res["ex60"]
    f120, t120 = res["ex120"]
    y60 = [ev[(ev.yarim == y) & (ev.q == 5)]["ex60"].mean() - ev[(ev.yarim == y) & (ev.q == 1)]["ex60"].mean()
           for y in ("Y1", "Y2")]
    surukleme = (t60 >= 2 or t120 >= 2) and min(y60) > 0 and p < 0.05
    out.append(f"Surukleme: Q5-Q1 60g {f60:+.1f} (t {t60:.1f}), 120g {f120:+.1f} (t {t120:.1f}); "
               f"Y1 {y60[0]:+.1f} Y2 {y60[1]:+.1f}; rastgele p~{p:.3f}")
    out.append("  -> " + ("SURUKLEME VAR (t>=2, iki yari pozitif, p<0.05)" if surukleme
                          else "surukleme zayif/tutarsiz"))
    en = sorted(ucan, key=lambda x: -abs(x[2] if not np.isnan(x[2]) else 0))[:3]
    out.append("Ucan-ucmayan en ayiran ozellik: " +
               ", ".join(f"{f} (AUC {a:.2f}, z {z:.1f})" for f, a, z in en))
    guclu = [(f, fk, t, a, b) for f, fk, t, a, b in onc if abs(t) >= 2.6 and a * b > 0]
    out.append("Aciklama oncesi kural adaylari (|t|>=2.6, iki yari ayni isaret): " +
               (", ".join(f"{f} {fk:+.2f}(t{t:.1f})" for f, fk, t, a, b in guclu) if guclu else "yok"))
    out.append("Uyari: 9 ozellik x cok test, hayatta kalan hisse listesi, son gun gece aciklamalari; "
               "oncelik: surukleme ve ozet kararina bak.")
    txt = "\n".join(out)
    print(txt)
    ev.to_csv(CIKTI, index=False)
    return ev


def main():
    kap_yol = sys.argv[1] if len(sys.argv) > 1 else "kap_bilanco_olaylar.csv"
    w, closes, tl = veri_yukle()
    print(f"bilanco olay-hisse: {len(w)}  fiyat: {closes.shape[1]} hisse, "
          f"{closes.index[0].date()} -> {closes.index[-1].date()}", flush=True)
    calistir(w, closes, tl, kap_yol)


if __name__ == "__main__":
    main()
