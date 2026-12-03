"""
dip_kuyruk.py - Dip OBV sinyallerini KUYRUK çıkışıyla deneme testi.
Hiçbir dosyayı değiştirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + dip_kuyruk_rapor.txt).

Neden günlük mum: sitedeki Dip OBV 1-2-3 5 dakikalık mumla çalışıyor ve Yahoo 5 dakikalık veriyi sadece
60 gün veriyor. Kuyruk çıkışı (izleyen stop %25, 252 güne kadar tutma) ise yıllarca veri ister. Bu yüzden
Dip OBV'nin GÜNLÜK mum karşılıkları 5 yılda denenir:
  D1  = dip_obv.py   (Dip OBV Sıkı v1.6, günlük, varsayılan ayarlar)
  D2  = dip_obv_2.py (v1.6 ayar seti 2: RelVol 14, OBV 98, NetFlow 41, RSI 3, Vol 1.1)
  D5  = signals.py dip_components (sitedeki Dip OBV Dengeli v1.5 formülü, aynı ayarlar, günlük mumda)
  BH  = Büyük Hareket (şimdiki Kuyruk sinyali, kıyas için)
  BH+Dip = son 20 günde D1 veya D2 sinyali almış hisselerde gelen BH sinyali
  BH ∪ Dip = BH ve D1/D2 sinyallerinin hepsi aynı portföye (daha çok fırsat)
Kural (sitedeki Kuyruk gibi): sinyalden ertesi gün kapanış girişi, izleyen stop %25, azami 252 gün,
maliyet %0,8. Rastgele kıyas: aynı günlerde likit hisselerden rastgele seçim, aynı çıkış kuralı.
Portföy: en fazla K pozisyon (her biri toplam değer / K), boş yer yoksa sinyal atlanır.
Uyarılar: hayatta kalan hisse yanlılığı, kapanış bazlı (tavan/taban dolum sorunu yok sayılır).
"""
import numpy as np
import pandas as pd

import buyuk as BY
import dip_obv as D1
import dip_obv_2 as D2
import kuyruk_portfoy as KP
import signals as S

LINES = []
PERIOD = "5y"
COST = 0.8
SL = 25
HOLD = 252
DELAY = 1
KS = (10, 20)
YAKIN = 20
DRAWS = 20
SEED = 11


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def veri():
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({PERIOD}, günlük OHLCV)...", flush=True)
    f = S.fetch_intraday(symbols, PERIOD, interval="1d", chunk=60)
    C = f["Close"]
    idx = pd.to_datetime(C.index)
    idx = idx.tz_localize(None) if idx.tz is not None else idx
    idx = idx.normalize()
    fr = {}
    for k, df in f.items():
        df = df.copy()
        df.index = idx
        df = df[~df.index.duplicated(keep="last")]
        fr[k] = df
    keep = fr["Close"].columns[fr["Close"].notna().sum() >= 130]
    for k in fr:
        fr[k] = fr[k].reindex(columns=keep)
    fr["Close"] = fr["Close"].dropna(how="all")
    ix = fr["Close"].index
    for k in fr:
        fr[k] = fr[k].reindex(ix)
    fr["Close"] = fr["Close"].ffill(limit=3)
    return fr


def xu100_seri(index):
    try:
        import yfinance as yf
        h = yf.Ticker("XU100.IS").history(period=PERIOD, auto_adjust=True)["Close"]
        h.index = pd.to_datetime(h.index)
        if h.index.tz is not None:
            h.index = h.index.tz_localize(None)
        h.index = h.index.normalize()
        h = h[~h.index.duplicated(keep="last")]
        return h.reindex(index).ffill()
    except Exception as e:
        print("XU100 alınamadı:", e)
        return None


