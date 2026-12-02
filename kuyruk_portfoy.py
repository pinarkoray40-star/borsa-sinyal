"""
kuyruk_portfoy.py - Kuyruk stratejisinin PORTFÖY simülasyonu (sınırlı sermaye, sınırlı eşzamanlı pozisyon).
Hiçbir dosyayı değiştirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kuyruk_portfoy_rapor.txt).

Kuyruk testinde her işlem ayrı ve sermaye sınırsız sayılmıştı. Burada gerçek bir kasa gibi yürütülür:
- Büyük Hareket sinyali (buyuk.py) günü kapanışından girilir.
- En fazla K pozisyon aynı anda açık; her giriş = (o günkü toplam değer / K). Boş yer yoksa sinyal atlanır.
  Aynı gün birden çok sinyal varsa sıra rastgele (sabit tohum).
- Çıkış: girişten sonraki en yüksek kapanıştan %sl düşüş (izleyen stop) ya da azami tutma günü dolunca, kapanıştan.
- Maliyet: alışta %0,4 + satışta %0,4 (toplam %0,8). Nakit faizi yok. Getiriler kapanışlar üstünden, boşluk/tavan
  kayması yok.
Kıyaslar: (1) RASTGELE: aynı günlerde aynı sayıda sinyal, ama likit hisselerden rastgele seçilir, aynı portföy kuralı
(10 çekiliş). (2) BIST 100 al-tut.
Çıktı: yıllık bileşik %, maks düşüş %, son x, 2022 hariç yıllık %, yıl yıl %, ortalama doluluk, atlanan sinyal.
Dönem ilk giriş gününden başlar.
"""
import numpy as np
import pandas as pd

import buyuk as BY

LINES = []
PERIOD = "5y"
COST = 0.8
STOPS = (25, 35)
HOLD = 252
KS = (10, 20, 30)
DRAWS = 10
SEED = 11


def out(s=""):
    print(s)
    LINES.append(s)


def simulate(C, Cf, by_day, K, sl, hold, start):
    T, N = C.shape
    half = COST / 200.0
    cash = 1.0
    pos = {}
    eq = np.full(T, np.nan)
    skipped = 0
    ntr = 0
    occ = []
    for t in range(start, T):
        for j in list(pos.keys()):
            sh, pk, ei = pos[j]
            p = Cf[t, j]
            if np.isfinite(p) and p > pk:
                pk = p
                pos[j][1] = pk
            if (np.isfinite(p) and p <= pk * (1 - sl / 100.0)) or (t - ei >= hold):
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
                sh = size * (1 - half) / p
                cash -= size
                pos[j] = [sh, p, t]
                ntr += 1
        val = cash + sum(v[0] * Cf[t, j] for j, v in pos.items())
        eq[t] = val
        occ.append(len(pos) / K)
    return eq, skipped, ntr, float(np.mean(occ)) if occ else 0.0


def metrics(eq, dates):
    r = eq[1:] / eq[:-1] - 1
    x = eq[-1] / eq[0]
    yrs = (dates[-1] - dates[0]).days / 365.25
    cagr = (x ** (1 / yrs) - 1) * 100 if yrs > 0 else float("nan")
    dd = float((eq / np.maximum.accumulate(eq) - 1).min() * 100)
    yy = np.asarray(dates[1:].year)
    rx = r[yy != 2022]
    ex = (np.prod(1 + rx) ** (252.0 / len(rx)) - 1) * 100 if len(rx) else float("nan")
    yearly = {}
    prev = eq[0]
    ya = np.asarray(dates.year)
    for y in np.unique(ya):
        idx = np.flatnonzero(ya == y)[-1]
        yearly[int(y)] = (eq[idx] / prev - 1) * 100
        prev = eq[idx]
    return dict(cagr=float(cagr), dd=dd, x=float(x), ex22=float(ex), yearly=yearly)


def f1(x, nd=1):
    return "  -  " if x is None or not np.isfinite(x) else f"{x:+.{nd}f}"


def yil_satiri(ad, yearly, years):
    s = f"  {ad:<12}"
    for y in years:
        s += f"{f1(yearly.get(y), 0):>7}"
    return s


def xu100(dates):
    try:
        import yfinance as yf
        h = yf.Ticker("XU100.IS").history(start=str(dates[0].date()), auto_adjust=True)["Close"]
        if h.index.tz is not None:
            h.index = h.index.tz_localize(None)
        h.index = h.index.normalize()
        s = h.reindex(pd.DatetimeIndex(dates).normalize()).ffill().bfill()
        if s.isna().any() or len(s) < 10:
            return None
        return s.to_numpy(dtype=float)
    except Exception as e:
        print("XU100 alınamadı:", e)
        return None


