"""
kuyruk2.py - "Kuyruk 2" sekmesi (portföylü canlı takip). signals.py bu dosyayı içe aktarır; tek başına çalıştırılmaz.

Kuyruk ile aynı sinyal ve çıkış, ama gerçek bir 20 pozisyonluk portföy gibi yürür (kuyruk_saglam2 testinde
her ayarda SAĞLAM çıkan "işlem hacmi yüksek + piramit" kuralı):
  sinyal    : Büyük Hareket (buyuk.py)
  teyit     : ertesi günün kapanışı sinyal günü kapanışının altındaysa sinyal ATLANIR (kuyruk_teyit testinde SAĞLAM;
              4 Aralık 2026'da eklendi). Eşik PARAM["teyit"] (%0 = sinyal kapanışına eşit ya da üstü).
  kapı      : piyasa genişliği (50 günlük ortalamasının üstündeki hisse oranı) giriş günü PARAM["genislik"]
              (%40) altındaysa YENİ alım yok; eldekiler, stop ve ek alım aynen devam (kuyruk_saglamlik ve
              kuyruk_genislik testlerinde DAHA SAĞLAM: maks düşüş -28 -> -23; 4 Aralık 2026'da eklendi).
  giriş     : sinyalden ERTESİ GÜNÜN kapanışı (teyit geldiyse), pozisyon = o günkü portföy değeri / 20
  yer yoksa : sinyal atlanır; aynı gün birden çok sinyal varsa 20 günlük medyan işlem hacmi (TL) yüksek olan önce
  piramit   : fiyat giriş fiyatının 1,5 katına ilk çıktığı gün kapanıştan bir pay daha (portföy değeri / 20, nakit varsa)
  çıkış     : girişten sonraki en yüksek kapanıştan %25 düşüş (izleyen stop) ya da 252. işlem günü; tüm pozisyon
  maliyet   : alışta %0,4 + satışta %0,4
  dayanıklılık: SADECE BİLGİ (8 Aralık 2026'da eklendi), alım kuralını ve portföyü DEĞİŞTİRMEZ. Her sinyale sinyal günü
              dayanıklılık sırası yazılır, 90 ve üstü yıldızlıdır (testlerde geçmedi, yeni veriyle izleniyor).
              Kapı kapalıyken gelen yıldızlı sinyaller "izleme" listesinde tek tek takip edilir (ek alım yok).
  fon alıyor: SADECE BİLGİ (29 Aralık 2026'da eklendi), alım kuralını ve portföyü DEĞİŞTİRMEZ. Sinyal gününden ÖNCE
              görülebilen son "Fon Radarı" listesinde (fon_radar.json) olan hisse işaretlenir. 29.12.2026'dan sonraki
              teyitli sinyallerin hepsi (alınsın alınmasın) "fonlu / fonsuz" diye ayrı ayrı izlenir.
Portföy, eldeki verideki ilk sinyalden başlatılır (geçmiş simülasyon) ve her gün devam eder; canlı başlangıç
03.12.2026'dan sonraki işlemler "canlı" işaretlenir. Her seferinde günlük veriden yeniden hesaplanır; yayınlanmış
sinyaller sinyal_kaydi.csv'den ayrıca eklenir, böylece veri sonradan değişse de kaybolmaz.
"""
import json
import os

import numpy as np
import pandas as pd

import buyuk as BY

PARAM = {"K": 20, "sl": 25.0, "hold": 252, "cooldown": 21, "delay": 1, "pyr": 1.5, "cost": 0.8,
         "teyit": 0.0, "genislik": 40.0, "live_from": "2026-12-03",
         "yildiz": 90, "izle_from": "2026-12-08",
         "fon_from": "2026-12-29", "fon_gun": 45, "kayit": "kuyruk2"}

FON_DOSYA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fon_radar.json")


def _bist(close):
    try:
        import buyuk2 as B2
        x = B2.fetch_index(close)
        x = x.reindex(pd.to_datetime(close.index).tz_localize(None)).ffill()
        return x.to_numpy(dtype=float)
    except Exception as exc:
        print("kuyruk2: BIST 100 alınamadı:", exc)
        return None