def dip_sinyalleri(fr, xclose):
    """Her hisse için D1, D2, D5 sinyal matrisleri (T x N bool)."""
    O, H, L, C, V = fr["Open"], fr["High"], fr["Low"], fr["Close"], fr["Volume"]
    T, N = C.shape
    M = {k: np.zeros((T, N), bool) for k in ("D1", "D2", "D5")}
    for j, s in enumerate(C.columns):
        d = pd.DataFrame({"open": O[s], "high": H[s], "low": L[s], "close": C[s], "volume": V[s]}).dropna()
        d = d[(d["close"] > 0) & (d["high"] >= d["low"])]
        if len(d) < 150:
            continue
        pos = C.index.get_indexer(d.index)
        for key, mod in (("D1", D1), ("D2", D2)):
            try:
                r = mod.hesapla(d, xclose)
                sg = mod.cooldown_uygula(r["core"]).to_numpy()
                M[key][pos[sg], j] = True
            except Exception as e:
                print(f"{s} {key} atlandı: {e}")
        try:
            r = S.dip_components(d["high"], d["low"], d["close"], d["volume"])
            b = r["buy"].fillna(False).to_numpy()
            last = -10**9
            for i in np.flatnonzero(b):
                if i - last >= 10:
                    M["D5"][pos[i], j] = True
                    last = i
        except Exception as e:
            print(f"{s} D5 atlandı: {e}")
    return M


def tek_sonuc(C, Cf, i, j):
    t0 = i + DELAY
    T = C.shape[0]
    if t0 >= T or not np.isfinite(C[t0, j]) or C[t0, j] <= 0:
        return None
    p0 = C[t0, j]
    pk = p0
    for t in range(t0 + 1, min(T, t0 + HOLD + 1)):
        p = Cf[t, j]
        if not np.isfinite(p):
            continue
        pk = max(pk, p)
        if p <= pk * (1 - SL / 100.0) or t - t0 >= HOLD:
            return (p / p0 - 1) * 100 - COST
    return None


def build(sig, T, rng):
    d = {}
    for i, j in sig:
        t = i + DELAY
        if t < T:
            d.setdefault(t, []).append(j)
    for t in d:
        d[t] = [d[t][k] for k in rng.permutation(len(d[t]))]
    return d


def simulate(C, Cf, by_day, K, start):
    T = C.shape[0]
    half = COST / 200.0
    cash = 1.0
    pos = {}
    eq = np.full(T, np.nan)
    skipped = ntr = 0
    for t in range(start, T):
        for j in list(pos.keys()):
            sh, pk, ei = pos[j]
            p = Cf[t, j]
            if np.isfinite(p) and p > pk:
                pos[j][1] = pk = p
            if (np.isfinite(p) and p <= pk * (1 - SL / 100.0)) or (t - ei >= HOLD):
                cash += sh * p * (1 - half)
                del pos[j]
        js = by_day.get(t)
        if js:
            V = cash + sum(v[0] * Cf[t, j] for j, v in pos.items())
            for j in js:
                if j in pos:
                    continue
                if len(pos) >= K or cash <= 1e-9:
                    skipped += 1
                    continue
                p = C[t, j]
                if not np.isfinite(p) or p <= 0:
                    continue
                size = min(V / K, cash)
                cash -= size
                pos[j] = [size * (1 - half) / p, p, t]
                ntr += 1
        eq[t] = cash + sum(v[0] * Cf[t, j] for j, v in pos.items())
    return eq, ntr, skipped