def run(close, volume):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    L = BY.likit_maske(close, volume)
    mask = BY.ozellikler(close, volume)
    ei, ej = BY.sinyaller(mask, BY.PARAM["cooldown"])
    ei, ej = np.array(ei), np.array(ej)
    T, N = C.shape
    dates = close.index
    start = int(ei.min())
    rng = np.random.default_rng(SEED)

    by_day = {}
    for i, j in zip(ei, ej):
        by_day.setdefault(int(i), []).append(int(j))
    for i in by_day:
        by_day[i] = [by_day[i][k] for k in rng.permutation(len(by_day[i]))]
    cand = {}
    for i in by_day:
        c = np.flatnonzero(L[i] & np.isfinite(C[i]) & (C[i] > 0))
        if len(c):
            cand[i] = c

    def rand_by_day():
        d = {}
        for i, js in by_day.items():
            c = cand.get(i)
            if c is None or len(c) == 0:
                d[i] = list(js)
                continue
            m = len(js)
            d[i] = [int(v) for v in rng.choice(c, size=m, replace=len(c) < m)]
        return d

    ds = dates[start:]
    years = sorted(set(int(y) for y in ds.year))
    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse. Büyük Hareket sinyali: {len(ei)}. "
        f"Portföy ilk giriş gününden ({dates[start]:%d.%m.%Y}) başlar.")
    out(f"Kural: en fazla K pozisyon, her giriş = toplam değer / K, azami tutma {HOLD} gün, maliyet %{COST} (gidiş-dönüş), "
        f"boş yer yoksa sinyal atlanır. Rastgele = aynı günler, likit hisselerden rastgele, {DRAWS} çekiliş (ortalama; "
        f"aralık parantezde). Getiriler kapanış bazlı, stop kayması/tavan-taban dolum sorunu yok (gerçekte daha kötü olur).")

    xu = xu100(ds)
    xm = None
    if xu is not None:
        xm = metrics(xu, ds)

    for sl in STOPS:
        for K in KS:
            eq, skipped, ntr, occ = simulate(C, Cf, by_day, K, sl, HOLD, start)
            m = metrics(eq[start:], ds)
            rms = []
            for _ in range(DRAWS):
                e2, _, _, _ = simulate(C, Cf, rand_by_day(), K, sl, HOLD, start)
                rms.append(metrics(e2[start:], ds))
            rc = [q["cagr"] for q in rms]
            gec = sum(1 for v in rc if v >= m["cagr"])
            ryr = {y: float(np.mean([q["yearly"].get(y, np.nan) for q in rms])) for y in years}
            out()
            out(f"=== İzleyen stop %{sl}, K={K} pozisyon (her biri ~%{100.0 / K:.1f}), azami {HOLD} gün ===")
            out(f"  {'':<12}{'yıllık%':>9}{'maksDüş%':>10}{'son x':>8}{'2022hariç%':>12}")
            out(f"  {'Sinyal':<12}{f1(m['cagr']):>9}{f1(m['dd']):>10}{m['x']:>8.2f}{f1(m['ex22']):>12}")
            out(f"  {'Rastgele':<12}{f1(np.mean(rc)):>9}{f1(np.mean([q['dd'] for q in rms])):>10}"
                f"{np.mean([q['x'] for q in rms]):>8.2f}{f1(np.mean([q['ex22'] for q in rms])):>12}"
                f"   (yıllık aralık {f1(min(rc))} .. {f1(max(rc))})")
            if xm is not None:
                out(f"  {'BIST 100':<12}{f1(xm['cagr']):>9}{f1(xm['dd']):>10}{xm['x']:>8.2f}{f1(xm['ex22']):>12}")
            out(f"  Sinyali geçen rastgele çekiliş: {gec}/{DRAWS}. İşlem {ntr}, atlanan sinyal {skipped}, "
                f"ortalama doluluk %{100 * occ:.0f}.")
            out("  Yıl yıl % (ilk ve son yıl kısmi):")
            out(f"  {'':<12}" + "".join(f"{y:>7}" for y in years))
            out(yil_satiri("Sinyal", m["yearly"], years))
            out(yil_satiri("Rastgele", ryr, years))
            if xm is not None:
                out(yil_satiri("BIST 100", xm["yearly"], years))


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({PERIOD})...")
    close, volume = S.fetch_all(symbols, PERIOD)
    run(close, volume)
    with open("kuyruk_portfoy_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
