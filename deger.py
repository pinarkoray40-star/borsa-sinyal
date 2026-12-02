import json
from pathlib import Path

import numpy as np
import pandas as pd

LISTE = Path(__file__).with_name("deger_liste.json")


def _xu100():
    try:
        import yfinance as yf
        x = yf.download("XU100.IS", period="2y", interval="1d",
                        auto_adjust=True, progress=False)["Close"].squeeze()
        x.index = pd.to_datetime(x.index).tz_localize(None).normalize()
        return x[~x.index.duplicated()].dropna()
    except Exception:
        return None


def _ret(close, cols, p0, p1):
    if not cols:
        return None
    a = close.iloc[p0][cols]
    b = close.iloc[p1][cols]
    r = (b / a - 1).replace([np.inf, -np.inf], np.nan).dropna()
    return round(float(r.mean()) * 100, 2) if len(r) else None


def _path(close, cols, p0):
    if not cols:
        return []
    s = (close.iloc[p0:][cols] / close.iloc[p0][cols]).mean(axis=1)
    return [round((float(v) - 1) * 100, 2) for v in s]


def _pos(idx, tarih):
    p = int(idx.searchsorted(pd.Timestamp(tarih)))
    return min(p, len(idx) - 1)


def deger_block(close, volume):
    if not LISTE.exists():
        return None
    L = json.loads(LISTE.read_text(encoding="utf-8"))
    cur = L["current"]
    idx = close.index
    n = len(idx)
    lik = (close * volume).rolling(20).median().rank(axis=1, pct=True)
    xu = _xu100()
    xs = xu.reindex(idx).ffill() if xu is not None else None

    def evren(p0):
        l = lik.iloc[p0]
        px = close.iloc[p0]
        return [c for c in close.columns if l.get(c, 0) >= 0.30
                and pd.notna(px[c]) and px[c] > 0]

    def xu_ret(p0, p1):
        if xs is None or pd.isna(xs.iloc[p0]) or pd.isna(xs.iloc[p1]):
            return None
        return round(float(xs.iloc[p1] / xs.iloc[p0] - 1) * 100, 2)

    p0 = _pos(idx, cur["giris_tarihi"])
    kodlar = cur["adaylar"]
    cols = [a["kod"] + ".IS" for a in kodlar if a["kod"] + ".IS" in close.columns]
    ev_cols = evren(p0)
    rows = []
    for a in kodlar:
        s = a["kod"] + ".IS"
        if s not in close.columns:
            continue
        e = float(close.iloc[p0][s])
        c = float(close.iloc[-1][s])
        if not (np.isfinite(e) and np.isfinite(c)) or e <= 0:
            continue
        rows.append({"symbol": a["kod"], "pddd": a["pddd"], "fk": a["fk"],
                     "roe": a["roe"], "entry": round(e, 2),
                     "price": round(c, 2),
                     "ret": round((c / e - 1) * 100, 2),
                     "spark": [round(float(x), 2)
                               for x in close[s].iloc[max(0, p0 - 10):].dropna()]})
    rows.sort(key=lambda r: -r["ret"])
    port_path = _path(close, cols, p0)
    ev_path = _path(close, ev_cols, p0)
    xu_path = []
    if xs is not None and pd.notna(xs.iloc[p0]):
        xu_path = [round(float(v / xs.iloc[p0] - 1) * 100, 2)
                   for v in xs.iloc[p0:]]

    arsiv = []
    for k in L.get("arsiv", []):
        q0 = _pos(idx, k["giris_tarihi"])
        q1 = _pos(idx, k.get("bitis", f"{idx[-1]:%Y-%m-%d}"))
        kc = [a["kod"] + ".IS" for a in k["adaylar"]
              if a["kod"] + ".IS" in close.columns]
        arsiv.append({"rebalance_date": k["rebalance_date"],
                      "giris": k["giris_tarihi"], "bitis": k.get("bitis"),
                      "port": _ret(close, kc, q0, q1),
                      "evren": _ret(close, evren(q0), q0, q1),
                      "xu100": xu_ret(q0, q1)})

    return {
        "updated": L["updated"],
        "rebalance_date": cur["rebalance_date"], "donem": cur["donem"],
        "giris": cur["giris_tarihi"],
        "days": int(n - 1 - p0),
        "dates": [f"{d:%Y-%m-%d}" for d in idx[p0:]],
        "port": port_path, "evren": ev_path, "xu100": xu_path,
        "now": {"port": _ret(close, cols, p0, n - 1),
                "evren": _ret(close, ev_cols, p0, n - 1),
                "xu100": xu_ret(p0, n - 1), "n": len(rows)},
        "rows": rows, "arsiv": arsiv, "backtest": L.get("backtest"),
    }
