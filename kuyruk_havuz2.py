"""
kuyruk_havuz2.py - Kuyruk 3 (kapisiz sekme) icin karar testi + yukselenlerin ayri incelenmesi.
Hicbir dosyayi degistirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kuyruk_havuz2_rapor.txt).

Bolum 1 - Yan yana 12 varyant, iki pencerede (tum donem = sitedeki test donemi, ve 25.03.2024 sonrasi):
  havuz  : BH (sitedeki sartlar) | G1 (hafif gevsek) | G3 (en genis)
  oncelik: islem hacmi (sitedeki) | ONSEL (islem hacmi yuksek + fiyat dusuk + guc 60g yuksek, sabit kural)
  kapi   : genislik %40 (sitedeki Kuyruk 2) | kapisiz (Kuyruk 3 plani)
  Hepsi: teyit %0, stop %25, 252 gun, 1,5x'te ek alim, maliyet %0,8 (kuyruk_saglamlik.py ile ayni).
  ONSEL satirlari ayni havuz/kapi icin 20 rastgele onceligin ortalamasiyla ve Calmar'da gecilen sayiyla
  kiyaslanir. Ayrica yil yil K=20 tablosu ve her pencerede en yuksek Calmar'li 3 varyant.
Bolum 2 - Yukselenleri incele (BH ve G3 girisleri; yukselen = giristen sonra izleyen stopla %50 / %100 gorenler):
  ONSEL desil tablosu (1,5x ve 2x orani, Y1/Y2), ozelliklerin yukselen-diger yuzdelik farki (Y1/Y2),
  en iyi 15 yukselen, yil yil oranlar, giris gunu piyasa genisligine gore oranlar.
ONSEL ozellikleri ayni veride bulundu (hafif bakis yanliligi); sonuclar canli karne ile sinanmali.
"""
import warnings

import numpy as np

import buyuk as BY
import kuyruk_gelistir as KG
import kuyruk_gevset as GV
import kuyruk_saglamlik as KS
import kuyruk_teknik as KT
import kuyruk_teyit as KY

warnings.filterwarnings("ignore")

LINES = []
AYAR = KS.AYAR
ANA = KS.ANA
ALT = 20
f1 = KT.f1
OOS_BAS = "2024-03-25"
HAVUZ = [
    ("BH", dict()),
    ("G1", dict(q=0.5, kur=0.85, yak=0.85)),
    ("G3", dict(q=0.4, n=10, kur=None, yak=0.75)),
]
F_HACIM, F_FIYAT, F_GUC = "işlem hacmi (TL)", "fiyat seviyesi", "güç 60g"


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def tek2(Cf, ent, sl=0.25, hold=252):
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
        mx = path[:k + 1].max() / p0 - 1
        res[(i, j)] = dict(t=t, r15=bool(mx >= 0.5), r2=bool(mx >= 1.0),
                           ret=float((path[k] / p0 - 1) * 100), done=bitti)
    return res


def onsel_skor(P, ent):
    ih, ifi, ig = P.get(F_HACIM, {}), P.get(F_FIYAT, {}), P.get(F_GUC, {})
    sk = {}
    for t, i, j in ent:
        k = (i, j)
        if k in ih and k in ifi and k in ig:
            sk[k] = (ih[k] - ifi[k] + ig[k]) / 3.0
    return sk


