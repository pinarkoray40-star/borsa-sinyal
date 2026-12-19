"""
kuyruk_g120_esik.py - Guc 120g filtresinin esik saglamlik testi. Hicbir dosyayi degistirmez, siteye dokunmaz;
sadece rapor yazar (Actions logu + kuyruk_g120_esik_rapor.txt).

Neden: kuyruk_guc120.py'de kapi %40 + G120 >=%70 filtresi iki pencerede de Calmar'i yukseltti (tum donem 6,69 -> 7,28;
son donem 6,67 -> 7,59), ama rastgele kontrolu tum donemde sadece 3/5 ayarda gecti ve kazanc 2025'e dayaniyordu.
Bu test: esik %50/%60/%70/%80/%90 degisince sonuc korunuyor mu? Fikir gercekse komsu esikler de benzer sonuc verir.

Havuz: BH (sitedeki sartlar, teyit %0, stop %25, 252 gun, 1,5x ek alim, %0,8 maliyet; kuyruk_guc120.py ile ayni).
Kapi: %40 (Kuyruk 2) ve kapisiz (Kuyruk 3). Pencereler: tum donem ve 25.03.2024 sonrasi.
GRUP A (kiyas: temel BH, oncelik islem hacmi): G120 >= esik.
GRUP B (kiyas: Kuyruk 3 = guc 60g >=%70): K3 + G120 >= esik (esik %50..%80).
Her varyant icin 20 rastgele kontrol (ayni sayida girisi rastgele elemek).
OK = Calmar kiyastan en az 4/5 ayarda iyi, rastgele kontrolu en az 4/5 ayarda >=18/20 gecmek,
Y1 ve Y2 yilligi kiyastan en fazla 15 puan dusuk degil.
SAGLAM ESIK = hem tum donemde hem son donemde OK. FIKIR SAGLAM = komsu uc esik (%60, %70, %80) SAGLAM.
Ek olarak yil yil K20 (tum donem) ve Calmar'in kiyastan iyi oldugu ayar sayisi (gevsek olcut) verilir.
Not: ozellik ayni veride bulundu (hafif bakis yanliligi); cok sayida varyant denendi, sonuc tek basina kanit degil.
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
F_HACIM = "işlem hacmi (TL)"
OOS_BAS = "2024-03-25"
TEMEL = "temel (oncelik islem hacmi)"
K3 = "K3 (G60 >=%70) kiyas"
ESIKLER_A = (0.5, 0.6, 0.7, 0.8, 0.9)
ESIKLER_B = (0.5, 0.6, 0.7, 0.8)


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
    for ad in (F60, F_G120, F_HACIM):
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
    for kisa, ad in (("G60", F60), ("G120", F_G120)):
        P = GV.yuzdelik({ad: feats[ad]}, ent)[ad]
        pr[kisa] = {(i, j): P.get((i, j), np.nan) for t, i, j in ent}
    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse. BH teyitli giris {len(ent)}, puanli: "
        f"G60 {sum(1 for v in pr['G60'].values() if np.isfinite(v))}, G120 {sum(1 for v in pr['G120'].values() if np.isfinite(v))}. "
        f"Bugunku genislik %{gen[-1] * 100:.0f}.")

    def fil(kisa, esik):
        def f(k):
            p = pr[kisa][k]
            return 1.0 if (not np.isfinite(p) or p >= esik) else 0.0
        return f

    def carp(*fns):
        def f(k):
            r = 1.0
            for g in fns:
                r *= g(k)
            return r
        return f

    VARS = [(TEMEL, None, lambda k: 1.0, None, "A")]
    for e in ESIKLER_A:
        VARS.append((f"G120 >=%{int(round(e * 100))}", TEMEL, fil("G120", e), e, "A"))
    VARS.append((K3, None, fil("G60", 0.7), None, "B"))
    for e in ESIKLER_B:
        VARS.append((f"K3 + G120 >=%{int(round(e * 100))}", K3, carp(fil("G60", 0.7), fil("G120", e)), e, "B"))

    def agirlik(kap, fn):
        W = {}
        for t, i, j in ent:
            W[(i, j)] = 0.0 if kap[t] else float(fn((i, j)))
        return W

    def kontrol(Wb, Wm, s):
        rng = np.random.default_rng(2000 + s)
        aktif = [k for k, v in Wb.items() if v > 0]
        W2 = dict(Wb)
        n_el = sum(1 for k in aktif if Wm[k] == 0.0)
        if n_el:
            for x in rng.choice(len(aktif), n_el, replace=False):
                W2[aktif[int(x)]] = 0.0
        return W2

    RES = {}
    yillik = {}
    for wad, s in (("TUM DONEM", start0), ("SON DONEM", s_oos)):
        ds = dates[s:]
        mid = len(ds) // 2
        for kad, kap in (("kapi %40", kap40), ("kapisiz", kapisiz)):
            out()
            out(f"=== {wad} ({ds[0]:%d.%m.%Y} - {ds[-1]:%d.%m.%Y}), {kad} ===")
            out(GV.BASLIK)
            Ms, Ws = {}, {}
            for ad, kiyas, fn, e, grup in VARS:
                Wm = agirlik(kap, fn)
                M = GV.degerlendir(C, Cf, ent, Wm, key_hacim, s, ds, mid)
                Ms[ad], Ws[ad] = M, Wm
                satir = GV.satir(ad, M)
                if wad == "TUM DONEM":
                    yillik[f"{kad} {ad}"] = M[ANA]["yearly"]
                if kiyas is None:
                    out(satir + "  (kiyas)")
                    continue
                Mb, Wb = Ms[kiyas], Ws[kiyas]
                R = {a: [] for a in AYAR}
                for sd in range(ALT):
                    W2 = kontrol(Wb, Wm, sd)
                    for a in AYAR:
                        R[a].append(KS.olc(C, Cf, ent, W2, key_hacim, s, ds, mid, a[0], a[1]))
                say = [int((M[a]["calmar"] > np.array([x["calmar"] for x in R[a]])).sum()) for a in AYAR]
                gec = sum(M[a]["calmar"] > Mb[a]["calmar"] for a in AYAR)
                t0, m = Mb[ANA], M[ANA]
                ok = (gec >= 4 and sum(x >= 18 for x in say) >= 4 and m["y1"] >= t0["y1"] - 15 and m["y2"] >= t0["y2"] - 15)
                out(satir + ("  OK" if ok else "  -"))
                aktif = [k for k, v in Wb.items() if v > 0]
                n_el = sum(1 for k in aktif if Wm[k] == 0.0)
                out(f"  {'':<36}kiyastan iyi Calmar {gec}/5; rastgele kontrolu gecti "
                    + " ".join(f"{x}/{ALT}" for x in say) + f"; elenen {n_el}/{len(aktif)}")
                RES[(kad, grup, e, wad)] = (ok, int(gec), int(sum(x >= 18 for x in say)), float(m["calmar"]), float(t0["calmar"]))

    out()
    out("=== Yil yil % (K=20, tum donem) ===")
    ys = sorted({y for d in yillik.values() for y in d})
    out(f"  {'':<40}" + "".join(f"{y:>7}" for y in ys))
    for ad, d in yillik.items():
        out(f"  {ad:<40}" + "".join(f"{f1(d.get(y, np.nan), 0):>7}" for y in ys))

    out()
    out("=== OZET: esik saglamligi (tum donem | son donem; Calmar iyi ayar sayisi/5, rastgele >=18/20 ayar sayisi/5, Calmar kiyas->yeni) ===")
    for kad in ("kapi %40", "kapisiz"):
        for grup, esikler, ad_g in (("A", ESIKLER_A, "temel + G120"), ("B", ESIKLER_B, "K3 + G120")):
            out()
            out(f"-- {kad}, {ad_g}")
            saglam = []
            for e in esikler:
                a = RES.get((kad, grup, e, "TUM DONEM"))
                b = RES.get((kad, grup, e, "SON DONEM"))
                if not a or not b:
                    continue
                s_ok = a[0] and b[0]
                saglam.append((e, s_ok))
                out(f"  esik %{int(round(e * 100)):<3} tum: {a[1]}/5, {a[2]}/5, {a[4]:.2f}->{a[3]:.2f} {'OK' if a[0] else '-':<3}"
                    f"| son: {b[1]}/5, {b[2]}/5, {b[4]:.2f}->{b[3]:.2f} {'OK' if b[0] else '-':<3}"
                    f"{'  SAGLAM ESIK' if s_ok else ''}")
            kom = [x for x in saglam if x[0] in (0.6, 0.7, 0.8)]
            if len(kom) == 3 and all(x[1] for x in kom):
                out("  => FIKIR SAGLAM (%60, %70, %80 komsu esiklerin hepsi iki pencerede OK)")
            else:
                n = sum(1 for x in kom if x[1])
                out(f"  => FIKIR SAGLAM DEGIL (komsu esiklerden {n}/3 iki pencerede OK)")
    out()
    out("Not: hisse listesi bugunun listesi (hayatta kalma yanliligi); G120 ayni veride bulundu (hafif bakis yanliligi); "
        "cok sayida varyant denendi, sonuc tek basina kanit degil, canli karne ile sinanmali.")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(close, volume)
    with open("kuyruk_g120_esik_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
