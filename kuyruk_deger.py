"""
kuyruk_deger.py - Kuyruk ile Değer (ucuz_kalite) stratejilerini BİRLEŞTİRME testi.
Hiçbir dosyayı değiştirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kuyruk_deger_rapor.txt).

Kuyruk kuralı (sitedeki gibi): Büyük Hareket sinyali, ertesi gün kapanışından giriş, izleyen stop %25,
azami 252 gün, en fazla K pozisyon (her biri toplam değer / K), boş yer yoksa sinyal atlanır, maliyet %0,8.
Değer kuralı (Değer sekmesindeki uk20): her bilanço döneminde likit hisselerde bp + ey + roe sıra ortalaması,
en iyi 20 hisse eşit ağırlık, dönem değişince yenilenir, maliyet %0,8 (değişen kısım için).

Denenen birleşimler (hepsi aynı başlangıç gününden, BIST 100 ile kıyaslı):
  1) Kuyruk düz          : aynı gün birden çok sinyal varsa sıra rastgele (sabit tohum).
  2) Kuyruk öncelik      : aynı gün sinyaller Değer puanına göre sıralanır (yüksek puan önce alınır).
  3) Kuyruk filtre >=50  : sadece Değer puanı üst yarıda olan hisselerin sinyali alınır.
  4) Kuyruk filtre >=70  : sadece Değer puanı üst %30'da olanlar.
  5) Değer uk20          : tek başına.
  6) %50 Kuyruk + %50 Değer      : başta para ikiye bölünür, ikisi ayrı yürür (birbirine aktarma yok).
  7) %50 Kuyruk öncelik + %50 Değer
Değer puanı = o anki son açıklanmış bilançoya göre likit evrendeki ucuz_kalite yüzdeliği (0-1), sinyal günü
bilinen değer kullanılır (ileriye bakma yok). Bilançosu olmayan hisseye (bankalar vb.) puan yok: filtrede
elenir, öncelikte en sona konur.
Uyarılar: hisse sayısı güncel (bedelsizler düzeltilmiş fiyatla doğru yakalanıyor), hayatta kalan hisse
yanlılığı, kapanış bazlı (tavan/taban dolum sorunu yok sayılır).
"""
import glob

import numpy as np
import pandas as pd

import buyuk as BY
import kuyruk_portfoy as KP
from bilanco_test import LAG, bilanco_yukle

LINES = []
PERIOD = "5y"
COST = 0.8
SL = 25
HOLD = 252
DELAY = 1
KS = (10, 20)
TOPN = 20
SEED = 11


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def deger_hazirla(close, volume):
    """Değer puanı matrisi (T x N) ve her rebalance için uk20 listesi."""
    w = bilanco_yukle()
    d = pd.read_csv(glob.glob("**/deger_hisse.csv", recursive=True)[0])
    hisse = d.dropna(subset=["hisse"]).set_index("kod")["hisse"]
    kodlar = [c.replace(".IS", "") for c in close.columns]
    cl = close.copy()
    cl.columns = kodlar
    tl = cl * volume.set_axis(kodlar, axis=1).fillna(0)
    lik_rank = tl.rolling(60, min_periods=30).median().rank(axis=1, pct=True)

    # ölçek kontrolü (deger_test.py ile aynı)
    son = None
    for (y, a), g in w.groupby(["yil", "ay"]):
        if son is None or len(g) >= 200:
            son = g
    g = son.set_index("kod")
    mc_son = cl.ffill().iloc[-1] * hisse.reindex(cl.columns)
    med = (mc_son.reindex(g.index) / g["2N"]).dropna().median()
    olcek = 1000.0 if med > 50 else 1.0
    w["2N"] = w["2N"] * olcek
    w["3L"] = w["3L"] * olcek
    print(f"ölçek kontrol: PD/DD medyan {med:.2f} -> x{olcek:.0f}", flush=True)

    reb = []
    for (yil, ay), g in w.groupby(["yil", "ay"]):
        avail = (pd.Timestamp(int(yil), int(ay), 1) + pd.offsets.MonthEnd(0)
                 + pd.Timedelta(days=LAG[int(ay)]))
        pos = cl.index.searchsorted(avail)
        if pos >= len(cl) - 1:
            continue
        g = g.set_index("kod")
        px = cl.iloc[pos]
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
        reb.append((pos, int(yil), int(ay), uk.rank(pct=True), list(uk.nlargest(TOPN).index)))
    reb.sort(key=lambda x: x[0])

    T, N = cl.shape
    S = np.full((T, N), np.nan)
    col = {k: j for j, k in enumerate(kodlar)}
    for i, (pos, _, _, puan, _) in enumerate(reb):
        son_pos = reb[i + 1][0] if i + 1 < len(reb) else T
        for k, v in puan.items():
            j = col.get(k)
            if j is not None:
                S[pos:son_pos, j] = v
    return S, reb, kodlar


