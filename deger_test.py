import glob

import numpy as np
import pandas as pd

from bilanco_test import HORIZON, LAG, bilanco_yukle, fiyatlar, yaz
from tavan_aday import sembol_oku

FAKTOR = ["bp", "ey", "roe", "deger", "ucuz_kalite"]


def main():
    w = bilanco_yukle()
    d = pd.read_csv(glob.glob("**/deger_hisse.csv", recursive=True)[0])
    hisse = d.dropna(subset=["hisse"]).set_index("kod")["hisse"]
    print(f"bilanco olay-hisse: {len(w)}  hisse sayisi verisi: {len(hisse)}",
          flush=True)
    closes, tl = fiyatlar(sembol_oku())
    print(f"fiyat: {closes.shape[1]} hisse, {closes.index[0].date()} -> "
          f"{closes.index[-1].date()}", flush=True)

    # olcek kontrolu: son donemde PD / ozkaynak medyani ~1-3 olmali
    son = None
    for (y, a), g in w.groupby(["yil", "ay"]):
        if len(g) >= 200:
            son = (int(y), int(a), g)
    y, a, g = son
    g = g.set_index("kod")
    mc_son = closes.iloc[-1] * hisse.reindex(closes.columns)
    oran = (mc_son.reindex(g.index) / g["2N"]).dropna()
    med = oran.median()
    olcek = 1000.0 if med > 50 else 1.0
    print(f"olcek kontrol: PD/DD medyan (ham) = {med:.2f} -> olcek x{olcek:.0f}")
    w["2N"] = w["2N"] * olcek
    w["3L"] = w["3L"] * olcek

    med60 = tl.rolling(60, min_periods=30).median()
    lik_rank = med60.rank(axis=1, pct=True)
    fwd = {h: closes.shift(-h) / closes - 1 for h in HORIZON}

    sonuc = {h: {f: [] for f in FAKTOR} for h in HORIZON}
    olay_sayisi = 0
    for (yil, ay), g in w.groupby(["yil", "ay"]):
        avail = (pd.Timestamp(int(yil), int(ay), 1) + pd.offsets.MonthEnd(0)
                 + pd.Timedelta(days=LAG[int(ay)]))
        pos = closes.index.searchsorted(avail)
        if pos >= len(closes):
            continue
        g = g.set_index("kod")
        px = closes.iloc[pos]
        mc = px * hisse.reindex(px.index)
        lik = lik_rank.iloc[pos]
        likit = set(lik[lik >= 0.3].index)
        for h in HORIZON:
            if pos + h >= len(closes):
                continue
            r = fwd[h].iloc[pos].dropna()
            ortak = [k for k in g.index
                     if k in r.index and k in likit and pd.notna(mc.get(k))]
            if len(ortak) < 100:
                continue
            rr = r[ortak]
            rr = rr.clip(rr.quantile(0.01), rr.quantile(0.99))
            sub = g.loc[ortak].copy()
            m = mc[ortak]
            sub["bp"] = (sub["2N"] / m).clip(0, 20)
            sub["ey"] = (sub["3L"] * (12 / sub["ay"]) / m).clip(-1, 1)
            rk = sub[["bp", "ey", "roe"]].rank(pct=True)
            seri = {"bp": sub["bp"], "ey": sub["ey"], "roe": sub["roe"],
                    "deger": rk[["bp", "ey"]].mean(axis=1),
                    "ucuz_kalite": rk[["bp", "ey", "roe"]].mean(axis=1)}
            ex = rr - rr.mean()
            for f in FAKTOR:
                b = np.ceil(seri[f].rank(pct=True) * 5).clip(1, 5)
                mm = [ex[b == k].mean() for k in range(1, 6)]
                if not np.any(np.isnan(mm)):
                    sonuc[h][f].append((avail, mm))
            if h == HORIZON[0]:
                olay_sayisi += 1
    print(f"olay (donem) sayisi (20g): {olay_sayisi}")
    print("Q5 = en ucuz / en kaliteli; degerler evrene gore fazla getiri (puan).")
    print("bp = ozkaynak/PD, ey = yillik net kar/PD, roe, deger = bp+ey sirasi,"
          " ucuz_kalite = bp+ey+roe sirasi")
    print("(60g/120g pencereler birbirine biner, t sisik olabilir; hisse sayisi"
          " GUNCEL, geriye donuk yaklasik)")

    for f in FAKTOR:
        print("-" * 100)
        for h in HORIZON:
            yaz(f, h, sonuc[h][f])

    print("=" * 100)
    px = closes.iloc[-1]
    mc = px * hisse.reindex(px.index)
    lik = lik_rank.iloc[-1]
    ok = [k for k in g.index if k in lik.index and lik[k] >= 0.3
          and pd.notna(mc.get(k))]
    s = w[(w["yil"] == y) & (w["ay"] == a)].set_index("kod").loc[
        [k for k in ok if k in set(w[(w["yil"] == y) & (w["ay"] == a)]["kod"])]]
    m = mc[s.index]
    s["bp"] = (s["2N"] / m).clip(0, 20)
    s["ey"] = (s["3L"] * (12 / s["ay"]) / m).clip(-1, 1)
    rk = s[["bp", "ey", "roe"]].rank(pct=True)
    s["skor"] = rk.mean(axis=1)
    s = s.sort_values("skor", ascending=False).head(15)
    print(f"GUNCEL ADAYLAR (donem {y}/{a}, likit, ucuz_kalite skoru):")
    for kod, r in s.iterrows():
        pddd = 1 / r["bp"] if r["bp"] > 0 else float("nan")
        fk = 1 / r["ey"] if r["ey"] > 0 else float("nan")
        print(f"  {kod:<7} skor {r['skor']:.2f}  PD/DD {pddd:5.2f}"
              f"  F/K {fk:6.1f}  ROE(yil) %{r['roe'] * 100:5.1f}")


if __name__ == "__main__":
    main()
