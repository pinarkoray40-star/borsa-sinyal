import glob

import numpy as np
import pandas as pd
import yfinance as yf

from bilanco_test import LAG, bilanco_yukle, fiyatlar
from tavan_aday import sembol_oku

COST = 0.008
VARS = ["uk20", "uk30", "uk20_temiz", "uk20_buyuk", "deger20", "evren"]


def istat(v):
    yil = (v.index[-1] - v.index[0]).days / 365.25
    cagr = (v.iloc[-1] / v.iloc[0]) ** (1 / yil) - 1
    dd = (v / v.cummax() - 1).min()
    return cagr * 100, dd * 100, v.iloc[-1] / v.iloc[0]


def yillik(v):
    out = {}
    for y in sorted(set(v.index.year)):
        s = v[v.index.year == y]
        prev = v[v.index.year < y]
        base = prev.iloc[-1] if len(prev) else s.iloc[0]
        out[y] = (s.iloc[-1] / base - 1) * 100
    return out


def hariç(yr, atla=2022):
    r = [1 + x / 100 for y, x in yr.items() if y != atla]
    if not r:
        return float("nan")
    return (np.prod(r) ** (1 / len(r)) - 1) * 100


def main():
    w = bilanco_yukle()
    d = pd.read_csv(glob.glob("**/deger_hisse.csv", recursive=True)[0])
    hisse = d.dropna(subset=["hisse"]).set_index("kod")["hisse"]
    closes, tl = fiyatlar(sembol_oku())
    cf = closes.ffill()
    lik_rank = tl.rolling(60, min_periods=30).median().rank(axis=1, pct=True)

    reb = []
    for (yil, ay), g in w.groupby(["yil", "ay"]):
        avail = (pd.Timestamp(int(yil), int(ay), 1) + pd.offsets.MonthEnd(0)
                 + pd.Timedelta(days=LAG[int(ay)]))
        pos = closes.index.searchsorted(avail)
        if pos >= len(closes) - 1:
            continue
        g = g.set_index("kod")
        px = closes.iloc[pos]
        mc = px * hisse.reindex(px.index)
        lik = lik_rank.iloc[pos]
        ort = [k for k in g.index if k in px.index and px[k] > 0
               and pd.notna(mc.get(k)) and lik.get(k, 0) >= 0.3]
        if len(ort) < 100:
            continue
        sub = g.loc[ort].copy()
        m = mc[ort]
        sub["bp"] = (sub["2N"] / m).clip(0, 20)
        sub["ey"] = (sub["3L"] * (12 / sub["ay"]) / m).clip(-1, 1)
        rk = sub[["bp", "ey", "roe"]].rank(pct=True)
        uk = rk.mean(axis=1)
        dg = rk[["bp", "ey"]].mean(axis=1)
        tmz = sub[(sub["bp"] <= 4) & (sub["ey"] <= 0.5)].index
        byk = [k for k in ort if lik.get(k, 0) >= 0.6]
        sel = {
            "uk20": list(uk.nlargest(20).index),
            "uk30": list(uk.nlargest(30).index),
            "uk20_temiz": list(uk[tmz].nlargest(20).index),
            "uk20_buyuk": list(uk[byk].nlargest(20).index),
            "deger20": list(dg.nlargest(20).index),
            "evren": list(ort),
        }
        reb.append((pos, int(yil), int(ay), sel))
    reb.sort(key=lambda x: x[0])
    print(f"rebalance sayisi: {len(reb)}  ilk giris: "
          f"{closes.index[reb[0][0]].date()}  son veri: "
          f"{closes.index[-1].date()}", flush=True)

    yollar, donem = {}, {}
    for ad in VARS:
        val, prev = 1.0, set()
        parcalar, ints = [], []
        for i, (pos, yil, ay, sel) in enumerate(reb):
            son = reb[i + 1][0] if i + 1 < len(reb) else len(closes) - 1
            kod = sel[ad]
            if not kod:
                continue
            f = len(set(kod) - prev) / len(kod)
            val *= (1 - COST * f)
            bas = val
            seg = cf.iloc[pos:son + 1][kod] / cf.iloc[pos][kod]
            port = seg.mean(axis=1).iloc[1:] * val
            if len(port):
                val = port.iloc[-1]
                parcalar.append(port)
            ints.append(val / bas - 1)
            prev = set(kod)
        v = pd.concat(parcalar)
        v = pd.concat([pd.Series([1.0],
                       index=[closes.index[reb[0][0]]]), v])
        yollar[ad] = v
        donem[ad] = ints

    x = yf.download("XU100.IS", start="2019-06-01", progress=False,
                    auto_adjust=True)["Close"]
    x = x.squeeze()
    x.index = pd.to_datetime(x.index).tz_localize(None).normalize()
    x = x[~x.index.duplicated()].reindex(closes.index).ffill()
    x = x.iloc[reb[0][0]:]
    yollar["XU100"] = x / x.iloc[0]

    print("=" * 100)
    print(f"{'ad':<12}{'yillik%':>9}{'maksDD%':>9}{'son x':>8}"
          f"{'evreni gecen donem%':>21}{'2022 haric yillik%':>20}")
    ev = np.array(donem["evren"])
    for ad in VARS + ["XU100"]:
        c, dd, sx = istat(yollar[ad])
        yr = yillik(yollar[ad])
        if ad in donem and ad != "evren":
            gec = (np.array(donem[ad]) > ev[:len(donem[ad])]).mean() * 100
            gs = f"{gec:>21.0f}"
        else:
            gs = f"{'-':>21}"
        print(f"{ad:<12}{c:>9.1f}{dd:>9.1f}{sx:>8.2f}{gs}{hariç(yr):>20.1f}")

    print("=" * 100)
    print("YIL YIL getiri %")
    yilar = sorted(set(yollar["evren"].index.year))
    print(f"{'ad':<12}" + "".join(f"{y:>8}" for y in yilar))
    for ad in VARS + ["XU100"]:
        yr = yillik(yollar[ad])
        print(f"{ad:<12}" + "".join(f"{yr.get(y, float('nan')):>8.0f}"
                                    for y in yilar))

    print("=" * 100)
    pos, yil, ay, sel = reb[-1]
    print(f"SON REBALANCE: {closes.index[pos].date()} (donem {yil}/{ay})")
    for ad in ["uk20", "uk20_temiz", "uk20_buyuk"]:
        print(f"  {ad}: {' '.join(sel[ad])}")


if __name__ == "__main__":
    main()
