"""
kuyruk_teknik.py - Kuyruk 2'de kazananı (1,5 kata ulaşan, ek alım) kırmızıdan ayıran TEKNİK işaret arayışı.
Hiçbir dosyayı değiştirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kuyruk_teknik_rapor.txt).

Daha önce denenenler (kuyruk_eleme.py) bunlara dahil değil: güç 60/120g, oynaklık, fiyat, işlem hacmi,
hacim artışı, zirveye yakınlık, tavan sayısı, dayanıklılık, piyasa değeri, sinyal günü getirisi, 5g getiri,
20g ort. uzaklık, sinyal günü hacmi, piyasa genişliği.

BÖLÜM 1 - Yeni teknik ölçüler (sinyal günü bilinen): sıkışma (oynaklık daralması), taban derinliği,
          252g zirve kırılımı, zirveden beri gün, MA200 uzaklığı, ortalama dizilimi (20>50>200), RSI 14,
          OBV eğimi, OBV zirveye yakınlık, yukarı/aşağı hacim, trend düzgünlüğü, ardışık yükseliş,
          sinyal öncesi 10g getiri, endekse göre güç (RS) ve RS çizgisi zirvesi.
          Beşli dilim, 1,5 kata ulaşma oranı Y1 | Y2. İki yarıda aynı yön + en az 3 puan = TUTARLI.
BÖLÜM 2 - Teyitli giriş (giriş kuralının kendisi teknik ayırıcı): ertesi gün yukarı/aşağı kapanış,
          10 gün içinde sinyal kapanışının %5 üstüne çıkış, %5 geri çekilip sinyal kapanışını geri alma.
BÖLÜM 3 - Portföy (Kuyruk 2 kuralı: K=20, işlem hacmi önce, 1,5x'te ek alım): tutarlı ölçülerle %20 eleme
          (eşik SADECE Y1), birleşik puan %20 / %33 ve teyitli girişler. K=10/15/20/30 + K=20 maliyet %1,5.
          Asıl sınav: aynı sayıda sinyali RASTGELE eleyen 20 denemeye karşı (az sinyal almanın kendi etkisini
          ayıklar). SAĞLAM = 5 ayarın her birinde ve Y2'de en az 18/20 rastgele elemeyi geçmek VE en az
          4/5 ayarda Kuyruk 2'yi geçmek. (Sahte veride denendi: bu sınav olmadan rastgele veride bile
          'SAĞLAM' çıkan oluyordu.)
BÖLÜM 4 - Son sinyaller: tutarlı ölçülerdeki puanlar.
"""
import warnings

import numpy as np
import pandas as pd

import buyuk as BY
import buyuk2 as B2
import kuyruk_eleme as KE
import kuyruk_gelistir as KG
import kuyruk_portfoy as KP

warnings.filterwarnings("ignore")

LINES = []
AYAR = ((10, 0.8), (15, 0.8), (20, 0.8), (30, 0.8), (20, 1.5))
ANA = (20, 0.8)
ONCELIK = "işlem hacmi (TL)"
MIN_FARK = 3.0
SON_GUN = 130
ALT = 20
ESIK = 18
f1 = KE.f1


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def endeks(close):
    try:
        idx = B2.fetch_index(close)
        if isinstance(idx, pd.DataFrame):
            idx = idx.iloc[:, 0]
        if isinstance(idx, pd.Series):
            idx = idx.reindex(close.index).ffill()
        else:
            a = np.asarray(idx, dtype=float).ravel()
            if len(a) != len(close):
                return None
            idx = pd.Series(a, index=close.index)
        idx = idx.astype(float)
        return idx if idx.notna().sum() >= 200 else None
    except Exception as e:
        print("endeks alınamadı, RS ölçüleri atlanacak:", e)
        return None


