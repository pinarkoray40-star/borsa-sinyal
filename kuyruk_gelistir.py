"""
kuyruk_gelistir.py - Kuyruğu daha çok yakalama testi.
Hiçbir dosyayı değiştirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kuyruk_gelistir_rapor.txt).

Temel kural (sitedeki Kuyruk): Büyük Hareket sinyali, ertesi gün kapanış girişi, izleyen stop %25,
azami 252 gün, maliyet %0,8, portföy en fazla K=20 pozisyon (her biri toplam değer / K).

BÖLÜM 1 - 2 kat yapanların parmak izi: sinyal günü bilinen özellikler (beşli dilimler), +%100 ve üstü
  yapan oranı ve ortalama getiri. İLK yarıda seçilir, İKİNCİ yarıda sınanır.
BÖLÜM 2 - Öncelik: aynı gün birden çok sinyal varsa ve yer azsa, özelliğe göre sıralanır
  (yön ilk yarıdan seçilir). Hangi özellik kuyruğu daha çok yakalatıyor?
BÖLÜM 3 - Çıkış ve piramit:
  kademeli    : hisse girişin 2 katını görünce izleyen stop %25 -> %35
  kademeli2   : +%50'de %30, +%100'de %40
  piramit     : fiyat girişin 1,5 katına ilk çıktığında bir pay daha (toplam değer / K, nakit varsa)
  ve birleşimleri; en sonda en iyi öncelik + piramit + kademeli.
Her satırda yıllık %, maks düşüş, son x, 2022 hariç %, ilk yarı ve ikinci yarı yıllık %.
Uyarılar: hayatta kalan hisse yanlılığı, kapanış bazlı (tavan/taban dolum sorunu yok), çok deneme yapıldığı
için sadece İKİ YARIDA DA tutan iyileşmeye güvenilmeli.
"""
import glob

import numpy as np
import pandas as pd

import buyuk as BY
import buyuk2 as B2
import kuyruk_portfoy as KP

LINES = []
PERIOD = "5y"
COST = 0.8
SL = 25
HOLD = 252
DELAY = 1
K = 20
SEED = 11


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def ozellikler(close, volume):
    """Sinyal günü bilinen özellikler (T x N), hepsi gün içi yüzdelik sıra (0-1)."""
    r = close.pct_change(fill_method=None)
    tl = close * volume
    F = {}
    r60 = close / close.shift(60) - 1
    r120 = close / close.shift(120) - 1
    F["güç 60g"] = r60
    F["güç 120g"] = r120
    F["oynaklık 60g"] = r.rolling(60).std()
    F["fiyat seviyesi"] = close
    F["işlem hacmi (TL)"] = tl.rolling(20, min_periods=10).median()
    F["hacim artışı 20/120"] = tl.rolling(20, min_periods=10).mean() / tl.rolling(120, min_periods=60).mean()
    F["zirveye yakınlık 252g"] = close / close.rolling(252, min_periods=120).max()
    F["tavan sayısı 60g"] = (r >= 0.095).astype(float).rolling(60).sum()
    try:
        idx = B2.fetch_index(close)
        _, dr = B2.dayaniklilik(close, idx, 120)
        F["dayanıklılık 120g"] = dr
    except Exception as e:
        print("dayanıklılık hesaplanamadı:", e)
    try:
        d = pd.read_csv(glob.glob("**/deger_hisse.csv", recursive=True)[0])
        h = d.dropna(subset=["hisse"]).set_index("kod")["hisse"]
        hs = pd.Series([h.get(c.replace(".IS", ""), np.nan) for c in close.columns], index=close.columns)
        F["piyasa değeri"] = close * hs
    except Exception:
        print("deger_hisse.csv yok, piyasa değeri atlandı")
    return {k: v.rank(axis=1, pct=True).to_numpy(dtype=float) for k, v in F.items()}


def tek_sonuc(C, Cf, i, j):
    t0 = i + DELAY
    T = C.shape[0]
    if t0 >= T or not np.isfinite(C[t0, j]) or C[t0, j] <= 0:
        return None
    p0 = pk = C[t0, j]
    for t in range(t0 + 1, min(T, t0 + HOLD + 1)):
        p = Cf[t, j]
        if not np.isfinite(p):
            continue
        pk = max(pk, p)
        if p <= pk * (1 - SL / 100.0) or t - t0 >= HOLD:
            return (p / p0 - 1) * 100 - COST
    return None


def stop_orani(mode, kazanc):
    """kazanc = tepe / giriş."""
    if mode == "kademeli":
        return 0.35 if kazanc >= 2.0 else 0.25
    if mode == "kademeli2":
        return 0.40 if kazanc >= 2.0 else (0.30 if kazanc >= 1.5 else 0.25)
    return SL / 100.0