def run(close, volume):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    T, N = C.shape
    dates = close.index
    cols = [str(c).replace(".IS", "") for c in close.columns]
    ob = GV.Onbellek(close, volume)
    feats_all = KG.ozellikler(close, volume)
    feats = {ad: K for ad, K in feats_all.items() if hasattr(K, "shape") and K.shape == (T, N)}
    key_hacim = feats[F_HACIM]
    m0 = ob.maske(**GV.TEMEL_P)
    ei, ej = BY.sinyaller(m0, BY.PARAM["cooldown"])
    sig0 = sorted(zip((int(i) for i in ei), (int(j) for j in ej)))
    start0 = sig0[0][0] + KG.DELAY
    s_oos = int(dates.searchsorted(np.datetime64(OOS_BAS)))
    ma50c = close.rolling(50, min_periods=40).mean()
    gen = (((close > ma50c) & ma50c.notna()).sum(axis=1) / ma50c.notna().sum(axis=1).replace(0, np.nan)).to_numpy()
    kap40 = np.isfinite(gen) & (gen < 0.40)
    kapisiz = np.zeros(T, dtype=bool)

    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse. Pencereler: tum donem {dates[start0]:%d.%m.%Y}-, "
        f"son donem {dates[s_oos]:%d.%m.%Y}-.")
    out(f"Bugunku genislik %{gen[-1] * 100:.0f} (kapi %40 {'KAPALI' if kap40[-1] else 'acik'}).")

    havuz = {}
    for ad, p in HAVUZ:
        pp = dict(GV.TEMEL_P)
        pp.update(p)
        msk = ob.maske(**pp)
        a, b = BY.sinyaller(msk, BY.PARAM["cooldown"])
        sg = sorted(zip((int(i) for i in a), (int(j) for j in b)))
        ent = KY.girisler(C, sg, 0)
        P = GV.yuzdelik(feats, ent)
        sk = onsel_skor(P, ent)
        keyo = np.full((T, N), np.nan)
        for (i, j), v in sk.items():
            keyo[i, j] = v
        havuz[ad] = dict(ent=ent, P=P, sk=sk, keyo=keyo, res=tek2(Cf, ent))
        out(f"  havuz {ad}: sinyal {len(sg)}, teyitli giris {len(ent)}, ONSEL puanli {len(sk)}")

    # ---------------- Bolum 1 ----------------
    yillik = {}
    for wad, s in (("TUM DONEM", start0), ("SON DONEM (25.03.2024-)", s_oos)):
        ds = dates[s:]
        mid = len(ds) // 2
        out()
        out(f"=== Bolum 1: {wad} ({ds[0]:%d.%m.%Y} - {ds[-1]:%d.%m.%Y}) ===")
        out(GV.BASLIK)
        sirala = []
        for hv, _ in HAVUZ:
            ent = havuz[hv]["ent"]
            for kad, kap in (("kapi40", kap40), ("kapisiz", kapisiz)):
                W = {(i, j): (0.0 if kap[t] else 1.0) for t, i, j in ent}
                Mh = GV.degerlendir(C, Cf, ent, W, key_hacim, s, ds, mid)
                ad1 = f"{hv} hacim {kad}" + (" (SITEDEKI)" if (hv == "BH" and kad == "kapi40") else "")
                out(GV.satir(ad1, Mh))
                Mo = GV.degerlendir(C, Cf, ent, W, havuz[hv]["keyo"], s, ds, mid)
                Rr = {a: [] for a in AYAR}
                for sd in range(ALT):
                    kk = np.random.default_rng(1700 + sd).random((T, N))
                    for a in AYAR:
                        Rr[a].append(KS.olc(C, Cf, ent, W, kk, s, ds, mid, a[0], a[1]))
                say = [int((Mo[a]["calmar"] > np.array([x["calmar"] for x in Rr[a]])).sum()) for a in AYAR]
                ad2 = f"{hv} ONSEL {kad}"
                out(GV.satir(ad2, Mo))
                out(f"  {'':<36}rastgele onceligi gecti " + " ".join(f"{x}/{ALT}" for x in say)
                    + f"; hacimden iyi Calmar {sum(Mo[a]['calmar'] > Mh[a]['calmar'] for a in AYAR)}/5")
                sirala.append((Mh[ANA]["calmar"], ad1, Mh))
                sirala.append((Mo[ANA]["calmar"], ad2, Mo))
                if wad == "TUM DONEM":
                    yillik[ad1] = Mh[ANA]["yearly"]
                    yillik[ad2] = Mo[ANA]["yearly"]
        sirala.sort(key=lambda x: -x[0] if np.isfinite(x[0]) else 0)
        out("  En yuksek Calmar (K20): " + " | ".join(
            f"{ad} {c:.2f} (yillik {f1(M[ANA]['cagr'], 0)}, dus {f1(M[ANA]['dd'], 0)})" for c, ad, M in sirala[:3]))

    out()
    out("=== Yil yil % (K=20, tum donem) ===")
    ys = sorted({y for d in yillik.values() for y in d})
    out(f"  {'':<36}" + "".join(f"{y:>7}" for y in ys))
    for ad, d in yillik.items():
        out(f"  {ad:<36}" + "".join(f"{f1(d.get(y, np.nan), 0):>7}" for y in ys))

    # ---------------- Bolum 2 ----------------
    sinir = start0 + (len(dates[start0:]) // 2)
    for hv in ("BH", "G3"):
        H = havuz[hv]
        res, P, sk = H["res"], H["P"], H["sk"]
        done = {k: v for k, v in res.items() if v["done"]}
        out()
        out(f"=== Bolum 2: yukselenleri incele, havuz {hv} (sonuclanan {len(done)}; yukselen = izleyen stopla %50 / %100 gorenler) ===")
        tum15 = np.mean([v["r15"] for v in done.values()]) * 100
        tum2 = np.mean([v["r2"] for v in done.values()]) * 100
        out(f"  Genel: 1,5x %{tum15:.0f}, 2x %{tum2:.0f}, ort getiri {np.mean([v['ret'] for v in done.values()]):+.0f}, "
            f"med {np.median([v['ret'] for v in done.values()]):+.0f}")

        # (a) ONSEL desil tablosu
        ks = [k for k in done if k in sk]
        if len(ks) >= 100:
            sc = np.array([sk[k] for k in ks])
            edges = np.quantile(sc, np.linspace(0, 1, 11))
            dec = np.clip(np.searchsorted(edges, sc, side="right") - 1, 0, 9)
            out("  (a) ONSEL desili (0 = en dusuk puan .. 9 = en yuksek): n, 1,5x % (Y1/Y2), 2x %, ort, med")
            oran = []
            for d in range(10):
                idx = [ks[x] for x in np.flatnonzero(dec == d)]
                v = [done[k] for k in idx]
                if not v:
                    continue
                y1 = [x for x in v if x["t"] < sinir]
                y2 = [x for x in v if x["t"] >= sinir]
                r1 = np.mean([x["r15"] for x in y1]) * 100 if y1 else np.nan
                r2_ = np.mean([x["r15"] for x in y2]) * 100 if y2 else np.nan
                oran.append(np.mean([x["r15"] for x in v]) * 100)
                out(f"      desil {d}: n {len(v):>4}  1,5x %{oran[-1]:>3.0f} ({f1(r1, 0)}/{f1(r2_, 0)})  "
                    f"2x %{np.mean([x['r2'] for x in v]) * 100:>3.0f}  ort {np.mean([x['ret'] for x in v]):>+5.0f}  "
                    f"med {np.median([x['ret'] for x in v]):>+4.0f}")
            if len(oran) >= 5:
                out(f"      desil sirasiyla 1,5x orani korelasyonu: {np.corrcoef(np.arange(len(oran)), oran)[0, 1]:+.2f}")

        # (b) ozellik profili
        out("  (b) Yukselen (2x) - digerleri: ozellik yuzdeligi farki (puan); Y1 / Y2; TUTARLI = ayni yon ve her ikisi >= 3")
        satirlar = []
        for ad, pr in P.items():
            d1 = [[], []]
            d2 = [[], []]
            for k, v in done.items():
                if k not in pr:
                    continue
                (d1 if v["t"] < sinir else d2)[0 if v["r2"] else 1].append(pr[k])
            if min(len(d1[0]), len(d1[1]), len(d2[0]), len(d2[1])) < 15:
                continue
            f_1 = (np.mean(d1[0]) - np.mean(d1[1])) * 100
            f_2 = (np.mean(d2[0]) - np.mean(d2[1])) * 100
            satirlar.append((ad, f_1, f_2))
        satirlar.sort(key=lambda x: -abs(x[1] + x[2]))
        for ad, f_1, f_2 in satirlar:
            tut = "TUTARLI" if np.sign(f_1) == np.sign(f_2) and min(abs(f_1), abs(f_2)) >= 3 else ""
            out(f"      {ad:<26} Y1 {f_1:>+5.0f}  Y2 {f_2:>+5.0f}  {tut}")

        # (c) en iyi 15 yukselen
        out("  (c) En cok yukselen 15 giris: hisse, giris tarihi, getiri %, yuzdelik (islem hacmi / fiyat / guc 60g)")
        for k, v in sorted(done.items(), key=lambda kv: -kv[1]["ret"])[:15]:
            i, j = k
            ph, pf, pg = P.get(F_HACIM, {}).get(k), P.get(F_FIYAT, {}).get(k), P.get(F_GUC, {}).get(k)
            f = lambda x: "  - " if x is None else f"{x * 100:>3.0f} "
            out(f"      {cols[j]:<8} {dates[v['t']]:%d.%m.%Y}  {v['ret']:>+6.0f}   {f(ph)}{f(pf)}{f(pg)}")

        # (d) yil yil
        out("  (d) Giris yili: n, 1,5x %, 2x %, ort, med")
        for y in sorted({dates[v["t"]].year for v in done.values()}):
            v = [x for x in done.values() if dates[x["t"]].year == y]
            out(f"      {y}: n {len(v):>4}  1,5x %{np.mean([x['r15'] for x in v]) * 100:>3.0f}  "
                f"2x %{np.mean([x['r2'] for x in v]) * 100:>3.0f}  ort {np.mean([x['ret'] for x in v]):>+5.0f}  "
                f"med {np.median([x['ret'] for x in v]):>+4.0f}")

        # (e) giris gunu piyasa genisligi
        out("  (e) Giris gunu piyasa genisligi (50g ortalama ustu hisse orani): n, 1,5x %, 2x %, ort, med")
        for ad, lo, hi in (("<%20", 0, 0.2), ("%20-40", 0.2, 0.4), ("%40-60", 0.4, 0.6), (">=%60", 0.6, 1.01)):
            v = [x for x in done.values() if np.isfinite(gen[x["t"]]) and lo <= gen[x["t"]] < hi]
            if len(v) < 10:
                out(f"      {ad:<8}: n {len(v)}")
                continue
            out(f"      {ad:<8}: n {len(v):>4}  1,5x %{np.mean([x['r15'] for x in v]) * 100:>3.0f}  "
                f"2x %{np.mean([x['r2'] for x in v]) * 100:>3.0f}  ort {np.mean([x['ret'] for x in v]):>+5.0f}  "
                f"med {np.median([x['ret'] for x in v]):>+4.0f}")

    out()
    out("Not: hisse listesi bugunun listesi (hayatta kalma yanliligi); ONSEL ozellikleri ayni veride bulundu (hafif "
        "bakis yanliligi); cok sayida deneme icerir, sonuc tek basina kanit degil, canli karne ile sinanmali.")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(close, volume)
    with open("kuyruk_havuz2_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