def teknik(close, volume):
    r = close.pct_change(fill_method=None)
    lc = np.log(close.where(close > 0))
    F = {}
    F["sıkışma std20/std120"] = r.rolling(20, min_periods=15).std() / r.rolling(120, min_periods=60).std()
    b = close.shift(5)
    F["taban derinliği 120g"] = 1 - b.rolling(115, min_periods=60).min() / b.rolling(115, min_periods=60).max()
    F["252g zirve kırılımı"] = close / close.shift(1).rolling(252, min_periods=120).max()

    C1 = close.shift(1).to_numpy(dtype=float)
    T, N = C1.shape
    gun = np.full((T, N), np.nan)
    W = 252
    for t in range(120, T):
        w = C1[max(0, t - W + 1):t + 1]
        ok = np.isfinite(w).sum(axis=0) >= 120
        if ok.any():
            am = np.nanargmax(np.where(np.isfinite(w), w, -np.inf), axis=0)
            gun[t, ok] = (len(w) - 1 - am)[ok]
    F["zirveden beri gün"] = pd.DataFrame(gun, index=close.index, columns=close.columns)

    ma20 = close.rolling(20, min_periods=15).mean()
    ma50 = close.rolling(50, min_periods=40).mean()
    ma200 = close.rolling(200, min_periods=150).mean()
    F["MA200 uzaklık"] = close / ma200
    F["ortalama dizilimi"] = (((close > ma20) & ma20.notna()).astype(float)
                              + ((ma20 > ma50) & ma50.notna()).astype(float)
                              + ((ma50 > ma200) & ma200.notna()).astype(float)).where(ma200.notna())
    up = r.clip(lower=0)
    dn = (-r).clip(lower=0)
    rs = up.ewm(alpha=1 / 14, min_periods=14).mean() / dn.ewm(alpha=1 / 14, min_periods=14).mean()
    F["RSI 14"] = 100 - 100 / (1 + rs)

    vol = volume.fillna(0)
    obv = (np.sign(r).fillna(0) * vol).cumsum()
    F["OBV 60g eğim"] = (obv - obv.shift(60)) / vol.rolling(60, min_periods=40).sum()
    F["OBV zirveye yakınlık 120g"] = (obv - obv.rolling(120, min_periods=60).max()) / vol.rolling(120, min_periods=60).sum()
    upv = vol.where(r > 0, 0).rolling(50, min_periods=30).sum()
    dnv = vol.where(r < 0, 0).rolling(50, min_periods=30).sum()
    F["yukarı/aşağı hacim 50g"] = upv / dnv

    tt = pd.Series(np.arange(len(close), dtype=float), index=close.index)
    co = lc.rolling(120, min_periods=80).corr(tt)
    F["trend düzgünlüğü (R²)"] = co * co.abs()

    a = (r > 0).to_numpy()
    ard = np.zeros((T, N))
    ard[0] = a[0]
    for t in range(1, T):
        ard[t] = np.where(a[t], ard[t - 1] + 1, 0)
    F["ardışık yükseliş günü"] = pd.DataFrame(ard, index=close.index, columns=close.columns)
    F["sinyal öncesi 10g getiri"] = close.shift(1) / close.shift(11) - 1

    idx = endeks(close)
    if idx is not None:
        F["RS 60g (endekse göre)"] = (close / close.shift(60) - 1).sub(idx / idx.shift(60) - 1, axis=0)
        rsl = close.div(idx, axis=0)
        F["RS çizgisi zirvesi 120g"] = rsl / rsl.rolling(120, min_periods=60).max()
    return {k: KE.temiz(v.to_numpy(dtype=float)) for k, v in F.items()}


def tek_t0(C, Cf, t0, j):
    T = C.shape[0]
    if t0 >= T or not np.isfinite(C[t0, j]) or C[t0, j] <= 0:
        return None
    p0 = pk = p = C[t0, j]
    hit = False
    for t in range(t0 + 1, min(T, t0 + KG.HOLD + 1)):
        p = Cf[t, j]
        if not np.isfinite(p):
            continue
        pk = max(pk, p)
        if p >= p0 * 1.5:
            hit = True
        if p <= pk * (1 - KG.SL / 100.0) or t - t0 >= KG.HOLD:
            return "kapandı", hit, (p / p0 - 1) * 100 - KG.COST
    return "açık", hit, (p / p0 - 1) * 100 - KG.COST


TEYIT = (("şimdiki (ertesi gün)", "simdi"),
         ("ertesi gün yukarı kapanırsa", "yukari"),
         ("ertesi gün aşağı kapanırsa", "asagi"),
         ("10g içinde +%5 kırılım", "kirilim"),
         ("%5 geri çekilip geri alırsa", "geri"))


