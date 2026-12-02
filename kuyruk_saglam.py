"""
kuyruk_saglam.py - Kuyruk portföyünün SAĞLAMLIK testi (kuyruk_portfoy.py'nin devamı, onu içe aktarır).
Hiçbir dosyayı değiştirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kuyruk_saglam_rapor.txt).

Soru: kuyruk_portfoy sonucu (yıllık +110..130) gerçekçi mi? Üç sertleştirme, hepsi izleyen stop %25, 252 gün:
A) Giriş gecikmesi: sinyal günü kapanışı yerine ertesi günün kapanışından giriş (tavan serisini kaçırma etkisi).
B) Hacim filtresi: sinyal günü 20 günlük medyan günlük işlem hacmi (kapanış x adet, TL) eşiğin üstünde olmalı.
   Eşik bilerek büyük tutulmadı: 0 (filtre yok), 2 milyon, 5 milyon TL.
C) En iyi 3 / 5 işlemi çıkar: o işlemlerin sinyalleri iptal edilir, portföy yeniden yürütülür.
Maliyet gidiş-dönüş %0,8, K pozisyon (her biri toplam değer / K), boş yer yoksa sinyal atlanır, kapanış bazlı.
Çıktı: yıllık %, maks düşüş %, son x, 2022 hariç %, işlem, atlanan sinyal; en sonda yıl yıl tablo.
"""
import numpy as np
import pandas as pd

import buyuk as BY
import kuyruk_portfoy as KP

LINES = []
PERIOD = "5y"
COST = 0.8
HOLD = 252
SL = 25
KS = (10, 20)
THRS = (0.0, 2e6, 5e6)
MAIN_THR = 2e6
SEED = 11


def out(s=""):
    print(s)
    LINES.append(s)


def build(ei, ej, med, thr, delay, T, drop=frozenset()):
    rng = np.random.default_rng(SEED)
    d = {}
    for i, j in zip(ei, ej):
        i, j = int(i), int(j)
        if thr > 0 and not (np.isfinite(med[i, j]) and med[i, j] >= thr):
            continue
        if (i, j) in drop:
            continue
        t = i + delay
        if t >= T:
            continue
        d.setdefault(t, []).append((j, i))
    for t in d:
        d[t] = [d[t][k] for k in rng.permutation(len(d[t]))]
    return d


def simulate2(C, Cf, by_day, K, sl, hold):
    T = C.shape[0]
    if not by_day:
        return None
    start = min(by_day)
    half = COST / 200.0
    cash = 1.0
    pos = {}
    eq = np.full(T, np.nan)
    skipped = 0
    trades = []
    for t in range(start, T):
        for j in list(pos.keys()):
            sh, pk, ei, size, isig = pos[j]
            p = Cf[t, j]
            if np.isfinite(p) and p > pk:
                pk = p
                pos[j][1] = pk
            if (np.isfinite(p) and p <= pk * (1 - sl / 100.0)) or (t - ei >= hold):
                proceeds = sh * p * (1 - half)
                cash += proceeds
                trades.append(((proceeds / size - 1) * 100, j, isig))
                del pos[j]
        js = by_day.get(t)
        if js:
            V = cash + sum(v[0] * Cf[t, j] for j, v in pos.items())
            for j, isig in js:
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
                pos[j] = [sh, p, t, size, isig]
        eq[t] = cash + sum(v[0] * Cf[t, j] for j, v in pos.items())
    return eq, start, skipped, trades


def satir(ad, res, dates, xu):
    eq, start, skipped, trades = res
    ds = dates[start:]
    m = KP.metrics(eq[start:], ds)
    return (f"  {ad:<34}{KP.f1(m['cagr']):>8}{KP.f1(m['dd']):>8}{m['x']:>8.2f}{KP.f1(m['ex22']):>9}"
            f"{len(trades):>6}{skipped:>7}"), m


BAS = f"  {'':<34}{'yıllık%':>8}{'maksDüş':>8}{'son x':>8}{'22hariç':>9}{'işlem':>6}{'atlan':>7}"


