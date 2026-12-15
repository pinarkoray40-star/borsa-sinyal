"""
kuyruk_temettu_birlesik.py - Kuyruk 2 (teyit + Kapi D) ile KAP temettu sinyalini TEK portfoyde birlestirme testi.
Hicbir dosyayi degistirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kuyruk_temettu_birlesik_rapor.txt).

Soru: Kuyruk 2'nin kapisi (genislik <%40) kapaliyken bosta duran sermaye temettu sinyaline gidince
getiri artiyor, dusus azaliyor mu?

Kuyruk 2 kismi: kuyruk_saglamlik.py ile ayni (teyit %0, K, islem hacmi oncelik, stop %25, 252 gun, 1,5x ek alim, Kapi D).
Temettu kismi: kap_karpayi_portfoy3.py'deki bakis sizintisiz olaylar (verim >= %4, ex'e >= 20 gun, giris duyuru
sonrasi ilk kapanis, cikis ex-1), pozisyon = portfoy x dilim.

Varyantlar (K=10/15/20/30 ve K=20 maliyet %1,5):
  TEMEL            : Kuyruk 2 tek basina (kapi kapaliyken nakit)
  T-kapali (5)     : kapi kapaliyken temettu girisleri, en cok 5 pozisyon x %10
  T-kapali (10)    : kapi kapaliyken temettu girisleri, en cok 10 pozisyon x %10 (tum sermaye)
  T-hep (5)        : temettu girisleri kapi acik/kapali her zaman, en cok 5 pozisyon x %10
Kiyas: Temettu tek basina (10 x %10), Kuyruk-temettu gunluk getiri korelasyonu.
Sinav: temettu girisleri ayni gun/cikis ile rastgele baska hisseye cevrilir (20 deneme).
BIRLESIK DAHA IYI = K=20'de Calmar en az 4/5 ayarda temelden iyi, maks dusus temelden en fazla 3 puan kotu,
Y1 ve Y2 yilligi temelden en fazla 15 puan dusuk degil, plasebo denemelerinin en az 18/20'sini Calmar'da gecmek.

Not: kap_karpayi_olaylar.csv sadece Subat-Temmuz duyurularini kapsar; Agustos-Ocak arasi temettu girisi
bu testte yok (siteye canli tarayici eklendiginde bu bosluk kapanir).
"""
import warnings

import numpy as np
import pandas as pd

import buyuk as BY
import kap_karpayi_portfoy3 as p3
import kap_karpayi_test as kt
import kuyruk_gelistir as KG
import kuyruk_portfoy as KP
import kuyruk_saglamlik as KS
import kuyruk_teknik as KT
import kuyruk_teyit as KY

warnings.filterwarnings("ignore")

