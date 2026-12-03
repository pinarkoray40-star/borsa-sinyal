"""
kuyruk.py - "Kuyruk" sekmesi (canlı takip). signals.py bu dosyayı içe aktarır; tek başına çalıştırılmaz.

Sinyal: Büyük Hareket (buyuk.py) ile aynı. Fark işlem kuralında (kuyruk_test / kuyruk_portfoy / kuyruk_saglam):
  giriş     : sinyalden ERTESİ GÜNÜN kapanışı (gecikme 1, sağlamlık testindeki gerçekçi ayar)
  çıkış     : girişten sonraki en yüksek kapanıştan %25 düşüş (izleyen stop) ya da 252. işlem günü
  aynı hissede açık işlem varken gelen yeni sinyal de ayrı işlem olarak alınır (21 gün aralıkla)
Sinyaller, sinyal günündeki 20 günlük MEDYAN günlük işlem hacmine (kapanış x adet, TL) göre kategorilere ayrılır.
Kategori sınırları testteki sinyallerin çeyreklerine yakın seçildi (%25 ~35 mn, medyan ~76 mn, %75 ~193 mn TL).
Kayıt tutmaz: her seferinde günlük veriden yeniden hesaplanır.
"""
import numpy as np
import pandas as pd

import buyuk as BY

PARAM = {"sl": 25.0, "hold": 252, "track": 400, "cooldown": 21, "delay": 1, "live_from": "2026-12-03"}

# (anahtar, etiket, alt sınır TL, üst sınır TL)
KATEGORI = [
    ("dusuk", "Düşük hacim (35 mn altı)", 0.0, 35e6),
    ("orta", "Orta hacim (35-75 mn)", 35e6, 75e6),
    ("yuksek", "Yüksek hacim (75-200 mn)", 75e6, 200e6),
    ("cok", "Çok yüksek hacim (200 mn üstü)", 200e6, float("inf")),
]


def kategori(med):
    if med is None or not np.isfinite(med):
        return None
    for k, _, lo, hi in KATEGORI:
        if lo <= med < hi:
            return k
    return None


def ozet(lst):
    done = [e for e in lst if e["st"] in ("stop", "süre")]
    opn = [e for e in lst if e["st"] == "açık"]
    s = {"n": len(lst), "n_done": len(done), "n_open": len(opn),
         "n_wait": sum(e["st"] == "bekliyor" for e in lst)}
    if done:
        r = np.array([e["pnl"] for e in done])
        s.update({"avg": round(float(r.mean()), 2), "median": round(float(np.median(r)), 2),
                  "win": round(float((r > 0).mean()) * 100, 1),
                  "best": round(float(r.max()), 1), "worst": round(float(r.min()), 1),
                  "big": round(float((r >= 100).mean()) * 100, 1)})
    if opn:
        c = np.array([e["pnl"] for e in opn])
        s["open_avg"] = round(float(c.mean()), 2)
        s["open_win"] = round(float((c > 0).mean()) * 100, 1)
    BY.kiyas_istat(done, opn, s)
    return s


def kuyruk_block(close: pd.DataFrame, volume: pd.DataFrame, now=None, P: dict = PARAM) -> dict:
    now = now if now is not None else pd.Timestamp.now(tz="UTC")
    ist = now.tz_convert("Europe/Istanbul")
    dropped = False
    if pd.Timestamp(close.index[-1]).date() == ist.date() and (ist.hour, ist.minute) < (18, 40):
        close, volume = close.iloc[:-1], volume.iloc[:-1]
        dropped = True
    T = close.shape[0]
    C = close.to_numpy()
    cols = list(close.columns)
    med = (close * volume).rolling(20, min_periods=10).median().to_numpy()
    L = BY.likit_maske(close, volume)
    mask = BY.ozellikler(close, volume)
    ii, jj = BY.sinyaller(mask, P["cooldown"])
    first = T - 1 - P["track"]
    entries = []
    for i, j in zip(ii, jj):
        if i < first:
            continue
        m = float(med[i, j]) if np.isfinite(med[i, j]) else None
        kat = kategori(m)
        d = f"{close.index[i]:%Y-%m-%d}"
        base = {"symbol": cols[j].replace(".IS", ""), "date": d, "sig_px": round(float(C[i, j]), 2),
                "vol_mn": round(m / 1e6, 1) if m is not None else None, "cat": kat,
                "live": d >= P["live_from"]}
        p = i + P["delay"]
        if p >= T:
            base.update({"st": "bekliyor", "entry": None, "pnl": 0.0, "days": 0, "path": [],
                         "bench": None, "diff": None})
            entries.append(base)
            continue
        entry = float(C[p, j])
        if not np.isfinite(entry) or entry <= 0:
            continue
        path = (C[p + 1:p + P["hold"] + 1, j] / entry - 1) * 100
        st, k, xr, peak = BY.takip(path, P["sl"], P["hold"])
        seen = [0.0] + [round(float(v), 2) if np.isfinite(v) else None for v in path[:k]]
        vals = [v for v in seen if v is not None]
        cur = xr if xr is not None else (vals[-1] if vals else 0.0)
        b = BY.kiyas(C, L, p, int(k))
        base.update({
            "edate": f"{close.index[p]:%Y-%m-%d}", "entry": round(entry, 2),
            "peak_px": round(entry * (1 + peak / 100), 2),
            "stop_px": round(entry * (1 + peak / 100) * (1 - P["sl"] / 100), 2),
            "st": st, "days": int(k), "pnl": round(float(cur), 2), "max": max(vals), "min": min(vals),
            "xdate": f"{close.index[p + k]:%Y-%m-%d}" if st != "açık" else None,
            "bench": round(b, 2) if b is not None else None,
            "diff": round(float(cur) - b, 2) if b is not None else None,
            "path": seen[::2] if len(seen) > 130 else seen,
        })
        entries.append(base)
    entries.sort(key=lambda e: (e["date"], e["symbol"]), reverse=True)

    cats = []
    for k, lbl, lo, hi in KATEGORI:
        cats.append({"key": k, "label": lbl, "stats": ozet([e for e in entries if e["cat"] == k])})
    return {"params": P, "last_bar": f"{close.index[-1]:%Y-%m-%d}", "dropped_partial": dropped,
            "universe": int(close.shape[1]), "n": len(entries), "n_live": sum(e["live"] for e in entries),
            "stats": ozet(entries), "cats": cats, "entries": entries[:400]}
