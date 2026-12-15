"""
kuyruk_gevset.py - Kuyruk 2'nin Buyuk Hareket sartlarini gevsetme + "cok yukselenleri" secme testi.
Hicbir dosyayi degistirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kuyruk_gevset_rapor.txt).

TEMEL = sitedeki Kuyruk 2: BH sinyali (buyuk.py), teyit %0, Kapi D (genislik<%40), islem hacmi oncelik,
stop %25, 252 gun, 1,5x'te ek alim, maliyet %0,8 (kuyruk_saglamlik.py ile birebir).

Bolum 1 - Sart gevsetme: BH sartlarini (hareketli %40->50/60, kirilim 20g->10g, hacim kurumasi 0,7->0,85/1,0/yok,
          zirveye yakinlik %90->85/80) tek tek ve birlikte (G1, G2, G3) gevsetir. Her biri icin sinyal sayisi,
          tek tek 1,5x'e ulasma orani/ortalama getiri (yeni eklenen sinyaller ayri), portfoy sonucu.
Bolum 2 - Secim (G1 ve G2 havuzunda): giris gunu 15'e yakin ozelligin yuzdeligi ile 1,5x'e ulasmayi
          Y1'de olcer (|fark| >= 5 puan, en iyi 4 ozellik), Y2'de sinar; birlesik puanla ONCELIK ve %30 ELEME;
          rastgele oncelik/eleme (20 deneme) ve sitedeki islem hacmi onceligi ile kiyaslar.
Bolum 3 - Kapi esigi: TEMEL ve G1 icin genislik esigi %40/30/20/kapisiz.
GEVSEK IYI = K=20'de Calmar en az 4/5 ayarda temelden iyi, maks dusus temelden en fazla 3 puan kotu,
Y1 ve Y2 temelden en fazla 15 puan dusuk degil.
ONCELIK/ELEME IYI = Y2 yilligi isleme hacmi onceligi kadar ya da iyi, Calmar'da 4/5 ayarda ondan iyi ve
rastgele oncelikleri/elemeleri 4/5 ayarda en az 18/20 gecmek.
"""
import warnings

import numpy as np

import buyuk as BY
import kuyruk_gelistir as KG
import kuyruk_saglamlik as KS
import kuyruk_teknik as KT
import kuyruk_teyit as KY

warnings.filterwarnings("ignore")

LINES = []
AYAR = KS.AYAR
ANA = KS.ANA
ALT = 20
f1 = KT.f1
TEMEL_P = dict(q=0.6, n=20, kur=0.7, yak=0.90, lik=0.30)

VARYANT = [
    ("TEMEL (BH, sitedeki)", dict()),
    ("hareketli %50 (0,6->0,5)", dict(q=0.5)),
    ("hareketli %60 (0,6->0,4)", dict(q=0.4)),
    ("kirilim 10 gun", dict(n=10)),
    ("hacim kurumasi 0,85", dict(kur=0.85)),
    ("hacim kurumasi 1,0", dict(kur=1.0)),
    ("hacim kurumasi yok", dict(kur=None)),
    ("zirveye yakin %85", dict(yak=0.85)),
    ("zirveye yakin %80", dict(yak=0.80)),
    ("G1: %50 + kur 0,85 + yakin %85", dict(q=0.5, kur=0.85, yak=0.85)),
    ("G2: G1 + kirilim 10 + kur 1,0 + %80", dict(q=0.5, n=10, kur=1.0, yak=0.80)),
    ("G3: %60 + 10g + kur yok + %75", dict(q=0.4, n=10, kur=None, yak=0.75)),
]
SECIM_HAVUZ = ("G1: %50 + kur 0,85 + yakin %85", "G2: G1 + kirilim 10 + kur 1,0 + %80")
BASLIK = (f"  {'':<36}{'K10':>6}{'K15':>6}{'K20':>6}{'K30':>6}{'K20%1,5':>8}{'maksDus':>8}{'Calmar':>7}"
          f"{'Y1':>6}{'Y2':>6}{'enKotuYil':>10}  karar")


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


class Onbellek:
    def __init__(self, close, volume):
        self.close = close
        r = close.pct_change()
        self.hare = r.rolling(60).std().rank(axis=1, pct=True)
        self.ratio = volume.rolling(5).mean() / volume.rolling(60).mean()
        self.zirve = close.rolling(60).max()
        ciro = (close * volume).rolling(20).mean()
        self.likrank = ciro.rank(axis=1, pct=True)
        self.gecerli0 = close.notna() & close.shift(60).notna()
        self.kir = {}

    def maske(self, q, n, kur, yak, lik):
        if n not in self.kir:
            self.kir[n] = self.close >= self.close.shift(1).rolling(n).max()
        m = (self.gecerli0 & (self.likrank >= lik) & (self.hare >= q) & self.kir[n]
             & (self.close >= yak * self.zirve))
        if kur is not None:
            m = m & (self.ratio < kur)
        return m.fillna(False).to_numpy().astype(bool)