def _dayaniklilik(close):
    try:
        import buyuk2 as B2
        _, dr = B2.dayaniklilik(close, B2.fetch_index(close), 120)
        return dr.to_numpy(dtype=float) * 100
    except Exception as exc:
        print("kuyruk2: dayanıklılık hesaplanamadı:", exc)
        return None


KAYIT_DOSYA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sinyal_kaydi.csv")


def _kayitli(sekme, dates, cols):
    """sinyal_kaydi.csv'deki sinyaller -> {(gün sırası, hisse sırası)}. Yayınlanmış sinyal kaybolmasın diye."""
    out = set()
    try:
        k = pd.read_csv(KAYIT_DOSYA)
        gunler = {f"{d:%Y-%m-%d}": i for i, d in enumerate(dates)}
        yer = {c: j for j, c in enumerate(cols)}
        for r in k[k["sekme"] == sekme].itertuples():
            if r.tarih in gunler and r.hisse in yer:
                out.add((gunler[r.tarih], yer[r.hisse]))
            else:
                print(f"{sekme}: kayıtlı sinyal veride yok: {r.hisse} {r.tarih}")
    except FileNotFoundError:
        pass
    except Exception as exc:
        print(f"{sekme}: sinyal_kaydi.csv okunamadı: {exc}")
    return out


def _fon_listeleri():
    """fon_radar.json -> [(görülebildiği gün, dönem, {hisse: (net, seri)})], eskiden yeniye."""
    try:
        with open(FON_DOSYA, encoding="utf-8") as f:
            data = json.load(f)
        return sorted(((pd.Timestamp(x["kayit"]), x["donem"],
                        {h["s"]: (h["net"], h.get("seri", 1)) for h in x["hisseler"]})
                       for x in data["lists"]), key=lambda v: (v[0], v[1]))
    except Exception as exc:
        print("kuyruk2: fon_radar.json okunamadı:", exc)
        return []


def _fon(listeler, symbol, gun, P):
    """Sinyal gününden önce görülebilen son liste. Liste yoksa ya da eskiyse None (bilinmiyor)."""
    gun = pd.Timestamp(gun)
    onceki = [v for v in listeler if v[0] < gun]
    if not onceki or (gun - onceki[-1][0]).days > P["fon_gun"]:
        return None
    _, donem, hisseler = onceki[-1]
    if symbol not in hisseler:
        return {"fon": False}
    net, seri = hisseler[symbol]
    return {"fon": True, "fon_net": net, "fon_seri": seri, "fon_donem": donem}


def _izle(rec, C, Cf, t, j, T, P, ds):
    """Tek sinyali portföyden bağımsız izler: izleyen stop, süre sınırı, maliyet; ek alım yok."""
    p0 = C[t, j]
    if not np.isfinite(p0) or p0 <= 0:
        return None
    r = dict(rec)
    half, sl = P["cost"] / 200.0, P["sl"] / 100.0
    pk, p, st, k = p0, p0, "açık", t
    for k in range(t + 1, T):
        p = Cf[k, j]
        pk = max(pk, p)
        if p <= pk * (1 - sl) or k - t >= P["hold"]:
            st = "stop" if k - t < P["hold"] else "süre"
            break
    k = k if T > t + 1 else t
    r.update({"st": st, "entry": round(float(p0), 2), "cur": round(float(p), 2), "days": k - t,
              "stop_px": round(float(pk) * (1 - sl), 2), "xdate": ds(k) if st != "açık" else None,
              "pnl": round((float(p / p0) * (1 - half) ** 2 - 1) * 100, 2),
              "yeni": r["date"] >= P["izle_from"]})
    return r


def _ozet(rows):
    if not rows:
        return {"n": 0, "avg": None}
    return {"n": len(rows), "avg": round(float(np.mean([r["pnl"] for r in rows])), 1)}


def _metrik(eq, dates):
    eq = np.asarray(eq, dtype=float)
    x = eq[-1] / eq[0]
    yrs = (dates[-1] - dates[0]).days / 365.25
    cagr = (x ** (1 / yrs) - 1) * 100 if yrs > 0.2 else None
    dd = float((eq / np.maximum.accumulate(eq) - 1).min() * 100)
    return {"total": round((x - 1) * 100, 1), "cagr": round(cagr, 1) if cagr is not None else None,
            "dd": round(dd, 1)}