def deger_yol(close, reb):
    """uk20 portföy değer yolu (tam uzunluk, ilk rebalance öncesi NaN)."""
    cf = close.ffill()
    cf.columns = [c.replace(".IS", "") for c in cf.columns]
    T = len(cf)
    eq = np.full(T, np.nan)
    val, prev = 1.0, set()
    eq[reb[0][0]] = 1.0
    for i, (pos, _, _, _, kod) in enumerate(reb):
        son = reb[i + 1][0] if i + 1 < len(reb) else T - 1
        kod = [k for k in kod if k in cf.columns]
        if not kod:
            continue
        f = len(set(kod) - prev) / len(kod)
        val *= (1 - COST / 100.0 * f)
        seg = cf.iloc[pos:son + 1][kod] / cf.iloc[pos][kod]
        port = seg.mean(axis=1).to_numpy() * val
        eq[pos + 1:son + 1] = port[1:]
        if len(port) > 1:
            val = port[-1]
        prev = set(kod)
    return eq


def build(ei, ej, S, mode, T, rng_seed=SEED):
    """mode: 'duz', 'oncelik', 'f50', 'f70'"""
    rng = np.random.default_rng(rng_seed)
    d = {}
    for i, j in zip(ei, ej):
        i, j = int(i), int(j)
        sc = S[i, j]
        if mode == "f50" and not (np.isfinite(sc) and sc >= 0.5):
            continue
        if mode == "f70" and not (np.isfinite(sc) and sc >= 0.7):
            continue
        t = i + DELAY
        if t >= T:
            continue
        d.setdefault(t, []).append((j, i, sc))
    for t in d:
        lst = [d[t][k] for k in rng.permutation(len(d[t]))]
        if mode == "oncelik":
            lst.sort(key=lambda x: -(x[2] if np.isfinite(x[2]) else -1.0))
        d[t] = [(j, i) for j, i, _ in lst]
    return d


def simulate(C, Cf, by_day, K, start):
    T = C.shape[0]
    half = COST / 200.0
    cash = 1.0
    pos = {}
    eq = np.full(T, np.nan)
    skipped = 0
    ntr = 0
    for t in range(start, T):
        for j in list(pos.keys()):
            sh, pk, ei = pos[j]
            p = Cf[t, j]
            if np.isfinite(p) and p > pk:
                pk = p
                pos[j][1] = pk
            if (np.isfinite(p) and p <= pk * (1 - SL / 100.0)) or (t - ei >= HOLD):
                cash += sh * p * (1 - half)
                del pos[j]
        js = by_day.get(t)
        if js:
            V = cash + sum(v[0] * Cf[t, j] for j, v in pos.items())
            for j, _ in js:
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


BAS = f"  {'':<32}{'yıllık%':>8}{'maksDüş':>8}{'son x':>8}{'22hariç':>9}{'işlem':>7}{'atlan':>7}"


def satir(ad, eq, ds, ntr=None, skp=None):
    m = KP.metrics(eq, ds)
    a = f"{ntr:>7}" if ntr is not None else f"{'-':>7}"
    b = f"{skp:>7}" if skp is not None else f"{'-':>7}"
    out(f"  {ad:<32}{KP.f1(m['cagr']):>8}{KP.f1(m['dd']):>8}{m['x']:>8.2f}{KP.f1(m['ex22']):>9}{a}{b}")
    return m