def tek(Cf, ent, sl=0.25, hold=252):
    """Giris (t) gunu kapanisindan izleyen stop %25 / 252 gun: (t, 1,5x'e ulasti mi, getiri %, bitti mi)."""
    res = {}
    for t, i, j in ent:
        p0 = Cf[t, j]
        if not np.isfinite(p0) or p0 <= 0:
            continue
        path = Cf[t + 1:t + 1 + hold, j]
        if len(path) == 0:
            continue
        pk = np.maximum.accumulate(np.maximum(path, p0))
        hit = np.flatnonzero(path <= pk * (1 - sl))
        if len(hit):
            k, bitti = int(hit[0]), True
        elif len(path) == hold:
            k, bitti = hold - 1, True
        else:
            k, bitti = len(path) - 1, False
        res[(i, j)] = (t, bool((path[:k + 1] >= p0 * 1.5).any()), float((path[k] / p0 - 1) * 100), bitti)
    return res


def tek_ozet(res, anahtar=None):
    v = [x for k, x in res.items() if x[3] and (anahtar is None or k in anahtar)]
    if not v:
        return "n 0"
    r = np.array([x[2] for x in v])
    return (f"n {len(v)}, 1,5x'e ulasan %{np.mean([x[1] for x in v]) * 100:.0f}, "
            f"ort {r.mean():+.0f}, med {np.median(r):+.0f}")


def satir(ad, M):
    m = M[ANA]
    return (f"  {ad:<36}" + "".join(f"{f1(M[a]['cagr'], 0):>6}" for a in AYAR[:4])
            + f"{f1(M[AYAR[4]]['cagr'], 0):>8}{f1(m['dd'], 0):>8}{m['calmar']:>7.2f}{f1(m['y1'], 0):>6}"
            f"{f1(m['y2'], 0):>6}{f1(m['enkotu'], 0):>10}")


def degerlendir(C, Cf, ent, W, key, start, ds, mid):
    return {a: KS.olc(C, Cf, ent, W, key, start, ds, mid, a[0], a[1]) for a in AYAR}


def yuzdelik(feats, ent):
    P = {}
    for ad, K in feats.items():
        d = {}
        for t, i, j in ent:
            row = K[i]
            v = row[j]
            if not np.isfinite(v):
                continue
            ok = np.isfinite(row)
            if ok.sum() < 50:
                continue
            d[(i, j)] = float((row[ok] < v).mean())
        P[ad] = d
    return P


def fark(pr, res, sinir, yari):
    ust, alt = [], []
    for k, v in pr.items():
        o = res.get(k)
        if o is None or not o[3]:
            continue
        if (o[0] < sinir) != (yari == 1):
            continue
        (ust if v >= 0.5 else alt).append(o[1])
    if len(ust) < 15 or len(alt) < 15:
        return np.nan
    return (np.mean(ust) - np.mean(alt)) * 100


def ort_satir(ad, R):
    """R: {ayar: [olc sonuclari]} -> rastgele denemelerin ortalamasi."""
    m = {a: np.mean([x["cagr"] for x in R[a]]) for a in AYAR}
    dd = np.mean([x["dd"] for x in R[ANA]])
    ca = np.nanmean([x["calmar"] for x in R[ANA]])
    y1 = np.mean([x["y1"] for x in R[ANA]])
    y2 = np.mean([x["y2"] for x in R[ANA]])
    ek = np.nanmean([x["enkotu"] for x in R[ANA]])
    return (f"  {ad:<36}" + "".join(f"{f1(m[a], 0):>6}" for a in AYAR[:4]) + f"{f1(m[AYAR[4]], 0):>8}"
            f"{f1(dd, 0):>8}{ca:>7.2f}{f1(y1, 0):>6}{f1(y2, 0):>6}{f1(ek, 0):>10}")


