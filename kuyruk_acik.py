"""
kuyruk_acik.py - Kapı AÇIKKEN dayanıklılık işe yarıyor mu? Siteye dokunmaz, sadece rapor yazar.
TEMEL = sitedeki Kuyruk 2. Kapı kapalıyken her varyantta yine alım yok.
  sadece : sadece dayanıklılığı eşik ve üstü olanı al
  büyük  : eşik ve üstüne 1,5 pozisyon, diğerlerine normal
  öncelik: aynı gün sıralamayı işlem hacmi yerine dayanıklılığa göre yap
GEÇTİ ölçüsü kuyruk_istisna.py ile aynı.
"""
import numpy as np
import pandas as pd

import buyuk as BY
import buyuk2 as B2
import kuyruk_gelistir as KG
import kuyruk_istisna as KI
import kuyruk_saglamlik as KS
import kuyruk_teyit as KY

ESIKLER = (70, 80, 90)
ALT = 20
out = KI.out


def run(close, volume):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    dates = close.index
    ei, ej = BY.sinyaller(BY.ozellikler(close, volume), BY.PARAM["cooldown"])
    sig = sorted(zip((int(i) for i in ei), (int(j) for j in ej)))
    key = KG.ozellikler(close, volume)["işlem hacmi (TL)"]
    _, dr = B2.dayaniklilik(close, B2.fetch_index(close), 120)
    DR = np.nan_to_num(dr.to_numpy(dtype=float), nan=0.0) * 100
    start = sig[0][0] + KG.DELAY
    ds = dates[start:]
    mid = len(ds) // 2
    ma50 = close.rolling(50, min_periods=40).mean()
    gen = (((close > ma50) & ma50.notna()).sum(axis=1) / ma50.notna().sum(axis=1).replace(0, np.nan)).to_numpy()
    kapali = np.isfinite(gen) & (gen < 0.40)
    ent = KY.girisler(C, sig, 0)
    acik = [(i, j) for t, i, j in ent if not kapali[t]]
    temelW = {(i, j): (0.0 if kapali[t] else 1.0) for t, i, j in ent}

    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, teyitli giriş {len(ent)}, kapı açıkken {len(acik)}.")
    out()
    out("=== Kapı açıkken sinyaller tek tek (sonuçlananlar, %) ===")
    for ad, a, b in (("Y1", 0, start + mid), ("Y2", start + mid, len(dates))):
        grup = [(i, j) for i, j in acik if a <= i < b]
        KI.tek(f"{ad} hepsi", [KG.tek_sonuc(C, Cf, i, j) for i, j in grup])
        for e in ESIKLER:
            KI.tek(f"{ad} dayanıklılık >= {e}", [KG.tek_sonuc(C, Cf, i, j) for i, j in grup if DR[i, j] >= e])
            KI.tek(f"{ad} dayanıklılık <  {e}", [KG.tek_sonuc(C, Cf, i, j) for i, j in grup if DR[i, j] < e])

    def olc(W, k=key):
        return {a: KS.olc(C, Cf, ent, W, k, start, ds, mid, *a) for a in KS.AYAR}

    def satir(ad, M, karar):
        m = M[KS.ANA]
        out(f"  {ad:<22}" + "".join(f"{M[a]['cagr']:>6.0f}" for a in KS.AYAR[:4])
            + f"{M[KS.AYAR[4]]['cagr']:>8.0f}{m['dd']:>8.0f}{m['y1']:>6.0f}{m['y2']:>6.0f}  {karar}")

    out()
    out("=== Portföy: yıllık % (maksDüş, Y1, Y2 = K20) ===")
    out(f"  {'':<22}{'K10':>6}{'K15':>6}{'K20':>6}{'K30':>6}{'K20%1,5':>8}{'maksDüş':>8}{'Y1':>6}{'Y2':>6}")
    temel = olc(temelW)
    satir("TEMEL (sitedeki)", temel, "")
    yillar = [("TEMEL", temel[KS.ANA]["yearly"])]
    gecen = []

    def sina(ad, M, rastgele):
        """rastgele(rng) -> (W, key): aynı büyüklükte rastgele seçim."""
        R = {a: [] for a in KS.AYAR}
        for s in range(ALT):
            for a, m in olc(*rastgele(np.random.default_rng(400 + s))).items():
                R[a].append(m["cagr"])
        say = [int((M[a]["cagr"] > np.array(R[a])).sum()) for a in KS.AYAR]
        iyi = sum(M[a]["cagr"] > temel[a]["cagr"] for a in KS.AYAR)
        m, t = M[KS.ANA], temel[KS.ANA]
        ok = (iyi >= 4 and m["dd"] >= t["dd"] - 3 and m["y1"] >= t["y1"] and m["y2"] >= t["y2"] and min(say) >= 18)
        satir(ad, M, "GEÇTİ" if ok else "-")
        out(f"  {'':<22}temelden yüksek {iyi}/5; rastgeleyi geçtiği " + " ".join(f"{x}/{ALT}" for x in say))
        yillar.append((ad, m["yearly"]))
        if ok:
            gecen.append(ad)

    def agirlik(secili, deger):
        W = dict(temelW)
        W.update({k: deger for k in secili})
        return W

    for e in ESIKLER:
        guclu = [(i, j) for i, j in acik if DR[i, j] >= e]
        zayif = [(i, j) for i, j in acik if DR[i, j] < e]
        for ad, secili, deger in ((f"sadece >= {e}", zayif, 0.0), (f"büyük >= {e}", guclu, 1.5)):
            def rastgele(rng, n=len(secili), d=deger):
                return agirlik([acik[x] for x in rng.choice(len(acik), n, replace=False)], d), key
            sina(ad, olc(agirlik(secili, deger)), rastgele)
    sina("öncelik dayanıklılık", olc(temelW, DR / 100), lambda rng: (temelW, rng.random(DR.shape)))

    out()
    out("SONUÇ: " + (f"geçen: {', '.join(gecen)}" if gecen else "hiçbiri geçmedi, siteye eklemeyelim."))
    if len(gecen) == 1:
        out("DİKKAT: tek ayar geçti, şans olabilir.")
    out()
    out("=== Yıl yıl % (K20) ===")
    ys = sorted({y for _, d in yillar for y in d})
    out(f"  {'':<22}" + "".join(f"{y:>7}" for y in ys))
    for ad, d in yillar:
        out(f"  {ad:<22}" + "".join(f"{d.get(y, np.nan):>7.0f}" for y in ys))


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    ist = pd.Timestamp.now(tz="Europe/Istanbul")
    if pd.Timestamp(close.index[-1]).date() == ist.date() and (ist.hour, ist.minute) < (18, 40):
        close, volume = close.iloc[:-1], volume.iloc[:-1]
    run(close, volume)
    with open("kuyruk_acik_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(KI.LINES))


if __name__ == "__main__":
    main()