def kuyruk2_block(close: pd.DataFrame, volume: pd.DataFrame, now=None, P: dict = PARAM) -> dict:
    now = now if now is not None else pd.Timestamp.now(tz="UTC")
    ist = now.tz_convert("Europe/Istanbul")
    dropped = False
    if pd.Timestamp(close.index[-1]).date() == ist.date() and (ist.hour, ist.minute) < (18, 40):
        close, volume = close.iloc[:-1], volume.iloc[:-1]
        dropped = True
    T = close.shape[0]
    dates = close.index
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    cols = [c.replace(".IS", "") for c in close.columns]
    med = (close * volume).rolling(20, min_periods=10).median().to_numpy()
    mask = BY.ozellikler(close, volume)
    ii, jj = BY.sinyaller(mask, P["cooldown"])
    sig = sorted(set(zip((int(i) for i in ii), (int(j) for j in jj))) | _kayitli(P.get("kayit"), dates, cols))
    K, half, sl = P["K"], P["cost"] / 200.0, P["sl"] / 100.0
    ds = lambda t: f"{dates[t]:%Y-%m-%d}"
    ma50 = close.rolling(50, min_periods=40).mean()
    gen = (((close > ma50) & ma50.notna()).sum(axis=1)
           / ma50.notna().sum(axis=1).replace(0, np.nan)).to_numpy() * 100
    g_esik = P.get("genislik")
    kapali = (np.isfinite(gen) & (gen < g_esik)) if g_esik is not None else np.zeros(T, dtype=bool)
    g_son = float(gen[-1]) if np.isfinite(gen[-1]) else None

    DR = _dayaniklilik(close)
    by_day, waiting, teyitsiz, kapi_list, izleme = {}, [], [], [], []
    FON = _fon_listeleri()
    fon_izle = []
    teyit = P.get("teyit")
    for i, j in sig:
        t = i + P["delay"]
        m = float(med[i, j]) if np.isfinite(med[i, j]) else None
        rec = {"symbol": cols[j], "date": ds(i), "sig_px": round(float(C[i, j]), 2),
               "vol_mn": round(m / 1e6, 1) if m is not None else None, "live": ds(i) >= P["live_from"]}
        if DR is not None and np.isfinite(DR[i, j]):
            rec["dn"] = int(DR[i, j] + 1e-9)
            rec["yildiz"] = bool(DR[i, j] >= P["yildiz"])
        rec.update(_fon(FON, cols[j], dates[i].date(), P) or {})
        if teyit is not None and np.isfinite(C[i, j]):
            rec["teyit_px"] = round(float(C[i, j]) * (1 + teyit / 100.0), 2)
        if t >= T:
            rec["st"] = "bekliyor"
            if teyit is not None:
                rec["not"] = f"yarın kapanış >= {rec.get('teyit_px')} ise al"
            if g_esik is not None and kapali[-1]:
                rec["not"] = (rec.get("not", "") + f"; KAPI KAPALI (genişlik %{g_son:.0f} < %{g_esik:.0f}): "
                              f"yarın genişlik %{g_esik:.0f} üstüne çıkmazsa alınmaz").lstrip("; ")
                if rec.get("yildiz"):
                    rec["not"] += "; yıldızlı: İzlemede listesine düşer"
            waiting.append(rec)
            continue
        if teyit is not None:
            ps, pn = C[i, j], C[t, j]
            if np.isfinite(ps) and ps > 0 and np.isfinite(pn):
                rec["ertesi_pct"] = round(float(pn / ps - 1) * 100, 2)
                if rec["ertesi_pct"] < teyit:
                    rec.update({"st": "teyitsiz", "edate": ds(t)})
                    teyitsiz.append(rec)
                    continue
        if "fon" in rec and rec["date"] >= P["fon_from"]:
            w = _izle(rec, C, Cf, t, j, T, P, ds)
            if w:
                fon_izle.append(w)
        if kapali[t]:
            rec.update({"st": "kapı kapalı", "edate": ds(t),
                        "genislik": round(float(gen[t]), 1) if np.isfinite(gen[t]) else None})
            kapi_list.append(rec)
            if rec.get("yildiz"):
                w = _izle(rec, C, Cf, t, j, T, P, ds)
                if w:
                    izleme.append(w)
            continue
        by_day.setdefault(t, []).append((j, m if m is not None else -1.0, rec))
    if not by_day:
        return None
    start = min(by_day)

    cash, pos, trades = 1.0, {}, []
    eq = np.full(T, np.nan)
    events = []
    for t in range(start, T):
        for j in list(pos.keys()):
            q = pos[j]
            p = Cf[t, j]
            if np.isfinite(p) and p > q["pk"]:
                q["pk"] = p
            if (np.isfinite(p) and p <= q["pk"] * (1 - sl)) or (t - q["t"] >= P["hold"]):
                proceeds = q["sh"] * p * (1 - half)
                cash += proceeds
                r = q["rec"]
                r.update({"st": "stop" if t - q["t"] < P["hold"] else "süre", "xdate": ds(t),
                          "xpx": round(float(p), 2), "days": t - q["t"],
                          "pnl": round((proceeds / q["inv"] - 1) * 100, 2)})
                events.append({"date": ds(t), "symbol": r["symbol"], "type": "SAT", "pnl": r["pnl"]})
                del pos[j]
                continue
            if not q["ek"] and np.isfinite(p) and p >= q["e"] * P["pyr"]:
                V = cash + sum(v["sh"] * Cf[t, jj] for jj, v in pos.items())
                size = min(V / K, cash)
                if size > V / K * 0.5:
                    cash -= size
                    q["sh"] += size * (1 - half) / p
                    q["inv"] += size
                    q["ek"] = True
                    q["rec"].update({"ek_date": ds(t), "ek_px": round(float(p), 2),
                                     "ek_w": round(size / V * 100, 1)})
                    events.append({"date": ds(t), "symbol": q["rec"]["symbol"], "type": "EK AL"})
                else:
                    q["rec"]["ek_miss"] = ds(t)
                    q["ek"] = True
        lst = by_day.get(t)
        if lst:
            lst = sorted(lst, key=lambda x: -x[1])
            V = cash + sum(v["sh"] * Cf[t, j] for j, v in pos.items())
            for j, _, rec in lst:
                p = C[t, j]
                if j in pos:
                    rec.update({"st": "zaten", "edate": ds(t)})
                    trades.append(rec)
                    continue
                if len(pos) >= K or cash <= 1e-9:
                    rec.update({"st": "atlandı", "edate": ds(t)})
                    trades.append(rec)
                    continue
                if not np.isfinite(p) or p <= 0:
                    continue
                size = min(V / K, cash)
                cash -= size
                rec.update({"st": "açık", "edate": ds(t), "entry": round(float(p), 2), "w": round(size / V * 100, 1)})
                pos[j] = {"sh": size * (1 - half) / p, "pk": p, "e": p, "t": t, "ek": False, "inv": size, "rec": rec}
                trades.append(rec)
                events.append({"date": ds(t), "symbol": rec["symbol"], "type": "AL"})
        eq[t] = cash + sum(v["sh"] * Cf[t, j] for j, v in pos.items())

    V = eq[T - 1]
    for j, q in pos.items():
        p = Cf[T - 1, j]
        val = q["sh"] * p * (1 - half)
        q["rec"].update({"days": T - 1 - q["t"], "pnl": round((val / q["inv"] - 1) * 100, 2),
                         "cur": round(float(p), 2), "peak_px": round(float(q["pk"]), 2),
                         "stop_px": round(float(q["pk"]) * (1 - sl), 2),
                         "ek_px_hedef": None if q["ek"] else round(q["e"] * P["pyr"], 2),
                         "now_w": round(q["sh"] * p / V * 100, 1)})

    e = eq[start:]
    dd_ = dates[start:]
    stats = _metrik(e, dd_)
    done = [r for r in trades if r["st"] in ("stop", "süre")]
    opn = [r for r in trades if r["st"] == "açık"]
    stats.update({"n_trades": len(done) + len(opn), "n_done": len(done), "n_open": len(opn),
                  "n_skip": sum(r["st"] == "atlandı" for r in trades), "n_ek": sum("ek_date" in r for r in trades),
                  "n_teyitsiz": len(teyitsiz), "n_kapi": len(kapi_list),
                  "genislik": round(g_son, 1) if g_son is not None else None, "genislik_esik": g_esik,
                  "kapi": ("KAPALI" if kapali[-1] else "açık") if g_esik is not None else None,
                  "cash": round(cash / V * 100, 1), "start": ds(start)})
    if done:
        rr = np.array([r["pnl"] for r in done])
        stats.update({"avg": round(float(rr.mean()), 1), "median": round(float(np.median(rr)), 1),
                      "win": round(float((rr > 0).mean()) * 100, 0), "big": int((rr >= 100).sum())})
    xu = _bist(close)
    bpath = None
    if xu is not None and np.isfinite(xu[start:]).all():
        b = xu[start:]
        stats["bist"] = _metrik(b, dd_)
        bpath = b / b[0]
    live_i = int(np.searchsorted(dates, pd.Timestamp(P["live_from"])))
    if live_i < T and live_i >= start:
        stats["live_ret"] = round((eq[T - 1] / eq[live_i] - 1) * 100, 2)
        if xu is not None and np.isfinite(xu[live_i]) and np.isfinite(xu[T - 1]):
            stats["live_bist"] = round((xu[T - 1] / xu[live_i] - 1) * 100, 2)
    step = max(1, len(e) // 150)
    path = [round(float(v), 3) for v in (e / e[0])[::step]]
    bp = [round(float(v), 3) for v in bpath[::step]] if bpath is not None else None
    yearly = {}
    prev = e[0]
    for y in sorted(set(dd_.year)):
        k = np.flatnonzero(np.asarray(dd_.year) == y)[-1]
        yb = None
        if bpath is not None:
            k0 = np.flatnonzero(np.asarray(dd_.year) == y)[0]
            base = bpath[k0 - 1] if k0 > 0 else bpath[0]
            yb = round((bpath[k] / base - 1) * 100, 1)
        yearly[str(y)] = {"p": round((e[k] / prev - 1) * 100, 1), "b": yb}
        prev = e[k]

    trades.sort(key=lambda r: (r.get("edate", r["date"]), r["symbol"]), reverse=True)
    events.sort(key=lambda x: x["date"], reverse=True)
    teyitsiz.sort(key=lambda r: (r["date"], r["symbol"]), reverse=True)
    kapi_list.sort(key=lambda r: (r["edate"], r["symbol"]), reverse=True)
    skipped = [r for r in trades if r["st"] in ("atlandı", "zaten")] + kapi_list
    skipped.sort(key=lambda r: (r.get("edate", r["date"]), r["symbol"]), reverse=True)
    free = K - len(pos)
    for w in waiting:
        w["slot"] = free > 0
    izleme.sort(key=lambda r: (r["edate"], r["symbol"]), reverse=True)
    yeni = [r for r in done + opn if r["date"] >= P["izle_from"] and "yildiz" in r]
    karne = {"yildiz": _ozet([r for r in yeni if r["yildiz"]]), "diger": _ozet([r for r in yeni if not r["yildiz"]]),
             "izleme": _ozet([r for r in izleme if r["yeni"]])}
    fon_karne = {"var": _ozet([r for r in fon_izle if r["fon"]]), "yok": _ozet([r for r in fon_izle if not r["fon"]])}
    fon_son = {"donem": FON[-1][1], "kayit": f"{FON[-1][0]:%Y-%m-%d}"} if FON else None
    return {"fon_karne": fon_karne, "fon_son": fon_son, "izleme": izleme[:100], "karne": karne, "params": P, "last_bar": f"{dates[-1]:%Y-%m-%d}", "dropped_partial": dropped,
            "stats": stats, "path": path, "bpath": bp, "yearly": yearly, "free": free,
            "waiting": sorted(waiting, key=lambda r: -(r["vol_mn"] or -1)),
            "open": sorted([r for r in trades if r["st"] == "açık"], key=lambda r: -r["pnl"]),
            "closed": [r for r in trades if r["st"] in ("stop", "süre")][:250],
            "skipped": skipped[:100], "events": events[:60],
            "teyitsiz": teyitsiz[:100], "kapi": kapi_list[:100],
            "genislik": [{"date": ds(t), "g": round(float(gen[t]), 1)} for t in range(max(0, T - 60), T)
                         if np.isfinite(gen[t])]}
