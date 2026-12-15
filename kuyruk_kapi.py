"""
kuyruk_kapi.py - Kuyruk 2'nin Kapi D (piyasa genisligi) esigini dusurme sagliamlik testi.
Hicbir dosyayi degistirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kuyruk_kapi_rapor.txt).

Amac: "hep hissede olmak" - kapi daha az gun kapali kalsin; getiri/dusus bundan ne kadar bozuluyor?
TEMEL = sitedeki Kuyruk 2 (BH sinyali, teyit %0, islem hacmi oncelik, stop %25, 252 gun, 1,5x ek alim,
maliyet %0,8), kapi genisligi < %40 (kuyruk_saglamlik.py ile birebir).
Esikler: %40 (sitedeki), %30, %25, %20, %15, kapisiz.
Sinav: kapinin eledigi girisler yerine AYNI SAYIDA girisi rastgele eleyen 20 deneme (kapi gercekten
bilgi veriyor mu). Ayrica yil yil sonuc ve yil yil kapali gun orani.
UYGUN = TEMEL'e gore K=20'de Calmar en az 4/5 ayarda temelin %85'i ya da ustu, maks dusus en fazla 5 puan kotu,
Y1 ve Y2 yilligi temelden en fazla 15 puan dusuk, en kotu yil temelden iyi/esit.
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
ESIKLER = [(0.40, "%40 (sitedeki)"), (0.30, "%30"), (0.25, "%25"), (0.20, "%20"), (0.15, "%15"), (None, "kapisiz")]
BASLIK = (f"  {'':<18}{'K10':>6}{'K15':>6}{'K20':>6}{'K30':>6}{'K20%1,5':>8}{'maksDus':>8}{'Calmar':>7}"
          f"{'Y1':>6}{'Y2':>6}{'enKotuYil':>10}{'kapaliGun%':>11}  karar")


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def run(close, volume):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    T, N = C.shape
    dates = close.index
    mask = BY.ozellikler(close, volume)
    ei, ej = BY.sinyaller(mask, BY.PARAM["cooldown"])
    sig = sorted(zip((int(i) for i in ei), (int(j) for j in ej)))
    key = KG.ozellikler(close, volume)["işlem hacmi (TL)"]
    start = sig[0][0] + KG.DELAY
    ds = dates[start:]
    mid = len(ds) // 2

    ma50c = close.rolling(50, min_periods=40).mean()
    gen = (((close > ma50c) & ma50c.notna()).sum(axis=1) / ma50c.notna().sum(axis=1).replace(0, np.nan)).to_numpy()
    tabani = KY.girisler(C, sig, 0)
    keys = [(i, j) for t, i, j in tabani]

    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse, sinyal {len(sig)}, teyitli giris {len(tabani)}.")
    out(f"Yarilar: Y1 {ds[0]:%d.%m.%Y} - {ds[mid]:%d.%m.%Y}, Y2 {ds[mid]:%d.%m.%Y} - {ds[-1]:%d.%m.%Y}.")
    out()
    out("=== Kapi esigi (genislik < esik iken yeni alim yok); K=20 satirlari detayli ===")
    out(BASLIK)
    temel = None
    sonuc = {}
    for esik, ad in ESIKLER:
        kap = np.isfinite(gen) & (gen < esik) if esik is not None else np.zeros(T, dtype=bool)
        W = {(i, j): (0.0 if kap[t] else 1.0) for t, i, j in tabani}
        M = {a: KS.olc(C, Cf, tabani, W, key, start, ds, mid, a[0], a[1]) for a in AYAR}
        m = M[ANA]
        sonuc[ad] = (M, kap)
        kg = kap[start:].mean() * 100
        satir = (f"  {ad:<18}" + "".join(f"{f1(M[a]['cagr'], 0):>6}" for a in AYAR[:4])
                 + f"{f1(M[AYAR[4]]['cagr'], 0):>8}{f1(m['dd'], 0):>8}{m['calmar']:>7.2f}{f1(m['y1'], 0):>6}"
                 f"{f1(m['y2'], 0):>6}{f1(m['enkotu'], 0):>10}{kg:>11.0f}")
        if temel is None:
            temel = M
            out(satir + "  (kiyas)")
            continue
        t0 = temel[ANA]
        oran = sum(M[a]["calmar"] >= 0.85 * temel[a]["calmar"] for a in AYAR)
        ok = (oran >= 4 and m["dd"] >= t0["dd"] - 5 and m["y1"] >= t0["y1"] - 15 and m["y2"] >= t0["y2"] - 15
              and m["enkotu"] >= t0["enkotu"])
        n_etki = sum(1 for t, i, j in tabani if kap[t])
        say = [None] * len(AYAR)
        if n_etki:
            R = {a: [] for a in AYAR}
            for s in range(ALT):
                rng = np.random.default_rng(300 + s)
                sec = set(rng.choice(len(keys), n_etki, replace=False).tolist())
                W2 = {k: (0.0 if x in sec else 1.0) for x, k in enumerate(keys)}
                for a in AYAR:
                    R[a].append(KS.olc(C, Cf, tabani, W2, key, start, ds, mid, a[0], a[1])["calmar"])
            say = [int((M[a]["calmar"] > np.array(R[a])).sum()) for a in AYAR]
        out(satir + ("  UYGUN" if ok else "  -"))
        out(f"  {'':<18}elenen giris {n_etki}/{len(tabani)}; temelin %85'i ustu Calmar {oran}/5 ayar; "
            + ("rastgele elemeyi gecti " + " ".join(f"{x}/{ALT}" for x in say) if n_etki else "elenen yok"))

    out()
    out("=== Yil yil % (K=20) ===")
    ys = sorted({y for ad, (M, kap) in sonuc.items() for y in M[ANA]["yearly"]})
    out(f"  {'':<18}" + "".join(f"{y:>7}" for y in ys))
    for ad, (M, kap) in sonuc.items():
        d = M[ANA]["yearly"]
        out(f"  {ad:<18}" + "".join(f"{f1(d.get(y, np.nan), 0):>7}" for y in ys))

    out()
    out("=== Yil yil kapali gun orani % ===")
    yil = np.array([d.year for d in dates])
    out(f"  {'':<18}" + "".join(f"{y:>7}" for y in ys))
    for ad, (M, kap) in sonuc.items():
        out(f"  {ad:<18}" + "".join(f"{(kap[(yil == y) & (np.arange(T) >= start)].mean() * 100 if ((yil == y) & (np.arange(T) >= start)).any() else float('nan')):>7.0f}" for y in ys))

    out()
    g = gen[-1] * 100
    out(f"Bugunku genislik: %{g:.0f}. Esige gore: " + ", ".join(
        f"{ad.split(' ')[0]} {'KAPALI' if (e is not None and g / 100 < e) else 'acik'}" for e, ad in ESIKLER))
    out("Not: hisse listesi bugunun listesi (hayatta kalma yanliligi); esik taramasi coklu denemedir, "
        "sonuc tek basina kanit degil, canli karne ile sinanmali.")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(close, volume)
    with open("kuyruk_kapi_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