def girisler(C, sig, mode):
    T = C.shape[0]
    ent = []
    for i, j in sig:
        ps = C[i, j]
        if not np.isfinite(ps) or ps <= 0:
            continue
        if mode == "simdi":
            if i + 1 < T:
                ent.append((i + 1, i, j))
        elif mode in ("yukari", "asagi"):
            if i + 1 < T and np.isfinite(C[i + 1, j]):
                yuk = C[i + 1, j] >= ps
                if (mode == "yukari") == yuk:
                    ent.append((i + 1, i, j))
        elif mode == "kirilim":
            for t in range(i + 1, min(T, i + 11)):
                if np.isfinite(C[t, j]) and C[t, j] >= ps * 1.05:
                    ent.append((t, i, j))
                    break
        elif mode == "geri":
            dip = False
            for t in range(i + 1, min(T, i + 16)):
                p = C[t, j]
                if not np.isfinite(p):
                    continue
                if p <= ps * 0.95:
                    dip = True
                elif dip and p >= ps:
                    ent.append((t, i, j))
                    break
    return ent


def build_ent(ent, key):
    d = {}
    for t, i, j in ent:
        d.setdefault(t, []).append((j, i))
    for t in d:
        d[t].sort(key=lambda x: -key[x[1], x[0]] if np.isfinite(key[x[1], x[0]]) else 9.0)
        d[t] = [j for j, _ in d[t]]
    return d


def port(C, Cf, byday, start, k, cost):
    KG.K, KG.COST = k, cost
    eq, ntr, nek = KG.simulate(C, Cf, byday, start, "sabit", True)
    KG.COST = 0.8
    return eq[start:] / eq[start], ntr, nek