LINES = []
AYAR = ((10, 0.8), (15, 0.8), (20, 0.8), (30, 0.8), (20, 1.5))
ANA = (20, 0.8)
ALT = 20
VMIN, LMIN = 4, 20
f1 = KT.f1


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def sim2(C, Cf, TVf, byday, tev, start, K, cost, mode, kapali, tcap, tslot, sl=0.25, hold=252, pyr=1.5):
    """Kuyruk 2 + temettu kolu, ortak nakit. mode: 'yok' | 'kapali' | 'hep'."""
    T = C.shape[0]
    half = cost / 200.0
    cash = 1.0
    pos, tpos = {}, {}
    pnl, tpnl = [], []
    tskip = 0
    eq = np.full(T, np.nan)

    def deger(t):
        v = cash
        for j, q in pos.items():
            v += q["sh"] * Cf[t, j]
        for j, q in tpos.items():
            v += q["sh"] * TVf[t, j]
        return v

    for t in range(start, T):
        # Kuyruk cikis / ek alim
        for j in list(pos.keys()):
            q = pos[j]
            p = Cf[t, j]
            if np.isfinite(p) and p > q["pk"]:
                q["pk"] = p
            if (np.isfinite(p) and p <= q["pk"] * (1 - sl)) or (t - q["t"] >= hold):
                pr = q["sh"] * p * (1 - half)
                cash += pr
                pnl.append(pr / q["inv"] - 1)
                del pos[j]
                continue
            if not q["ek"] and np.isfinite(p) and p >= q["e"] * pyr:
                V = deger(t)
                size = min(V / K * q["w"], cash)
                if size > V / K * q["w"] * 0.5:
                    cash -= size
                    q["sh"] += size * (1 - half) / p
                    q["inv"] += size
                q["ek"] = True
        # Temettu cikis
        for j in list(tpos.keys()):
            q = tpos[j]
            if t >= q["x"]:
                p = TVf[t, j]
                pr = q["sh"] * p * (1 - half)
                cash += pr
                tpnl.append(pr / q["inv"] - 1)
                del tpos[j]
        # Kuyruk giris (oncelik)
        lst = byday.get(t)
        if lst:
            V = deger(t)
            for j, w in lst:
                if j in pos or len(pos) >= K or cash <= 1e-9 or w <= 0:
                    continue
                p = C[t, j]
                if not np.isfinite(p) or p <= 0:
                    continue
                size = min(V / K * w, cash)
                cash -= size
                pos[j] = {"sh": size * (1 - half) / p, "pk": p, "e": p, "t": t, "ek": False, "inv": size, "w": w}
        # Temettu giris
        if mode != "yok":
            for o in tev.get(t, []):
                if mode == "kapali" and not kapali[t]:
                    continue
                j = o["j"]
                p = TVf[t, j]
                if j in tpos or len(tpos) >= tcap or not np.isfinite(p) or p <= 0:
                    tskip += 1
                    continue
                V = deger(t)
                size = min(V * tslot, cash)
                if size < V * tslot * 0.5:
                    tskip += 1
                    continue
                cash -= size
                tpos[j] = {"sh": size * (1 - half) / p, "x": o["x"], "inv": size}
        eq[t] = deger(t)
    return eq, np.array(pnl), np.array(tpnl), tskip


def olc2(C, Cf, TVf, byday, tev, start, ds, mid, kapali, k, c, mode, tcap, tslot):
    eq, pnl, tpnl, tskip = sim2(C, Cf, TVf, byday, tev, start, k, c, mode, kapali, tcap, tslot)
    e = eq[start:] / eq[start]
    m = KP.metrics(e, ds)
    m["calmar"] = m["cagr"] / abs(m["dd"]) if m["dd"] < 0 else np.nan
    m["y1"] = KG.cagr(e[:mid + 1], ds[:mid + 1])
    m["y2"] = KG.cagr(e[mid:], ds[mid:])
    m["enkotu"] = min(m["yearly"].values()) if m["yearly"] else np.nan
    r = e[1:] / e[:-1] - 1
    g = kapali[start + 1:]
    m["kap_gun"] = int(g.sum())
    m["kap_get"] = float((np.prod(1 + r[g]) - 1) * 100) if g.any() else np.nan
    m["ac_get"] = float((np.prod(1 + r[~g]) - 1) * 100) if (~g).any() else np.nan
    m["ret"] = r
    m["tn"] = len(tpnl)
    m["tort"] = float(np.mean(tpnl) * 100) if len(tpnl) else np.nan
    m["tkaz"] = float((tpnl > 0).mean() * 100) if len(tpnl) else np.nan
    m["tskip"] = tskip
    return m