def run(close, volume):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    T, N = C.shape
    dates = close.index
    ob = Onbellek(close, volume)
    feats_all = KG.ozellikler(close, volume)
    feats = {ad: K for ad, K in feats_all.items() if hasattr(K, "shape") and K.shape == (T, N)}
    key_hacim = feats["işlem hacmi (TL)"]

    # temel maske, buyuk.py ile dogrulama
    m0 = ob.maske(**TEMEL_P)
    mk = np.array(BY.ozellikler(close, volume)).astype(bool)
    ei, ej = BY.sinyaller(m0, BY.PARAM["cooldown"])
    sig0 = sorted(zip((int(i) for i in ei), (int(j) for j in ej)))
    start = sig0[0][0] + KG.DELAY
    ds = dates[start:]
    mid = len(ds) // 2
    sinir = start + mid

    ma50c = close.rolling(50, min_periods=40).mean()
    gen = (((close > ma50c) & ma50c.notna()).sum(axis=1) / ma50c.notna().sum(axis=1).replace(0, np.nan)).to_numpy()

    def kapali_ac(esik):
        if esik is None:
            return np.zeros(T, dtype=bool)
        return np.isfinite(gen) & (gen < esik)

    kapali = kapali_ac(0.40)

    def ent_ve_sig(p):
        pp = dict(TEMEL_P)
        pp.update(p)
        msk = ob.maske(**pp)
        a, b = BY.sinyaller(msk, BY.PARAM["cooldown"])
        sg = sorted(zip((int(i) for i in a), (int(j) for j in b)))
        return KY.girisler(C, sg, 0), len(sg)

    def agirlik(ent, kap):
        return {(i, j): (0.0 if kap[t] else 1.0) for t, i, j in ent}

    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse. Temel maske buyuk.py ile "
        f"{'AYNI' if np.array_equal(m0, mk) else 'FARKLI (uyari: ' + str(int((m0 != mk).sum())) + ' hucre)'}; "
        f"temel sinyal {len(sig0)}.")
    out(f"Yarilar: Y1 {ds[0]:%d.%m.%Y} - {ds[mid]:%d.%m.%Y}, Y2 {ds[mid]:%d.%m.%Y} - {ds[-1]:%d.%m.%Y}. "
        f"Kapi D (genislik<%40) kapali gun orani %{kapali[start:].mean() * 100:.0f}.")

    # ---------------- Bolum 1 ----------------
    out()
    out("=== Bolum 1: sart gevsetme (portfoy yillik %, Calmar = yillik/|maks dusus|) ===")
    out(BASLIK)
    temel = None
    ent_base_set = None
    HAV = {}
    for ad, p in VARYANT:
        ent, nsig = ent_ve_sig(p)
        W = agirlik(ent, kapali)
        M = degerlendir(C, Cf, ent, W, key_hacim, start, ds, mid)
        res = tek(Cf, ent)
        HAV[ad] = (ent, res, M)
        s = satir(ad, M)
        if temel is None:
            temel = M
            ent_base_set = {(i, j) for t, i, j in ent}
            out(s + "  (kiyas)")
            out(f"  {'':<36}sinyal {nsig}, teyitli giris {len(ent)}; tek tek: {tek_ozet(res)}")
            continue
        t0 = temel[ANA]
        m = M[ANA]
        gec = sum(M[a]["calmar"] > temel[a]["calmar"] for a in AYAR)
        ok = (gec >= 4 and m["dd"] >= t0["dd"] - 3 and m["y1"] >= t0["y1"] - 15 and m["y2"] >= t0["y2"] - 15)
        out(s + ("  GEVSEK IYI" if ok else "  -"))
        yeni = {k for k in res if k not in ent_base_set}
        out(f"  {'':<36}sinyal {nsig}, teyitli giris {len(ent)}; tek tek: {tek_ozet(res)}")
        out(f"  {'':<36}YENI eklenenler ({len(yeni)}): {tek_ozet(res, yeni)}; temelden iyi Calmar {gec}/5 ayar")

    # ---------------- Bolum 2 ----------------
    for hv in SECIM_HAVUZ:
        ent, res, Mhv = HAV[hv]
        out()
        out(f"=== Bolum 2: secim, havuz = {hv} ===")
        P = yuzdelik(feats, ent)
        rows = []
        for ad, pr in P.items():
            d1, d2 = fark(pr, res, sinir, 1), fark(pr, res, sinir, 2)
            rows.append((ad, d1, d2))
        rows.sort(key=lambda r: -abs(r[1]) if np.isfinite(r[1]) else 0)
        out("  Ozellik yuzdeligi ust yari - alt yari: 1,5x'e ulasma orani farki (puan); Y1'de olculur, Y2'de sinanir")
        for ad, d1, d2 in rows:
            isaret = ("TUTARLI" if np.isfinite(d1) and np.isfinite(d2) and np.sign(d1) == np.sign(d2)
                      and min(abs(d1), abs(d2)) >= 3 else "")
            out(f"    {ad:<26} Y1 {f1(d1, 0):>5}  Y2 {f1(d2, 0):>5}  {isaret}")
        sec = [(ad, float(np.sign(d1))) for ad, d1, d2 in rows if np.isfinite(d1) and abs(d1) >= 5][:4]
        if not sec:
            out("  Y1'de |fark|>=5 puan olan ozellik yok -> secim denenmedi")
            continue
        out("  Secilen (sadece Y1'den): " + ", ".join(f"{ad} ({'yuksek' if s > 0 else 'dusuk'})" for ad, s in sec))
        score = {}
        for t, i, j in ent:
            v = [s * (P[ad][(i, j)] - 0.5) * 2 for ad, s in sec if (i, j) in P[ad]]
            score[(i, j)] = float(np.mean(v)) if v else 0.0
        keyc = np.full((T, N), np.nan)
        for (i, j), v in score.items():
            keyc[i, j] = v
        W = agirlik(ent, kapali)
        out(BASLIK)
        Ma = degerlendir(C, Cf, ent, W, key_hacim, start, ds, mid)
        out(satir("oncelik: islem hacmi (sitedeki)", Ma) + "  (kiyas)")
        Mb = degerlendir(C, Cf, ent, W, keyc, start, ds, mid)
        Rr = {a: [] for a in AYAR}
        for s in range(ALT):
            kr = np.random.default_rng(900 + s).random((T, N))
            for a in AYAR:
                Rr[a].append(KS.olc(C, Cf, ent, W, kr, start, ds, mid, a[0], a[1]))
        say = [int((Mb[a]["calmar"] > np.array([x["calmar"] for x in Rr[a]])).sum()) for a in AYAR]
        gec = sum(Mb[a]["calmar"] > Ma[a]["calmar"] for a in AYAR)
        ok = (Mb[ANA]["y2"] >= Ma[ANA]["y2"] and gec >= 4 and sum(x >= 18 for x in say) >= 4)
        out(satir("oncelik: birlesik puan", Mb) + ("  ONCELIK IYI" if ok else "  -"))
        out(f"  {'':<36}islem hacminden iyi Calmar {gec}/5; rastgele onceligi geçtiği " + " ".join(f"{x}/{ALT}" for x in say))
        out(ort_satir("oncelik: rastgele (20 ort)", Rr))
        # eleme %30
        esik = np.quantile(list(score.values()), 0.30)
        el = {k for k, v in score.items() if v <= esik}
        W2 = {k: (0.0 if (k in el or w == 0.0) else 1.0) for k, w in W.items()}
        Md = degerlendir(C, Cf, ent, W2, key_hacim, start, ds, mid)
        Re = {a: [] for a in AYAR}
        keys = [(i, j) for t, i, j in ent]
        for s in range(ALT):
            rng = np.random.default_rng(700 + s)
            sel = set(rng.choice(len(keys), len(el), replace=False).tolist())
            W3 = {k: (0.0 if (x in sel or W[k] == 0.0) else 1.0) for x, k in enumerate(keys)}
            for a in AYAR:
                Re[a].append(KS.olc(C, Cf, ent, W3, key_hacim, start, ds, mid, a[0], a[1]))
        say2 = [int((Md[a]["calmar"] > np.array([x["calmar"] for x in Re[a]])).sum()) for a in AYAR]
        gec2 = sum(Md[a]["calmar"] > Ma[a]["calmar"] for a in AYAR)
        ok2 = (Md[ANA]["y2"] >= Ma[ANA]["y2"] and gec2 >= 4 and sum(x >= 18 for x in say2) >= 4)
        out(satir("eleme %30: birlesik puan", Md) + ("  ELEME IYI" if ok2 else "  -"))
        out(f"  {'':<36}islem hacminden iyi Calmar {gec2}/5; rastgele elemeyi geçtiği " + " ".join(f"{x}/{ALT}" for x in say2)
            + f"; elenen giris {len(el)}/{len(ent)}")
        out(ort_satir("eleme %30: rastgele (20 ort)", Re))

    # ---------------- Bolum 3 ----------------
    out()
    out("=== Bolum 3: kapi esigi (genislik < esik iken yeni alim yok) ===")
    out(BASLIK)
    for hv in ("TEMEL (BH, sitedeki)", "G1: %50 + kur 0,85 + yakin %85"):
        ent = HAV[hv][0]
        for esik, ad in ((0.40, "%40 (sitedeki)"), (0.30, "%30"), (0.20, "%20"), (None, "kapisiz")):
            kap = kapali_ac(esik)
            M = degerlendir(C, Cf, ent, agirlik(ent, kap), key_hacim, start, ds, mid)
            out(satir(f"{hv[:2]} kapi {ad}", M) + f"  kapali gun %{kap[start:].mean() * 100:.0f}")

    out()
    out(f"Bugunku genislik: %{gen[-1] * 100:.0f} (kapi {'KAPALI' if kapali[-1] else 'acik'}).")
    out("Not: hisse listesi bugunun listesi (hayatta kalma yanliligi); gevsetme + secim cok sayida deneme icerir, "
        "sonuclar tek basina kanit degil, canli karne ile sinanmali.")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(close, volume)
    with open("kuyruk_gevset_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