def run(close, volume):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    med = (close * volume).rolling(20, min_periods=10).median().to_numpy(dtype=float)
    mask = BY.ozellikler(close, volume)
    ei, ej = BY.sinyaller(mask, BY.PARAM["cooldown"])
    ei, ej = np.array(ei), np.array(ej)
    T, N = C.shape
    dates = close.index
    xu_full = KP.xu100(dates)

    v = np.array([med[i, j] for i, j in zip(ei, ej)])
    v = v[np.isfinite(v)]
    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse. Büyük Hareket sinyali: {len(ei)}.")
    out(f"Sinyal günü 20g medyan günlük işlem hacmi (TL), sinyallerde: %25 {np.percentile(v, 25) / 1e6:.2f} mn, "
        f"medyan {np.percentile(v, 50) / 1e6:.2f} mn, %75 {np.percentile(v, 75) / 1e6:.2f} mn.")
    for thr in THRS:
        k = sum(1 for i, j in zip(ei, ej) if thr == 0 or (np.isfinite(med[i, j]) and med[i, j] >= thr))
        out(f"  Eşik {thr / 1e6:.0f} mn TL: {k} sinyal kalıyor.")
    out(f"İzleyen stop %{SL}, azami {HOLD} gün, maliyet %{COST}. Getiriler kapanış bazlı. "
        f"gecikme 1 = sinyalden ertesi günün kapanışından giriş.")

    base_trades = {}
    for K in KS:
        out()
        out(f"=== A+B: giriş gecikmesi ve hacim eşiği, K={K} pozisyon ===")
        out(BAS)
        for thr in THRS:
            for delay in (0, 1):
                res = simulate2(C, Cf, build(ei, ej, med, thr, delay, T), K, SL, HOLD)
                if res is None:
                    continue
                ad = f"eşik {thr / 1e6:.0f} mn, gecikme {delay}"
                s, m = satir(ad, res, dates, xu_full)
                out(s)
                base_trades[(K, thr, delay)] = res
        if xu_full is not None:
            st = base_trades[(K, 0.0, 0)][1]
            xm = KP.metrics(xu_full[st:], dates[st:])
            out(f"  {'BIST 100 (ilk giriş gününden)':<34}{KP.f1(xm['cagr']):>8}{KP.f1(xm['dd']):>8}"
                f"{xm['x']:>8.2f}{KP.f1(xm['ex22']):>9}")

    yearly_rows = {}
    for K in KS:
        out()
        out(f"=== C: en iyi işlemleri çıkar (eşik {MAIN_THR / 1e6:.0f} mn, gecikme 1), K={K} ===")
        out(BAS)
        base = base_trades.get((K, MAIN_THR, 1))
        if base is None:
            continue
        tr = sorted(base[3], key=lambda x: -x[0])
        out("  Çıkarılan en iyi işlemler: " + ", ".join(
            f"{close.columns[j]} {dates[isig]:%d.%m.%Y} {r:+.0f}%" for r, j, isig in tr[:5]))
        for n in (0, 3, 5):
            drop = frozenset((isig, j) for r, j, isig in tr[:n])
            res = simulate2(C, Cf, build(ei, ej, med, MAIN_THR, 1, T, drop), K, SL, HOLD)
            if res is None:
                continue
            s, m = satir(f"en iyi {n} işlem çıkarıldı", res, dates, xu_full)
            out(s)
            if n == 0:
                yearly_rows[K] = (m, res[1])

    for K, (m, st) in yearly_rows.items():
        years = sorted(m["yearly"].keys())
        out()
        out(f"=== Yıl yıl %, eşik {MAIN_THR / 1e6:.0f} mn, gecikme 1, K={K} (ilk ve son yıl kısmi) ===")
        out(f"  {'':<12}" + "".join(f"{y:>7}" for y in years))
        out(KP.yil_satiri("Sinyal", m["yearly"], years))
        if xu_full is not None:
            xm = KP.metrics(xu_full[st:], dates[st:])
            out(KP.yil_satiri("BIST 100", xm["yearly"], years))


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({PERIOD})...")
    close, volume = S.fetch_all(symbols, PERIOD)
    run(close, volume)
    with open("kuyruk_saglam_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