def run(fr):
    close, volume = fr["Close"], fr["Volume"]
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    T, N = C.shape
    dates = close.index
    kod = [c.replace(".IS", "") for c in close.columns]
    L = BY.likit_maske(close, volume)

    xu = xu100_seri(dates)
    M = dip_sinyalleri(fr, xu)
    mask = BY.ozellikler(close, volume)
    ei, ej = BY.sinyaller(mask, BY.PARAM["cooldown"])
    bh = sorted(zip((int(i) for i in ei), (int(j) for j in ej)))

    dip_any = M["D1"] | M["D2"]
    yakin = pd.DataFrame(dip_any).rolling(YAKIN, min_periods=1).max().to_numpy().astype(bool)
    sets = {
        "BH (Kuyruk)": bh,
        "D1 Dip v1.6": sorted(zip(*map(lambda a: a.tolist(), np.nonzero(M["D1"])))),
        "D2 Dip ayar 2": sorted(zip(*map(lambda a: a.tolist(), np.nonzero(M["D2"])))),
        "D5 Dengeli v1.5": sorted(zip(*map(lambda a: a.tolist(), np.nonzero(M["D5"])))),
        "BH + son 20g Dip": [(i, j) for i, j in bh if yakin[i, j]],
    }
    birlesik = {}
    for nm in ("BH (Kuyruk)", "D1 Dip v1.6", "D2 Dip ayar 2"):
        for i, j in sets[nm]:
            birlesik[(i, j)] = 1
    sets["BH ∪ Dip (hepsi)"] = sorted(birlesik)

    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse (günlük OHLCV).")
    out("Sinyal sayıları: " + ", ".join(f"{k} {len(v)}" for k, v in sets.items()))
    out(f"Kural: ertesi gün kapanış girişi, izleyen stop %{SL}, azami {HOLD} gün, maliyet %{COST}. "
        f"Rastgele = aynı günler, likit hisseler, {DRAWS} çekiliş.")

    rng = np.random.default_rng(SEED)
    out()
    out("=== Tek tek sinyal sonucu (sermaye kısıtı yok) ===")
    out(f"  {'set':<20}{'n':>5}{'ort%':>8}{'medyan%':>9}{'kazanan%':>10}{'>=+100%':>9}{'rastgele ort%':>15}{'fark':>7}")
    for nm, sig in sets.items():
        rs, rr = [], []
        for i, j in sig:
            r = tek_sonuc(C, Cf, i, j)
            if r is None:
                continue
            rs.append(r)
            c = np.flatnonzero(L[i] & np.isfinite(C[i]))
            if len(c):
                for jj in rng.choice(c, size=min(DRAWS, len(c)), replace=False):
                    x = tek_sonuc(C, Cf, i, int(jj))
                    if x is not None:
                        rr.append(x)
        if not rs:
            out(f"  {nm:<20}{0:>5}   (sonuçlanan sinyal yok)")
            continue
        v = np.array(rs)
        ro = float(np.mean(rr)) if rr else float("nan")
        out(f"  {nm:<20}{len(v):>5}{v.mean():>+8.1f}{np.median(v):>+9.1f}{(v > 0).mean() * 100:>10.0f}"
            f"{(v >= 100).mean() * 100:>9.1f}{ro:>+15.1f}{v.mean() - ro:>+7.1f}")

    start = min(i for i, _ in bh) + DELAY
    ds = dates[start:]
    xm = None
    if xu is not None and xu.iloc[start:].notna().all():
        xa = xu.iloc[start:].to_numpy(dtype=float)
        xm = KP.metrics(xa / xa[0], ds)
    yil = {}
    for K in KS:
        out()
        out(f"=== Portföy, K={K} pozisyon (başlangıç {dates[start]:%d.%m.%Y}) ===")
        out(f"  {'':<20}{'yıllık%':>8}{'maksDüş':>8}{'son x':>8}{'22hariç':>9}{'işlem':>7}{'atlan':>7}")
        for nm, sig in sets.items():
            if not sig:
                continue
            eq, ntr, skp = simulate(C, Cf, build(sig, T, np.random.default_rng(SEED)), K, start)
            e = eq[start:] / eq[start]
            m = KP.metrics(e, ds)
            yil.setdefault(K, {})[nm] = m["yearly"]
            out(f"  {nm:<20}{KP.f1(m['cagr']):>8}{KP.f1(m['dd']):>8}{m['x']:>8.2f}{KP.f1(m['ex22']):>9}"
                f"{ntr:>7}{skp:>7}")
        if xm is not None:
            out(f"  {'BIST 100':<20}{KP.f1(xm['cagr']):>8}{KP.f1(xm['dd']):>8}{xm['x']:>8.2f}{KP.f1(xm['ex22']):>9}")
            yil[K]["BIST 100"] = xm["yearly"]

    years = sorted(int(y) for y in set(ds.year))
    for K in KS:
        out()
        out(f"=== Yıl yıl %, K={K} (ilk ve son yıl kısmi) ===")
        out(f"  {'':<20}" + "".join(f"{y:>7}" for y in years))
        for nm, yr in yil[K].items():
            out(f"  {nm:<20}" + "".join(f"{KP.f1(yr.get(y), 0):>7}" for y in years))

    out()
    out("=== Son 30 günün günlük Dip sinyalleri ===")
    son = []
    for key in ("D1", "D2", "D5"):
        for i, j in zip(*np.nonzero(M[key])):
            if i >= T - 30:
                son.append((int(i), key, kod[j]))
    for i, key, k in sorted(son, reverse=True):
        out(f"  {k:<7} {key}  {dates[i]:%d.%m.%Y}")
    if not son:
        out("  (sinyal yok)")


def main():
    fr = veri()
    run(fr)
    with open("dip_kuyruk_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
