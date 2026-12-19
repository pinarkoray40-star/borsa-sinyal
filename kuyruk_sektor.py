"""
kuyruk_sektor.py - Alt sektor gucu filtresini Kuyruk havuzunda (BH, sitedeki sartlar) portfoyde sinama.
Hicbir dosyayi degistirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kuyruk_sektor_rapor.txt).

Neden: BH2'de "zayif alt sektoru ele" (20g bakis) Buyuk Hareket 3 olarak canliya girdi (sektor_portfoy.py).
Ayni filtre Kuyruk 2 (kapi %40) ve Kuyruk 3 (kapisiz) girislerinde de ise yariyor mu?

Alt sektor gucu = grubun hisse haric ortalama getirisi - piyasa (sektor_test.sektor_gucu, min 6 hisse).
Giris = sinyal gunundeki guc. Bilinmeyen alt sektor (guc NaN) "zayifi ele" varyantlarinda tutulur,
"sadece guclu" varyantlarinda alinmaz (BH3 ile ayni kural).

Varyantlar:
  temel            : mevcut kural (oncelik islem hacmi)
  zayifi ele 20g   : guc20 <= 0 olan girisler alinmaz
  zayifi ele 60g   : guc60 <= 0 olan girisler alinmaz
  sadece guclu 20g : guc20 > 0 olmayanlar alinmaz
  sadece guclu 60g : guc60 > 0 olmayanlar alinmaz
Her varyant icin 20 rastgele kontrol (ayni sayida girisi rastgele elemek).
SEKTOR IYI = Calmar temelden en az 4/5 ayarda iyi, rastgele kontrolu en az 4/5 ayarda >=18/20 gecmek,
Y1 ve Y2 yilligi temelden en fazla 15 puan dusuk degil.
Not: sektor sinifi bugunun Yahoo verisi (hayatta kalma yanliligi); 4 varyant denendi, sonuc tek basina kanit degil.
"""
import glob
import warnings

import numpy as np
import pandas as pd

import buyuk as BY
import kuyruk_gelistir as KG
import kuyruk_gevset as GV
import kuyruk_saglamlik as KS
import kuyruk_teknik as KT
import kuyruk_teyit as KY
from sektor_test import grup_idlerini_kur, sektor_gucu

warnings.filterwarnings("ignore")