def run(close, volume):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    T, N = C.shape
    dates = close.index
    S, reb, kodlar = deger_hazirla(close, volume)
    dg = deger_yol(close, reb)

    mask = BY.ozellikler(close, volume)
    ei, ej = BY.sinyaller(mask, BY.PARAM["cooldown"])
    ei, ej = np.array(ei), np.array(ej)
    start = max(int(ei.min()) + DELAY, reb[0][0])
    ds = dates[start:]

    sc = np.array([S[i, j] for i, j in zip(ei, ej)])
    var = np.isfinite(sc)
    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse. Büyük Hareket sinyali: {len(ei)}, "
        f"Değer puanı olan: {var.sum()} (puansız {(~var).sum()}: bilançosu yok / likit değil).")
    out(f"Puanı olan sinyallerde Değer puanı: medyan {np.nanmedian(sc):.2f}; >=0,5: {(sc >= 0.5).sum()}, "
        f">=0,7: {(sc >= 0.7).sum()}.")
    out(f"Değer rebalance: {len(reb)} (ilk {dates[reb[0][0]]:%d.%m.%Y}). Ortak başlangıç: {dates[start]:%d.%m.%Y}.")
    out(f"Kuyruk: ertesi gün kapanış girişi, izleyen stop %{SL}, azami {HOLD} gün, maliyet %{COST}. "
        f"Değer: uk20, maliyet %{COST}. Kapanış bazlı.")

    # tek tek sinyal sonucu: puan kovalarına göre (sermaye kısıtı yok)
    out()
    out("=== Tek tek sinyal sonucu, Değer puanı kovasına göre (sermaye kısıtı yok, stop %25 / 252 gün) ===")
    res = []
    for i, j, s in zip(ei, ej, sc):
        t0 = int(i) + DELAY
        if t0 >= T or not np.isfinite(C[t0, j]):
            continue
        p0 = C[t0, j]
        pk = p0
        r = None
        for t in range(t0 + 1, min(T, t0 + HOLD + 1)):
            p = Cf[t, j]
            if not np.isfinite(p):
                continue
            pk = max(pk, p)
            if p <= pk * (1 - SL / 100.0) or t - t0 >= HOLD:
                r = (p / p0 - 1) * 100 - COST
                break
        if r is not None:
            res.append((s, r))
    rs = np.array(res)
    kovalar = [("puansız", ~np.isfinite(rs[:, 0])),
               ("puan <0,3", rs[:, 0] < 0.3),
               ("0,3-0,5", (rs[:, 0] >= 0.3) & (rs[:, 0] < 0.5)),
               ("0,5-0,7", (rs[:, 0] >= 0.5) & (rs[:, 0] < 0.7)),
               ("0,7 ve üstü", rs[:, 0] >= 0.7),
               ("TÜMÜ", np.ones(len(rs), bool))]
    out(f"  {'kova':<14}{'n':>5}{'ort%':>8}{'medyan%':>9}{'kazanan%':>10}{'>=+100%':>9}")
    for ad, mk in kovalar:
        v = rs[mk, 1]
        if len(v) == 0:
            continue
        out(f"  {ad:<14}{len(v):>5}{v.mean():>+8.1f}{np.median(v):>+9.1f}{(v > 0).mean() * 100:>10.0f}"
            f"{(v >= 100).mean() * 100:>9.1f}")

    xu = KP.xu100(ds)
    dgn = dg[start:] / dg[start]
    yillar = {}
    for K in KS:
        out()
        out(f"=== Portföy karşılaştırması, Kuyruk K={K} pozisyon ===")
        out(BAS)
        eqs = {}
        for mode, ad, kisa in (("duz", "Kuyruk düz", "Kuyruk düz"),
                               ("oncelik", "Kuyruk öncelik (Değer puanı)", "Kuyruk öncelik"),
                               ("f50", "Kuyruk filtre puan>=0,5", "Filtre >=0,5"),
                               ("f70", "Kuyruk filtre puan>=0,7", "Filtre >=0,7")):
            eq, ntr, skp = simulate(C, Cf, build(ei, ej, S, mode, T), K, start)
            e = eq[start:] / eq[start]
            eqs[mode] = e
            m = satir(ad, e, ds, ntr, skp)
            yillar.setdefault(K, {})[kisa] = m["yearly"]
        m = satir("Değer uk20 (tek başına)", dgn, ds)
        yillar[K]["Değer uk20"] = m["yearly"]
        m = satir("%50 Kuyruk düz + %50 Değer", 0.5 * eqs["duz"] + 0.5 * dgn, ds)
        yillar[K]["%50 düz+Değer"] = m["yearly"]
        m = satir("%50 Kuyruk öncelik + %50 Değer", 0.5 * eqs["oncelik"] + 0.5 * dgn, ds)
        yillar[K]["%50 önc+Değer"] = m["yearly"]
        if xu is not None:
            m = satir("BIST 100", xu / xu[0], ds)
            yillar[K]["BIST 100"] = m["yearly"]
        # iki stratejinin günlük getiri korelasyonu
        r1 = np.diff(eqs["duz"]) / eqs["duz"][:-1]
        r2 = np.diff(dgn) / dgn[:-1]
        ok = np.isfinite(r1) & np.isfinite(r2)
        out(f"  Kuyruk düz ile Değer günlük getiri korelasyonu: {np.corrcoef(r1[ok], r2[ok])[0, 1]:.2f} "
            f"(düşükse birleştirmek dalgalanmayı azaltır)")

    for K in KS:
        years = sorted(int(y) for y in set(ds.year))
        out()
        out(f"=== Yıl yıl %, K={K} (ilk ve son yıl kısmi) ===")
        out(f"  {'':<16}" + "".join(f"{y:>7}" for y in years))
        for ad, yr in yillar[K].items():
            s = f"  {ad:<16}"
            for y in years:
                s += f"{KP.f1(yr.get(y), 0):>7}"
            out(s)

    out()
    out("=== Son 60 günün Kuyruk sinyalleri ve Değer puanı ===")
    son = [(int(i), int(j), S[i, j]) for i, j in zip(ei, ej) if i >= T - 60]
    son.sort(key=lambda x: -(x[2] if np.isfinite(x[2]) else -1))
    for i, j, s in son:
        ps = f"{s:.2f}" if np.isfinite(s) else "yok"
        out(f"  {kodlar[j]:<7} sinyal {dates[i]:%d.%m.%Y}  Değer puanı {ps}")
    if not son:
        out("  (sinyal yok)")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, PERIOD)
    close.index = pd.to_datetime(close.index).tz_localize(None).normalize() \
        if getattr(close.index, "tz", None) is not None else pd.to_datetime(close.index).normalize()
    volume.index = close.index
    run(close, volume)
    with open("kuyruk_deger_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