def simulate(C, Cf, by_day, start, stop_mode="sabit", piramit=False):
    T = C.shape[0]
    half = COST / 200.0
    cash = 1.0
    pos = {}
    eq = np.full(T, np.nan)
    ntr = nek = 0
    for t in range(start, T):
        for j in list(pos.keys()):
            q = pos[j]
            p = Cf[t, j]
            if np.isfinite(p) and p > q["pk"]:
                q["pk"] = p
            sl = stop_orani(stop_mode, q["pk"] / q["e"])
            if (np.isfinite(p) and p <= q["pk"] * (1 - sl)) or (t - q["t"] >= HOLD):
                cash += q["sh"] * p * (1 - half)
                del pos[j]
                continue
            if piramit and not q["ek"] and np.isfinite(p) and p >= q["e"] * 1.5:
                V = cash + sum(v["sh"] * Cf[t, jj] for jj, v in pos.items())
                size = min(V / K, cash)
                if size > V / K * 0.5:
                    cash -= size
                    q["sh"] += size * (1 - half) / p
                    q["ek"] = True
                    nek += 1
        js = by_day.get(t)
        if js:
            V = cash + sum(v["sh"] * Cf[t, j] for j, v in pos.items())
            for j in js:
                if j in pos:
                    continue
                if len(pos) >= K or cash <= 1e-9:
                    continue
                p = C[t, j]
                if not np.isfinite(p) or p <= 0:
                    continue
                size = min(V / K, cash)
                cash -= size
                pos[j] = {"sh": size * (1 - half) / p, "pk": p, "e": p, "t": t, "ek": False}
                ntr += 1
        eq[t] = cash + sum(v["sh"] * Cf[t, j] for j, v in pos.items())
    return eq, ntr, nek


def build(sig, T, key=None, yon=1):
    rng = np.random.default_rng(SEED)
    d = {}
    for i, j in sig:
        t = i + DELAY
        if t < T:
            d.setdefault(t, []).append((j, i))
    for t in d:
        lst = [d[t][k] for k in rng.permutation(len(d[t]))]
        if key is not None:
            lst.sort(key=lambda x: -(yon * key[x[1], x[0]]) if np.isfinite(key[x[1], x[0]]) else 9.0)
        d[t] = [j for j, _ in lst]
    return d


def cagr(e, ds):
    yrs = (ds[-1] - ds[0]).days / 365.25
    return ((e[-1] / e[0]) ** (1 / yrs) - 1) * 100 if yrs > 0 else float("nan")


BAS = f"  {'':<34}{'yıllık%':>8}{'maksDüş':>8}{'son x':>8}{'22hariç':>9}{'Y1%':>7}{'Y2%':>7}{'işlem':>7}"


def satir(ad, eq, start, ds, mid, ntr=None, ek=""):
    e = eq[start:] / eq[start]
    m = KP.metrics(e, ds)
    y1 = cagr(e[:mid + 1], ds[:mid + 1])
    y2 = cagr(e[mid:], ds[mid:])
    n = f"{ntr:>7}" if ntr is not None else f"{'-':>7}"
    out(f"  {ad:<34}{KP.f1(m['cagr']):>8}{KP.f1(m['dd']):>8}{m['x']:>8.2f}{KP.f1(m['ex22']):>9}"
        f"{KP.f1(y1):>7}{KP.f1(y2):>7}{n}{ek}")
    return m, y1, y2


