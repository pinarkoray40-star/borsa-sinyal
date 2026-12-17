"""
kuyruk_guc.py - Guc 60g izini portfoyde sinama. Hicbir dosyayi degistirmez, siteye dokunmaz; sadece rapor yazar
(Actions logu + kuyruk_guc_rapor.txt).

Neden: kuyruk_iz.py'de BH havuzunda (sitedeki sartlar) giris gunu 60 gunluk guc yuzdeliginin ust yarisi, alt yarisina gore
2x'e ulasma oraninda ~+24 puan fark verdi (hisse bazli bootstrap %90 araligi +15..+30, Y1 +20, Y2 +26).
Bu portfoyde de ise yariyor mu?

Havuz: BH (sitedeki sartlar, teyit %0, stop %25, 252 gun, 1,5x ek alim, %0,8 maliyet; kuyruk_saglamlik.py ile ayni).
Kapi: genislik %40 (Kuyruk 2) ve kapisiz (Kuyruk 3). Pencereler: tum donem ve 25.03.2024 sonrasi.
Varyantlar (guc 60g yuzdeligi = giris gunu hisselerin yuzde kacindan yuksek):
  temel          : mevcut kural (oncelik islem hacmi)
  filtre >=%50   : guc 60g yuzdeligi %50'nin altindaki girisler alinmaz
  filtre >=%70   : %70'in altindakiler alinmaz
  boyut 1,5/0,5  : ust yari 1,5 x pozisyon, alt yari 0,5 x pozisyon
  boyut 0,5+yuzd.: pozisyon carpani 0,5 + yuzdelik (0,5..1,5)
  oncelik guc 60g: ayni gun cok sinyal varsa guc yuksek once (islem hacmi yerine)
Her varyant icin 20 rastgele kontrol (ayni sayida girisi rastgele elemek / ayni carpanlari rastgele dagitmak /
rastgele oncelik). GUC IYI = Calmar temelden en az 4/5 ayarda iyi, rastgele kontrolu en az 4/5 ayarda >=18/20 gecmek,
Y1 ve Y2 yilligi temelden en fazla 15 puan dusuk degil.
Not: guc 60g ayni veride bulundu (hafif bakis yanliligi); cok sayida varyant denendi, sonuc tek basina kanit degil.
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
F_GUC, F_HACIM = "güç 60g", "işlem hacmi (TL)"
OOS_BAS = "2024-03-25"
MODLAR = [("temel (oncelik islem hacmi)", "temel"),
          ("filtre guc >=%50", "f50"),
          ("filtre guc >=%70", "f70"),
          ("boyut 1,5/0,5", "b15"),
          ("boyut 0,5+yuzdelik", "bk"),
          ("oncelik guc 60g", "onc")]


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

    ent = KY.girisler(C, sig0, 0)
    P = GV.yuzdelik({F_GUC: feats[F_GUC]}, ent)[F_GUC]
    pr = {(i, j): P.get((i, j), np.nan) for t, i, j in ent}
    keyg = np.full((T, N), np.nan)
    for (i, j), v in pr.items():
        if np.isfinite(v):
            keyg[i, j] = v
    n_pr = sum(1 for v in pr.values() if np.isfinite(v))
    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse. BH teyitli giris {len(ent)}, guc 60g puanli {n_pr}. "
        f"Bugunku genislik %{gen[-1] * 100:.0f}.")

    def agirlik(kap, mod):
        W = {}
        for t, i, j in ent:
            k = (i, j)
            if kap[t]:
                W[k] = 0.0
                continue
            p = pr[k]
            if mod in ("temel", "onc") or not np.isfinite(p):
                W[k] = 1.0
            elif mod == "f50":
                W[k] = 1.0 if p >= 0.5 else 0.0
            elif mod == "f70":
                W[k] = 1.0 if p >= 0.7 else 0.0
            elif mod == "b15":
                W[k] = 1.5 if p >= 0.5 else 0.5
            elif mod == "bk":
                W[k] = 0.5 + float(p)
            else:
                W[k] = 1.0
        return W

    def kontrol(kap, mod, Wm, s):
        rng = np.random.default_rng(2000 + s)
        aktif = [(i, j) for t, i, j in ent if not kap[t]]
        W2 = {(i, j): (0.0 if kap[t] else 1.0) for t, i, j in ent}
        if mod in ("f50", "f70"):
            n_el = sum(1 for k in aktif if Wm[k] == 0.0)
            if n_el:
                for x in rng.choice(len(aktif), n_el, replace=False):
                    W2[aktif[int(x)]] = 0.0
        elif mod in ("b15", "bk"):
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
            temel = None
            for ad, mod in MODLAR:
                Wm = agirlik(kap, mod)
                key = keyg if mod == "onc" else key_hacim
                M = GV.degerlendir(C, Cf, ent, Wm, key, s, ds, mid)
                satir = GV.satir(ad, M)
                if mod == "temel":
                    temel = M
                    out(satir + "  (kiyas)")
                    if wad == "TUM DONEM":
                        yillik[f"{kad[:7]} temel"] = M[ANA]["yearly"]
                    continue
                R = {a: [] for a in AYAR}
                for sd in range(ALT):
                    if mod == "onc":
                        kk = np.random.default_rng(3000 + sd).random((T, N))
                        W2, key2 = Wm, kk
                    else:
                        W2, key2 = kontrol(kap, mod, Wm, sd), key_hacim
                    for a in AYAR:
                        R[a].append(KS.olc(C, Cf, ent, W2, key2, s, ds, mid, a[0], a[1]))
                say = [int((M[a]["calmar"] > np.array([x["calmar"] for x in R[a]])).sum()) for a in AYAR]
                gec = sum(M[a]["calmar"] > temel[a]["calmar"] for a in AYAR)
                t0, m = temel[ANA], M[ANA]
                ok = (gec >= 4 and sum(x >= 18 for x in say) >= 4 and m["y1"] >= t0["y1"] - 15 and m["y2"] >= t0["y2"] - 15)
                out(satir + ("  GUC IYI" if ok else "  -"))
                aktif = [(i, j) for t, i, j in ent if not kap[t]]
                n_el = sum(1 for k in aktif if Wm[k] == 0.0)
                out(f"  {'':<36}temelden iyi Calmar {gec}/5; rastgele kontrolu gecti " + " ".join(f"{x}/{ALT}" for x in say)
                    + (f"; elenen {n_el}/{len(aktif)}" if mod in ("f50", "f70") else ""))
                if wad == "TUM DONEM":
                    yillik[f"{kad[:7]} {ad}"] = M[ANA]["yearly"]

    out()
    out("=== Yil yil % (K=20, tum donem) ===")
    ys = sorted({y for d in yillik.values() for y in d})
    out(f"  {'':<44}" + "".join(f"{y:>7}" for y in ys))
    for ad, d in yillik.items():
        out(f"  {ad:<44}" + "".join(f"{f1(d.get(y, np.nan), 0):>7}" for y in ys))
    out()
    out("Not: hisse listesi bugunun listesi (hayatta kalma yanliligi); guc 60g ayni veride bulundu (hafif bakis yanliligi); "
        "cok sayida varyant denendi, sonuc tek basina kanit degil, canli karne ile sinanmali.")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(close, volume)
    with open("kuyruk_guc_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
