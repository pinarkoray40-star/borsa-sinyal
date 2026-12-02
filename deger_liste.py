import glob
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

from bilanco_test import LAG, bilanco_yukle, fiyatlar
from deger_portfoy import hariç, istat, yillik
from tavan_aday import sembol_oku

COST = 0.008
N = 20
CIKTI = "deger_liste.json"


def r(x, d=1):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, d) if np.isfinite(x) else None


def sim(reb, key, closes, cf):
    val, prev = 1.0, set()
    parcalar, ints = [], []
    for i, rb in enumerate(reb):
        pos = rb["pos"]
        son = reb[i + 1]["pos"] if i + 1 < len(reb) else len(closes) - 1
        kod = rb[key]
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
    v = pd.concat([pd.Series([1.0], index=[closes.index[reb[0]["pos"]]]), v])
    return v, ints


def ozet(v):
    c, dd, sx = istat(v)
    yr = yillik(v)
    return {"yillik": r(c), "dd": r(dd), "x": r(sx, 2), "ex2022": r(hariç(yr)),
            "yil": {str(y): r(x, 0) for y, x in yr.items()}}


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
        uk = sub[["bp", "ey", "roe"]].rank(pct=True).mean(axis=1)
        picks = list(uk.nlargest(N).index)
        reb.append({"pos": pos, "yil": int(yil), "ay": int(ay),
                    "uk20": picks, "evren": list(ort),
                    "sub": sub.loc[picks]})
    reb.sort(key=lambda x: x["pos"])
    print(f"rebalance: {len(reb)}, ilk {closes.index[reb[0]['pos']].date()}",
          flush=True)

    vuk, iuk = sim(reb, "uk20", closes, cf)
    vev, iev = sim(reb, "evren", closes, cf)
    x = yf.download("XU100.IS", start="2019-06-01", progress=False,
                    auto_adjust=True)["Close"].squeeze()
    x.index = pd.to_datetime(x.index).tz_localize(None).normalize()
    x = x[~x.index.duplicated()].reindex(closes.index).ffill()
    x = x.iloc[reb[0]["pos"]:]
    vx = x / x.iloc[0]
    gecen = (np.array(iuk) > np.array(iev)).mean() * 100

    son = reb[-1]
    sub = son["sub"]
    adaylar = []
    for kod in son["uk20"]:
        bp, ey, roe = sub.loc[kod, "bp"], sub.loc[kod, "ey"], sub.loc[kod, "roe"]
        adaylar.append({"kod": kod, "pddd": r(1 / bp, 2) if bp > 0 else None,
                        "fk": r(1 / ey, 1) if ey > 0 else None,
                        "roe": r(roe * 100, 1)})
    reb_tarih = f"{closes.index[son['pos']]:%Y-%m-%d}"
    bugun = f"{closes.index[-1]:%Y-%m-%d}"

    eski = {}
    if Path(CIKTI).exists():
        eski = json.loads(Path(CIKTI).read_text(encoding="utf-8"))
    arsiv = list(eski.get("arsiv", []))
    oc = eski.get("current")
    if oc and oc.get("rebalance_date") != reb_tarih:
        arsiv.append({**oc, "bitis": bugun})
        oc = None
    giris = oc["giris_tarihi"] if oc else bugun

    cikti = {
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "current": {"rebalance_date": reb_tarih,
                    "donem": f"{son['yil']}/{son['ay']}",
                    "giris_tarihi": giris, "adaylar": adaylar},
        "arsiv": arsiv,
        "backtest": {"baslangic": f"{vuk.index[0]:%Y-%m-%d}",
                     "bitis": f"{vuk.index[-1]:%Y-%m-%d}",
                     "rebalance": len(reb), "gecen_donem": r(gecen, 0),
                     "maliyet": COST, "n": N,
                     "uk20": ozet(vuk), "evren": ozet(vev),
                     "xu100": ozet(vx)},
    }
    Path(CIKTI).write_text(json.dumps(cikti, ensure_ascii=False, indent=1),
                           encoding="utf-8")
    print("yazildi:", CIKTI)
    print(" ".join(a["kod"] for a in adaylar))
    print("giris tarihi:", giris, " rebalance:", reb_tarih)
    print("backtest uk20:", cikti["backtest"]["uk20"]["yillik"],
          " evren:", cikti["backtest"]["evren"]["yillik"],
          " xu100:", cikti["backtest"]["xu100"]["yillik"])


if __name__ == "__main__":
    main()