def run(close, volume):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    T, N = C.shape
    dates = close.index
    mask = BY.ozellikler(close, volume)
    ei, ej = BY.sinyaller(mask, BY.PARAM["cooldown"])
    sig = sorted(zip((int(i) for i in ei), (int(j) for j in ej)))
    F = ozellikler(close, volume)

    start = sig[0][0] + DELAY
    ds = dates[start:]
    mid = len(ds) // 2
    sinir = start + mid
    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse, Büyük Hareket sinyali {len(sig)}.")
    out(f"Kural: ertesi gün kapanış girişi, izleyen stop %{SL}, azami {HOLD} gün, maliyet %{COST}, K={K}.")
    out(f"Yarılar: Y1 {ds[0]:%d.%m.%Y} - {ds[mid]:%d.%m.%Y}, Y2 {ds[mid]:%d.%m.%Y} - {ds[-1]:%d.%m.%Y} "
        f"(sinyal tarihine göre).")

    rows = []
    for i, j in sig:
        r = tek_sonuc(C, Cf, i, j)
        if r is not None:
            rows.append((i, j, r))
    R = np.array([r for _, _, r in rows])
    ii = np.array([i for i, _, _ in rows])
    y1m = ii < sinir
    out()
    out("=== BÖLÜM 1: 2 kat yapanların parmak izi (tek tek sinyal, sermaye kısıtı yok) ===")
    out(f"  Sonuçlanan sinyal {len(R)} (Y1 {y1m.sum()}, Y2 {(~y1m).sum()}). +%100 ve üstü oranı: "
        f"tümü %{(R >= 100).mean() * 100:.1f}, Y1 %{(R[y1m] >= 100).mean() * 100:.1f}, "
        f"Y2 %{(R[~y1m] >= 100).mean() * 100:.1f}. Ortalama {R.mean():+.1f}.")
    out("  Her özellik için sinyaller kendi içinde beşe bölünür (Q1 en düşük ... Q5 en yüksek): +%100 oranı %"
        " (Y1 | Y2), Q1 ve Q5 ortalama getiri.")
    secim = {}
    for nm, A in F.items():
        v = np.array([A[i, j] for i, j, _ in rows])
        ok = np.isfinite(v)
        if ok.sum() < 200:
            out(f"  {nm:<26} az veri ({ok.sum()})")
            continue
        q = np.full(len(v), -1)
        rk = pd.Series(v[ok]).rank(pct=True, method="first").to_numpy()
        q[ok] = np.minimum((rk * 5).astype(int), 4)

        def oran(mk):
            return [((R[mk & (q == k)] >= 100).mean() * 100) if (mk & (q == k)).sum() >= 10 else np.nan
                    for k in range(5)]
        a1, a2 = oran(y1m), oran(~y1m)
        ort = [R[q == k].mean() if (q == k).sum() else np.nan for k in range(5)]
        fark1 = a1[4] - a1[0]
        fark2 = a2[4] - a2[0]
        tutar = np.isfinite(fark1) and np.isfinite(fark2) and np.sign(fark1) == np.sign(fark2) and fark1 != 0
        secim[nm] = (1 if fark1 > 0 else -1, fark1, fark2, tutar)
        s1 = " ".join(f"{x:4.0f}" for x in a1)
        s2 = " ".join(f"{x:4.0f}" for x in a2)
        out(f"  {nm:<26} Y1 [{s1}] | Y2 [{s2}]  Q1 ort {ort[0]:+.0f} Q5 ort {ort[4]:+.0f}"
            f"  {'TUTARLI' if tutar else '-'}")

    xu = KP.xu100(ds)
    out()
    out(f"=== BÖLÜM 2: Öncelik (aynı gün sinyaller özelliğe göre sıralanır; yön Y1'den), K={K} ===")
    out(BAS)
    eq, ntr, _ = simulate(C, Cf, build(sig, T), start)
    base = satir("Düz Kuyruk (rastgele sıra)", eq, start, ds, mid, ntr)
    sonuc = {}
    for nm, (yon, f1_, f2_, tutar) in secim.items():
        eq, ntr, _ = simulate(C, Cf, build(sig, T, F[nm], yon), start)
        m, y1, y2 = satir(f"{nm} {'yüksek' if yon > 0 else 'düşük'} önce", eq, start, ds, mid, ntr,
                          "  *" if tutar else "")
        sonuc[nm] = (m["cagr"], y1, y2, yon, tutar)
    if xu is not None:
        satir("BIST 100", xu, 0, ds, mid)
    out("  * = parmak izinde iki yarıda da aynı yönde (TUTARLI)")

    adaylar = [(nm, v) for nm, v in sonuc.items()
               if v[4] and v[1] > base[1] and v[2] > base[2]]
    adaylar.sort(key=lambda x: -x[1][1])
    if adaylar:
        en_iyi, ev = adaylar[0]
        out(f"  Seçilen öncelik (tutarlı + iki yarıda da düz Kuyruk'tan iyi, Y1'e göre en iyisi): {en_iyi} "
            f"{'yüksek' if ev[3] > 0 else 'düşük'} önce")
    else:
        en_iyi, ev = None, None
        out("  İki yarıda da düz Kuyruk'u geçen tutarlı öncelik YOK.")

    out()
    out(f"=== BÖLÜM 3: Çıkış ve piramit (düz sıra), K={K} ===")
    out(BAS + f"{'ek alım':>9}")
    for ad, sm, pr in (("sabit stop %25 (şimdiki)", "sabit", False),
                       ("kademeli (2x'te %35)", "kademeli", False),
                       ("kademeli2 (1,5x %30, 2x %40)", "kademeli2", False),
                       ("piramit (1,5x'te ek pay)", "sabit", True),
                       ("piramit + kademeli", "kademeli", True),
                       ("piramit + kademeli2", "kademeli2", True)):
        eq, ntr, nek = simulate(C, Cf, build(sig, T), start, sm, pr)
        satir(ad, eq, start, ds, mid, ntr, f"{nek:>9}")
    if en_iyi is not None:
        out()
        out(f"=== Birleşik: {en_iyi} önceliği + çıkış seçenekleri, K={K} ===")
        out(BAS + f"{'ek alım':>9}")
        for ad, sm, pr in (("öncelik + sabit", "sabit", False), ("öncelik + kademeli", "kademeli", False),
                           ("öncelik + piramit", "sabit", True), ("öncelik + piramit + kademeli", "kademeli", True)):
            eq, ntr, nek = simulate(C, Cf, build(sig, T, F[en_iyi], ev[3]), start, sm, pr)
            m, _, _ = satir(ad, eq, start, ds, mid, ntr, f"{nek:>9}")
            if ad == "öncelik + piramit + kademeli":
                years = sorted(m["yearly"])
                out("  Yıl yıl %: " + "  ".join(f"{y} {KP.f1(m['yearly'][y], 0)}" for y in years))
        years = sorted(base[0]["yearly"])
        out("  Düz Kuyruk yıl yıl %: " + "  ".join(f"{y} {KP.f1(base[0]['yearly'][y], 0)}" for y in years))


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, PERIOD)
    run(close, volume)
    with open("kuyruk_gelistir_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