def run(close, volume):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    T, N = C.shape
    dates = close.index
    names = [str(c).replace(".IS", "") for c in close.columns]
    mask = BY.ozellikler(close, volume)
    ei, ej = BY.sinyaller(mask, BY.PARAM["cooldown"])
    sig = sorted(zip((int(i) for i in ei), (int(j) for j in ej)))
    key = KG.ozellikler(close, volume)[ONCELIK]
    print("teknik ölçüler hesaplanıyor...", flush=True)
    F = teknik(close, volume)

    start = sig[0][0] + KG.DELAY
    ds = dates[start:]
    mid = len(ds) // 2
    sinir = start + mid
    SI = np.array([i for i, _ in sig])
    SJ = np.array([j for _, j in sig])
    y1sig = SI < sinir
    VAL = {nm: A[SI, SJ] for nm, A in F.items()}
    sonuc = [tek_t0(C, Cf, i + 1, j) for i, j in sig]
    kapali = np.array([s is not None and s[0] == "kapandı" for s in sonuc])
    HIT = np.array([bool(s[1]) if s else False for s in sonuc])
    RET = np.array([s[2] if s else np.nan for s in sonuc])

    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse, Büyük Hareket sinyali {len(sig)}.")
    out(f"Yarılar: Y1 {ds[0]:%d.%m.%Y} - {ds[mid]:%d.%m.%Y}, Y2 {ds[mid]:%d.%m.%Y} - {ds[-1]:%d.%m.%Y}. "
        f"Eşikler SADECE Y1'den.")
    k1, k2 = kapali & y1sig, kapali & ~y1sig
    out(f"Sonuçlanan {kapali.sum()} (Y1 {k1.sum()}, Y2 {k2.sum()}); 1,5 kata ulaşan Y1 %{HIT[k1].mean() * 100:.1f}, "
        f"Y2 %{HIT[k2].mean() * 100:.1f}.")

    # ---------------- BÖLÜM 1 ----------------
    out()
    out("=== BÖLÜM 1: Yeni teknik ölçüler - 1,5 kata ulaşma oranı % (Q1 en düşük ... Q5 en yüksek) ===")
    secim = {}
    for nm in F:
        v = VAL[nm]
        ok = kapali & np.isfinite(v)
        if ok.sum() < 200:
            out(f"  {nm:<28} az veri ({ok.sum()})")
            continue
        q = np.full(len(v), -1)
        rk = pd.Series(v[ok]).rank(pct=True, method="first").to_numpy()
        q[ok] = np.minimum((rk * 5).astype(int), 4)

        def oran(m):
            return [HIT[m & (q == k)].mean() * 100 if (m & (q == k)).sum() >= 10 else np.nan for k in range(5)]
        a1, a2 = oran(y1sig), oran(~y1sig)
        ort = [np.nanmean(RET[q == k]) if (q == k).sum() else np.nan for k in range(5)]
        d1, d2 = a1[4] - a1[0], a2[4] - a2[0]
        tutar = (np.isfinite(d1) and np.isfinite(d2) and np.sign(d1) == np.sign(d2)
                 and min(abs(d1), abs(d2)) >= MIN_FARK)
        yon = 1 if d1 > 0 else -1
        secim[nm] = (yon, d1, d2, tutar, min(abs(d1), abs(d2)) if tutar else 0.0)
        s1 = " ".join(f"{x:3.0f}" for x in a1)
        s2 = " ".join(f"{x:3.0f}" for x in a2)
        et = f"TUTARLI ({'yüksek' if yon > 0 else 'düşük'} iyi)" if tutar else "-"
        out(f"  {nm:<28} Y1[{s1}] Y2[{s2}] Q1ort {f1(ort[0], 0)} Q5ort {f1(ort[4], 0)} {et}")
    tut = sorted([(nm, s) for nm, s in secim.items() if s[3]], key=lambda x: -x[1][4])
    out("  Tutarlı: " + (", ".join(nm for nm, _ in tut) if tut else "YOK"))

    # ---------------- BÖLÜM 2 ----------------
    out()
    out("=== BÖLÜM 2: Teyitli giriş - tek tek (giriş o kurala göre; sonuçlanan işlemler) ===")
    out(f"  {'':<32}{'giriş':>7}{'Y1 1,5x%':>10}{'Y2 1,5x%':>10}{'Y2 ort':>8}{'Y2 med':>8}{'Y2 kazanan%':>12}")
    ENT = {}
    for ad, md in TEYIT:
        ent = girisler(C, sig, md)
        ENT[md] = ent
        rs_ = [(i, tek_t0(C, Cf, t, j)) for t, i, j in ent]
        rs_ = [(i, s) for i, s in rs_ if s is not None and s[0] == "kapandı"]
        y1 = [s for i, s in rs_ if i < sinir]
        y2 = [s for i, s in rs_ if i >= sinir]
        h1 = np.mean([s[1] for s in y1]) * 100 if y1 else np.nan
        h2 = np.mean([s[1] for s in y2]) * 100 if y2 else np.nan
        r2 = np.array([s[2] for s in y2]) if y2 else np.array([np.nan])
        out(f"  {ad:<32}{len(ent):>7}{h1:>10.1f}{h2:>10.1f}{f1(np.nanmean(r2), 0):>8}{f1(np.nanmedian(r2), 0):>8}"
            f"{np.mean(r2 > 0) * 100:>12.1f}")

    # ---------------- BÖLÜM 3 ----------------
    puan_oz = [nm for nm, _ in tut[:4]]
    P = None
    if len(puan_oz) >= 2:
        P = pd.DataFrame({nm: KE.yon_pct(VAL[nm], y1sig, secim[nm][0]) for nm in puan_oz}).mean(axis=1).to_numpy()

    def puan_maske(q):
        ok = np.isfinite(P)
        return ~(ok & (P < np.quantile(P[y1sig & ok], q)))

    base_ent = ENT["simdi"]
    var = [("Kuyruk 2 (şimdiki)", base_ent)]
    for nm, s in tut[:6]:
        keep = KE.esik_maske(VAL[nm], y1sig, s[0], 0.20)
        ks = {(SI[x], SJ[x]) for x in np.flatnonzero(keep)}
        var.append((f"{nm[:24]} kötü %20 ele", [e for e in base_ent if (e[1], e[2]) in ks]))
    if P is not None:
        out()
        out(f"  Birleşik puan = {', '.join(puan_oz)}")
        for q in (0.20, 0.33):
            keep = puan_maske(q)
            ks = {(SI[x], SJ[x]) for x in np.flatnonzero(keep)}
            var.append((f"birleşik puan kötü %{int(q * 100)} ele", [e for e in base_ent if (e[1], e[2]) in ks]))
    for ad, md in TEYIT[1:]:
        var.append((f"teyit: {ad}", ENT[md]))

    out()
    out("=== BÖLÜM 3: Portföy (K=20, işlem hacmi önce, 1,5x'te ek alım) ===")
    out(f"  1. satır: yıllık % (K10..K20%1,5) ve K=20 maksDüş / 2022 hariç / Y1 / Y2.")
    out(f"  2. satır: aynı sayıda sinyali RASTGELE eleyen {ALT} denemeden kaçını geçtiği (her ayar + K20 Y2).")
    out(f"  SAĞLAM = her ayarda ve Y2'de en az {ESIK}/{ALT} rastgele elemeyi geçmek VE en az 4/5 ayarda "
        f"Kuyruk 2'yi geçmek. (Az sinyal almanın kendi etkisi böylece ayıklanır.)")
    out(f"  {'':<36}{'giriş':>6}{'K10':>6}{'K15':>6}{'K20':>6}{'K30':>6}{'K20%1,5':>8}"
        f"{'maksDüş':>8}{'22hariç':>8}{'Y1':>6}{'Y2':>6}  karar")
    temel = None
    for ad, ent in var:
        bd = build_ent(ent, key)
        cg = {}
        for (k, c) in AYAR:
            e, ntr, nek = port(C, Cf, bd, start, k, c)
            m = KP.metrics(e, ds)
            cg[(k, c)] = m["cagr"]
            if (k, c) == ANA:
                mm = m
                y1 = KG.cagr(e[:mid + 1], ds[:mid + 1])
                y2 = KG.cagr(e[mid:], ds[mid:])
        if temel is None:
            temel = (cg, y2, mm)
            say = None
            karar = "(kıyas)"
        else:
            # Rastgele eleme kontrolü: Kuyruk 2 girişlerinden AYNI SAYIDA sinyal rastgele seçilir.
            n = min(len(ent), len(base_ent))
            RM = {a: [] for a in AYAR}
            RY2 = []
            for s in range(ALT):
                sec = np.random.default_rng(100 + s).choice(len(base_ent), n, replace=False)
                bd2 = build_ent([base_ent[x] for x in sorted(sec)], key)
                for (k, c) in AYAR:
                    e, _, _ = port(C, Cf, bd2, start, k, c)
                    RM[(k, c)].append(KP.metrics(e, ds)["cagr"])
                    if (k, c) == ANA:
                        RY2.append(KG.cagr(e[mid:], ds[mid:]))
            say = [int((cg[a] > np.array(RM[a])).sum()) for a in AYAR]
            say_y2 = int((y2 > np.array(RY2)).sum())
            gecK2 = sum(cg[a] > temel[0][a] for a in AYAR)
            ok = all(x >= ESIK for x in say) and say_y2 >= ESIK and gecK2 >= 4
            karar = "SAĞLAM" if ok else "-"
        out(f"  {ad:<36}{len(ent):>6}" + "".join(f"{f1(cg[a], 0):>6}" for a in AYAR[:4])
            + f"{f1(cg[AYAR[4]], 0):>8}{f1(mm['dd'], 0):>8}{f1(mm['ex22'], 0):>8}{f1(y1, 0):>6}{f1(y2, 0):>6}"
            f"  {karar}")
        if say is not None:
            out(f"  {'':<36}rastgele elemeyi geçtiği: " + " ".join(f"{x}/{ALT}" for x in say)
                + f"  Y2 {say_y2}/{ALT}   Kuyruk 2'yi geçtiği ayar {gecK2}/5"
                + f"   (rastgele K20 medyan {f1(np.nanmedian(RM[ANA]), 0)})")
        if karar == "SAĞLAM" or say is None:
            ys = sorted(mm["yearly"])
            out(f"  {'':<36}yıl yıl: " + "  ".join(f"{y} {f1(mm['yearly'][y], 0)}" for y in ys))

    # ---------------- BÖLÜM 4 ----------------
    if not puan_oz:
        return
    out()
    out(f"=== BÖLÜM 4: Son sinyaller (son {SON_GUN} işlem günü), puan 0-100 (100 = iyi taraf) ===")
    PCT = {nm: KE.yon_pct(VAL[nm], y1sig, secim[nm][0]) * 100 for nm in puan_oz}
    out(f"  {'hisse':<7}{'sinyal':>11}{'durum':>9}{'getiri':>8}{'1,5x':>6}"
        + "".join(f"{nm[:11]:>13}" for nm in puan_oz) + f"{'puan':>6}")
    for x in np.flatnonzero(SI >= T - SON_GUN):
        s = sonuc[x]
        durum = s[0] if s else "-"
        ret = f1(s[2], 1) if s else "-"
        hit = ("evet" if s[1] else "hayır") if s else "-"
        deg = "".join(f"{PCT[nm][x]:>13.0f}" if np.isfinite(PCT[nm][x]) else f"{'-':>13}" for nm in puan_oz)
        pu = f"{P[x] * 100:>6.0f}" if P is not None and np.isfinite(P[x]) else f"{'-':>6}"
        out(f"  {names[SJ[x]]:<7}{dates[SI[x]]:%d.%m.%Y}{durum:>9}{ret:>8}{hit:>6}{deg}{pu}")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(close, volume)
    with open("kuyruk_teknik_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
