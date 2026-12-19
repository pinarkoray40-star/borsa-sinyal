"""
kuyruk_guc120.py - Guc 120g / dayaniklilik 120g izini portfoyde sinama. Hicbir dosyayi degistirmez, siteye dokunmaz;
sadece rapor yazar (Actions logu + kuyruk_guc120_rapor.txt).

Neden: kuyruk_ek.py'de (kapisiz havuz ve Kuyruk 3 havuzu) giris gunu 120 gunluk guc ve dayaniklilik yuzdeliginin ust yarisi,
alt yarisina gore 2x / 3x'e ulasma oraninda ~+18..+23 puan fark verdi (etiket karistirma esigini gecti), ama etki
ikinci yarida (Y1 ~0). Bu portfoyde de ise yariyor mu?

Havuz: BH (sitedeki sartlar, teyit %0, stop %25, 252 gun, 1,5x ek alim, %0,8 maliyet; kuyruk_guc.py ile ayni).
Kapi: genislik %40 (Kuyruk 2) ve kapisiz (Kuyruk 3). Pencereler: tum donem ve 25.03.2024 sonrasi.
Yuzdelik = giris gunu hisselerin yuzde kacindan yuksek. ORT = guc 120g ve dayaniklilik 120g yuzdeliklerinin ortalamasi.

GRUP A (kiyas: temel BH, oncelik islem hacmi):
  G120 / D120 / ORT filtre >=%50 ve >=%70 (altindaki girisler alinmaz)
  ORT boyut 0,5+yuzdelik (pozisyon carpani 0,5..1,5)
GRUP B (kiyas: Kuyruk 3 = guc 60g >=%70 filtresi; yeni filtre ustune eklenir):
  K3 + G120 >=%50, K3 + D120 >=%50, K3 + ORT >=%50, K3 + ORT >=%70

Her varyant icin 20 rastgele kontrol (ayni sayida girisi rastgele elemek / ayni carpanlari rastgele dagitmak).
GUC120 IYI = Calmar kiyastan en az 4/5 ayarda iyi, rastgele kontrolu en az 4/5 ayarda >=18/20 gecmek,
Y1 ve Y2 yilligi kiyastan en fazla 15 puan dusuk degil.
Not: ozellikler ayni veride bulundu (hafif bakis yanliligi); cok sayida varyant denendi, sonuc tek basina kanit degil.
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
F60 = "güç 60g"
F_G120 = "güç 120g"
F_D120 = "dayanıklılık 120g"
F_HACIM = "işlem hacmi (TL)"
OOS_BAS = "2024-03-25"
K3 = "K3 (G60 >=%70) kiyas"


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def run(close, volume):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    T, N = C.shape
    dates = close.index
    ob = GV.Onbellek(close, volume)
    feats = {ad: K for ad, K in KG.ozellikler(close, volume).items() if hasattr(K, "shape") and K.shape == (T, N)}
    for ad in (F60, F_G120, F_D120, F_HACIM):
        if ad not in feats:
            out(f"Ozellik yok: {ad}. Mevcut: {sorted(feats)}")
            return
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

    ent = KY.girisler(C, sig0, 0)
    pr = {}
    for kisa, ad in (("G60", F60), ("G120", F_G120), ("D120", F_D120)):
        P = GV.yuzdelik({ad: feats[ad]}, ent)[ad]
        pr[kisa] = {(i, j): P.get((i, j), np.nan) for t, i, j in ent}
    ort = {}
    for t, i, j in ent:
        a, b = pr["G120"][(i, j)], pr["D120"][(i, j)]
        v = [x for x in (a, b) if np.isfinite(x)]
        ort[(i, j)] = float(sum(v) / len(v)) if v else np.nan
    pr["ORT"] = ort
    n_pr = {k: sum(1 for v in d.values() if np.isfinite(v)) for k, d in pr.items()}
    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse. BH teyitli giris {len(ent)}, puanli: "
        + ", ".join(f"{k} {v}" for k, v in n_pr.items()) + f". Bugunku genislik %{gen[-1] * 100:.0f}.")

    def fil(kisa, esik):
        def f(k):
            p = pr[kisa][k]
            return 1.0 if (not np.isfinite(p) or p >= esik) else 0.0
        return f

    def boy(kisa):
        def f(k):
            p = pr[kisa][k]
            return 1.0 if not np.isfinite(p) else 0.5 + float(p)
        return f

    def carp(*fns):
        def f(k):
            r = 1.0
            for g in fns:
                r *= g(k)
            return r
        return f

    # (ad, kiyas adi, agirlik fonksiyonu, tur: f = filtre, b = boyut)
    VARS = [
        ("temel (oncelik islem hacmi)", None, lambda k: 1.0, "f"),
        ("G120 >=%50", "temel (oncelik islem hacmi)", fil("G120", 0.5), "f"),
        ("G120 >=%70", "temel (oncelik islem hacmi)", fil("G120", 0.7), "f"),
        ("D120 >=%50", "temel (oncelik islem hacmi)", fil("D120", 0.5), "f"),
        ("D120 >=%70", "temel (oncelik islem hacmi)", fil("D120", 0.7), "f"),
        ("ORT >=%50", "temel (oncelik islem hacmi)", fil("ORT", 0.5), "f"),
        ("ORT >=%70", "temel (oncelik islem hacmi)", fil("ORT", 0.7), "f"),
        ("ORT boyut 0,5+yuzdelik", "temel (oncelik islem hacmi)", boy("ORT"), "b"),
        (K3, None, fil("G60", 0.7), "f"),
        ("K3 + G120 >=%50", K3, carp(fil("G60", 0.7), fil("G120", 0.5)), "f"),
        ("K3 + D120 >=%50", K3, carp(fil("G60", 0.7), fil("D120", 0.5)), "f"),
        ("K3 + ORT >=%50", K3, carp(fil("G60", 0.7), fil("ORT", 0.5)), "f"),
        ("K3 + ORT >=%70", K3, carp(fil("G60", 0.7), fil("ORT", 0.7)), "f"),
    ]

    def agirlik(kap, fn):
        W = {}
        for t, i, j in ent:
            W[(i, j)] = 0.0 if kap[t] else float(fn((i, j)))
        return W

    def kontrol(Wb, Wm, tur, s):
        rng = np.random.default_rng(2000 + s)
        aktif = [k for k, v in Wb.items() if v > 0]
        W2 = dict(Wb)
        if tur == "f":
            n_el = sum(1 for k in aktif if Wm[k] == 0.0)
            if n_el:
                for x in rng.choice(len(aktif), n_el, replace=False):
                    W2[aktif[int(x)]] = 0.0
        else:
            vals = np.array([Wm[k] for k in aktif])
            rng.shuffle(vals)
            for k, v in zip(aktif, vals):
                W2[k] = float(v)
        return W2

    yillik = {}
    for wad, s in (("TUM DONEM", start0), ("SON DONEM (25.03.2024-)", s_oos)):
        ds = dates[s:]
        mid = len(ds) // 2
        for kad, kap in (("kapi %40 (Kuyruk 2)", kap40), ("kapisiz (Kuyruk 3)", kapisiz)):
            out()
            out(f"=== {wad} ({ds[0]:%d.%m.%Y} - {ds[-1]:%d.%m.%Y}), {kad} ===")
            out(GV.BASLIK)
            Ms, Ws = {}, {}
            for ad, kiyas, fn, tur in VARS:
                Wm = agirlik(kap, fn)
                M = GV.degerlendir(C, Cf, ent, Wm, key_hacim, s, ds, mid)
                Ms[ad], Ws[ad] = M, Wm
                satir = GV.satir(ad, M)
                if wad == "TUM DONEM":
                    yillik[f"{kad[:7]} {ad}"] = M[ANA]["yearly"]
                if kiyas is None:
                    out(satir + "  (kiyas)")
                    continue
                Mb, Wb = Ms[kiyas], Ws[kiyas]
                R = {a: [] for a in AYAR}
                for sd in range(ALT):
                    W2 = kontrol(Wb, Wm, tur, sd)
                    for a in AYAR:
                        R[a].append(KS.olc(C, Cf, ent, W2, key_hacim, s, ds, mid, a[0], a[1]))
                say = [int((M[a]["calmar"] > np.array([x["calmar"] for x in R[a]])).sum()) for a in AYAR]
                gec = sum(M[a]["calmar"] > Mb[a]["calmar"] for a in AYAR)
                t0, m = Mb[ANA], M[ANA]
                ok = (gec >= 4 and sum(x >= 18 for x in say) >= 4 and m["y1"] >= t0["y1"] - 15 and m["y2"] >= t0["y2"] - 15)
                out(satir + ("  GUC120 IYI" if ok else "  -"))
                aktif = [k for k, v in Wb.items() if v > 0]
                n_el = sum(1 for k in aktif if Wm[k] == 0.0)
                out(f"  {'':<36}kiyastan iyi Calmar {gec}/5 (kiyas: {kiyas}); rastgele kontrolu gecti "
                    + " ".join(f"{x}/{ALT}" for x in say)
                    + (f"; elenen {n_el}/{len(aktif)}" if tur == "f" else ""))

    out()
    out("=== Yil yil % (K=20, tum donem) ===")
    ys = sorted({y for d in yillik.values() for y in d})
    out(f"  {'':<52}" + "".join(f"{y:>7}" for y in ys))
    for ad, d in yillik.items():
        out(f"  {ad:<52}" + "".join(f"{f1(d.get(y, np.nan), 0):>7}" for y in ys))
    out()
    out("Not: hisse listesi bugunun listesi (hayatta kalma yanliligi); ozellikler ayni veride bulundu (hafif bakis yanliligi); "
        "cok sayida varyant denendi, sonuc tek basina kanit degil, canli karne ile sinanmali.")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(close, volume)
    with open("kuyruk_guc120_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