def run(close, volume):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    T, N = C.shape
    cols = [str(c).replace(".IS", "") for c in close.columns]
    dates = kt.gunle(close.index)

    mask = BY.ozellikler(close, volume)
    ei, ej = BY.sinyaller(mask, BY.PARAM["cooldown"])
    sig = sorted(zip((int(i) for i in ei), (int(j) for j in ej)))
    key = KG.ozellikler(close, volume)["işlem hacmi (TL)"]
    start = sig[0][0] + KG.DELAY
    ds = close.index[start:]
    mid = len(ds) // 2

    ma50c = close.rolling(50, min_periods=40).mean()
    gen = (((close > ma50c) & ma50c.notna()).sum(axis=1) / ma50c.notna().sum(axis=1).replace(0, np.nan)).to_numpy()
    kapali = np.isfinite(gen) & (gen < 0.40)

    tabani = KY.girisler(C, sig, 0)
    WK = {(i, j): (0.0 if kapali[t] else 1.0) for t, i, j in tabani}
    byday = KS.build(tabani, WK, key)
    n_kapi = sum(1 for t, i, j in tabani if kapali[t])

    # Temettu olaylari (bakis sizintisiz)
    f = kt.olaylari_oku()
    semboller = sorted(set(f["kod"]))
    fiyat = kt.indir(semboller)
    tum = pd.DataFrame(fiyat).sort_index().ffill()
    TV = tum.reindex(dates, method="ffill").reindex(columns=cols)
    TVf = TV.to_numpy(dtype=float)
    kol = {s: i for i, s in enumerate(cols)}
    yfd = kt.yf_temettu(list(fiyat))
    spl = p3.splits_cek(list(fiyat))
    ev_all = p3.olaylar(f, dates, TVf, kol, yfd, spl)
    evT = sorted([o for o in ev_all if o["verim"] >= VMIN and o["lead"] >= LMIN and o["e"] >= start],
                 key=lambda o: o["e"])
    tev = {}
    for o in sorted(evT, key=lambda o: -o["verim"]):
        tev.setdefault(o["e"], []).append(o)
    n_kapali_ev = sum(1 for o in evT if kapali[o["e"]])

    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse, Buyuk Hareket sinyali {len(sig)}, "
        f"teyitli giris {len(tabani)} (Kapi D kapaliyken elenen {n_kapi}).")
    out(f"Yarilar: Y1 {ds[0]:%d.%m.%Y} - {ds[mid]:%d.%m.%Y}, Y2 {ds[mid]:%d.%m.%Y} - {ds[-1]:%d.%m.%Y}.")
    out(f"Temettu olayi (verim>={VMIN}, ex'e>={LMIN} gun, bakis sizintisiz): {len(evT)}; "
        f"bunlardan kapi kapaliyken girilen {n_kapali_ev}. Test suresince kapi kapali gun orani: "
        f"%{kapali[start:].mean() * 100:.0f}.")

    VARS = [("TEMEL: Kuyruk 2 tek basina", "yok", 0, 0.10),
            ("T-kapali (5 x %10)", "kapali", 5, 0.10),
            ("T-kapali (10 x %10)", "kapali", 10, 0.10),
            ("T-hep (5 x %10)", "hep", 5, 0.10)]

    out()
    out("=== Portfoy: K10..K20%1,5 sutunlari yillik %; Calmar = yillik / |maks dusus| ===")
    out(f"  {'':<28}{'K10':>6}{'K15':>6}{'K20':>6}{'K30':>6}{'K20%1,5':>8}{'maksDus':>8}{'Calmar':>7}"
        f"{'Y1':>6}{'Y2':>6}{'enKotuYil':>10}  karar")
    temel = None
    sonuc = {}
    for ad, mode, tcap, tslot in VARS:
        M = {a: olc2(C, Cf, TVf, byday, tev, start, ds, mid, kapali, a[0], a[1], mode, tcap, tslot) for a in AYAR}
        m = M[ANA]
        sonuc[ad] = M
        satir = (f"  {ad:<28}" + "".join(f"{f1(M[a]['cagr'], 0):>6}" for a in AYAR[:4])
                 + f"{f1(M[AYAR[4]]['cagr'], 0):>8}{f1(m['dd'], 0):>8}{m['calmar']:>7.2f}{f1(m['y1'], 0):>6}"
                 f"{f1(m['y2'], 0):>6}{f1(m['enkotu'], 0):>10}")
        if mode == "yok":
            temel = M
            out(satir + "  (kiyas)")
            continue
        t0 = temel[ANA]
        gec = sum(M[a]["calmar"] > temel[a]["calmar"] for a in AYAR)
        # plasebo: ayni gun/cikis, rastgele baska hisse
        pl = []
        gecerli = np.arange(N)
        for s in range(ALT):
            rng = np.random.default_rng(500 + s)
            tev2 = {}
            for o in evT:
                for _ in range(30):
                    j2 = int(rng.choice(gecerli))
                    if np.isfinite(TVf[o["e"], j2]) and np.isfinite(TVf[o["x"], j2]) and TVf[o["e"], j2] > 0:
                        tev2.setdefault(o["e"], []).append(dict(o, j=j2))
                        break
            pl.append(olc2(C, Cf, TVf, byday, tev2, start, ds, mid, kapali, ANA[0], ANA[1], mode, tcap, tslot)["calmar"])
        pl = np.array(pl)
        pgec = int((m["calmar"] > pl).sum())
        ok = (gec >= 4 and m["dd"] >= t0["dd"] - 3 and m["y1"] >= t0["y1"] - 15
              and m["y2"] >= t0["y2"] - 15 and pgec >= 18)
        out(satir + ("  BIRLESIK DAHA IYI" if ok else "  -"))
        out(f"  {'':<28}temelden iyi Calmar {gec}/5 ayar; plaseboyu Calmar'da gecti {pgec}/{ALT} "
            f"(plasebo ort Calmar {np.nanmean(pl):.2f}, gercek {m['calmar']:.2f})")

    out()
    out("=== K=20 ayrinti: kapi kapali / acik donem getirisi, temettu islemleri ===")
    out(f"  {'':<28}{'kapaliGun':>10}{'kapali%':>9}{'acik%':>9}{'tIslem':>8}{'tOrt%':>7}{'tKaz%':>7}{'tAtlanan':>9}")
    for ad, mode, tcap, tslot in VARS:
        m = sonuc[ad][ANA]
        out(f"  {ad:<28}{m['kap_gun']:>10}{f1(m['kap_get'], 0):>9}{f1(m['ac_get'], 0):>9}"
            f"{m['tn']:>8}{f1(m['tort'], 1):>7}{f1(m['tkaz'], 0):>7}{m['tskip']:>9}")

    out()
    out("=== Yil yil % (K=20) ===")
    ys = sorted({y for ad, *_ in VARS for y in sonuc[ad][ANA]["yearly"]})
    out(f"  {'':<28}" + "".join(f"{y:>7}" for y in ys))
    for ad, *_ in VARS:
        d = sonuc[ad][ANA]["yearly"]
        out(f"  {ad:<28}" + "".join(f"{f1(d.get(y, np.nan), 0):>7}" for y in ys))

    # Temettu tek basina + korelasyon
    mt = olc2(C, Cf, TVf, {}, tev, start, ds, mid, kapali, 20, 0.8, "hep", 10, 0.10)
    out()
    out("=== Temettu tek basina (10 x %10, Kuyruk yok) ===")
    out(f"  yillik %{f1(mt['cagr'], 0)}  maksDus %{f1(mt['dd'], 0)}  Calmar {mt['calmar']:.2f}  "
        f"Y1 {f1(mt['y1'], 0)}  Y2 {f1(mt['y2'], 0)}  islem {mt['tn']}  ort net %{f1(mt['tort'], 1)}")
    rk, rt = temel[ANA]["ret"], mt["ret"]
    n = min(len(rk), len(rt))
    kor = np.corrcoef(rk[:n], rt[:n])[0, 1]
    ayri = (rt[:n] != 0)
    kor2 = np.corrcoef(rk[:n][ayri], rt[:n][ayri])[0, 1] if ayri.sum() > 30 else np.nan
    out(f"  Gunluk getiri korelasyonu (Kuyruk 2, Temettu): tum gunler {kor:.2f}; temettu pozisyonu olan gunler {kor2:.2f}")

    out()
    out("Notlar: hisse listesi bugunun listesi (hayatta kalma yanliligi); temettu verisi Subat-Temmuz duyurulari; "
        "temettu kolunda stop yok, ex-1 cikis; Kuyruk kismi kuyruk_saglamlik.py ile birebir.")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(close, volume)
    with open("kuyruk_temettu_birlesik_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