LINES = []
AYAR = KS.AYAR
ANA = KS.ANA
ALT = 20
f1 = KT.f1
F_HACIM = "işlem hacmi (TL)"
OOS_BAS = "2024-03-25"
MODLAR = [("temel (oncelik islem hacmi)", "temel"),
          ("zayifi ele 20g", "z20"),
          ("zayifi ele 60g", "z60"),
          ("sadece guclu 20g", "g20"),
          ("sadece guclu 60g", "g60")]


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

    df = pd.read_csv(glob.glob("**/sektor.csv", recursive=True)[0])
    alt_id, alt_ad = grup_idlerini_kur(close, df, "industry")
    R60 = pd.DataFrame(C).pct_change(60).clip(-0.5, 1.0).to_numpy()
    R20 = pd.DataFrame(C).pct_change(20).clip(-0.5, 1.0).to_numpy()
    guc60 = sektor_gucu(R60, alt_id, 6)
    guc20 = sektor_gucu(R20, alt_id, 6)

    ent = KY.girisler(C, sig0, 0)
    n_bil = sum(1 for t, i, j in ent if np.isfinite(guc20[i, j]))
    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse. BH teyitli giris {len(ent)}, "
        f"alt sektor gucu bilinen {n_bil}. Bugunku genislik %{gen[-1] * 100:.0f}.")
    if n_bil == 0:
        out("UYARI: alt sektor eslesmesi bos (sembol adlari sektor.csv ile uyusmuyor olabilir); sonuclar anlamsiz.")

    def agirlik(kap, mod):
        W = {}
        for t, i, j in ent:
            k = (i, j)
            if kap[t]:
                W[k] = 0.0
                continue
            g20, g60 = guc20[i, j], guc60[i, j]
            if mod == "temel":
                W[k] = 1.0
            elif mod == "z20":
                W[k] = 0.0 if (np.isfinite(g20) and g20 <= 0) else 1.0
            elif mod == "z60":
                W[k] = 0.0 if (np.isfinite(g60) and g60 <= 0) else 1.0
            elif mod == "g20":
                W[k] = 1.0 if (np.isfinite(g20) and g20 > 0) else 0.0
            else:
                W[k] = 1.0 if (np.isfinite(g60) and g60 > 0) else 0.0
        return W

    def kontrol(kap, Wm, s):
        rng = np.random.default_rng(4000 + s)
        aktif = [(i, j) for t, i, j in ent if not kap[t]]
        W2 = {(i, j): (0.0 if kap[t] else 1.0) for t, i, j in ent}
        n_el = sum(1 for k in aktif if Wm[k] == 0.0)
        if n_el:
            for x in rng.choice(len(aktif), n_el, replace=False):
                W2[aktif[int(x)]] = 0.0
        return W2

    yillik = {}
    for wad, s in (("TUM DONEM", start0), ("SON DONEM (25.03.2024-)", s_oos)):
        ds = dates[s:]
        mid = len(ds) // 2
        for kad, kap in (("kapi %40 (Kuyruk 2)", kap40), ("kapisiz (Kuyruk 3)", kapisiz)):
            out()
            out(f"=== {wad} ({ds[0]:%d.%m.%Y} - {ds[-1]:%d.%m.%Y}), {kad} ===")
            out(GV.BASLIK)
            temel = None
            for ad, mod in MODLAR:
                Wm = agirlik(kap, mod)
                M = GV.degerlendir(C, Cf, ent, Wm, key_hacim, s, ds, mid)
                satir = GV.satir(ad, M)
                if mod == "temel":
                    temel = M
                    out(satir + "  (kiyas)")
                    if wad == "TUM DONEM":
                        yillik[f"{kad[:7]} temel"] = M[ANA]["yearly"]
                    continue
                R = {a: [] for a in AYAR}
                for sd in range(ALT):
                    W2 = kontrol(kap, Wm, sd)
                    for a in AYAR:
                        R[a].append(KS.olc(C, Cf, ent, W2, key_hacim, s, ds, mid, a[0], a[1]))
                say = [int((M[a]["calmar"] > np.array([x["calmar"] for x in R[a]])).sum()) for a in AYAR]
                gec = sum(M[a]["calmar"] > temel[a]["calmar"] for a in AYAR)
                t0, m = temel[ANA], M[ANA]
                ok = (gec >= 4 and sum(x >= 18 for x in say) >= 4 and m["y1"] >= t0["y1"] - 15 and m["y2"] >= t0["y2"] - 15)
                out(satir + ("  SEKTOR IYI" if ok else "  -"))
                aktif = [(i, j) for t, i, j in ent if not kap[t]]
                n_el = sum(1 for k in aktif if Wm[k] == 0.0)
                out(f"  {'':<36}temelden iyi Calmar {gec}/5; rastgele kontrolu gecti " + " ".join(f"{x}/{ALT}" for x in say)
                    + f"; elenen {n_el}/{len(aktif)}")
                if wad == "TUM DONEM":
                    yillik[f"{kad[:7]} {ad}"] = M[ANA]["yearly"]

    out()
    out("=== Yil yil % (K=20, tum donem) ===")
    ys = sorted({y for d in yillik.values() for y in d})
    out(f"  {'':<44}" + "".join(f"{y:>7}" for y in ys))
    for ad, d in yillik.items():
        out(f"  {ad:<44}" + "".join(f"{f1(d.get(y, np.nan), 0):>7}" for y in ys))
    out()
    out("Not: hisse listesi ve sektor sinifi bugunun verisi (hayatta kalma yanliligi); 4 varyant denendi, "
        "sonuc tek basina kanit degil, canli karne ile sinanmali.")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(close, volume)
    with open("kuyruk_sektor_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
