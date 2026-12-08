"""
kuyruk_istisna.py - Kapı kapalıyken sadece en dayanıklı hisselere izin verme testi.
Siteye dokunmaz, sadece rapor yazar (Actions logu + kuyruk_istisna_rapor.txt).
TEMEL = sitedeki Kuyruk 2 (teyit + genişlik < %40 ise yeni alım yok).
İstisna: kapı kapalıyken, sinyal günü dayanıklılık sırası eşik ve üstündeyse al (tam ya da yarım pozisyon).
GEÇTİ = yıllık getiri en az 4/5 ayarda temelden yüksek, K20 maks düşüş en fazla 3 puan derin,
Y1 ve Y2 temelden düşük değil, her ayarda aynı sayıda rastgele kapalı dönem sinyalini en az 18/20 geçmek.
"""
import warnings

import numpy as np
import pandas as pd

import buyuk as BY
import buyuk2 as B2
import kuyruk_gelistir as KG
import kuyruk_saglamlik as KS
import kuyruk_teyit as KY

warnings.filterwarnings("ignore")
LINES = []
ESIKLER = (70, 80, 90)
ALT = 20


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def tek(ad, rows):
    r = np.array([x for x in rows if x is not None])
    if not len(r):
        out(f"  {ad:<30} işlem yok")
        return
    out(f"  {ad:<30}n={len(r):<4} ort {r.mean():+6.1f}  medyan {np.median(r):+6.1f}  "
        f"kazanan %{(r > 0).mean() * 100:3.0f}  2 kat yapan %{(r >= 100).mean() * 100:3.0f}")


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
    kap = [(i, j) for t, i, j in ent if kapali[t]]
    temelW = {(i, j): (0.0 if kapali[t] else 1.0) for t, i, j in ent}

    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {close.shape[1]} hisse, teyitli giriş {len(ent)}, "
        f"kapı kapalıyken gelen {len(kap)}.")
    out(f"Y1 {ds[0]:%d.%m.%Y} - {ds[mid]:%d.%m.%Y}, Y2 {ds[mid]:%d.%m.%Y} - {ds[-1]:%d.%m.%Y}.")

    out()
    out("=== Kapı kapalıyken gelen sinyaller tek tek (sonuçlananlar, %) ===")
    for ad, a, b in (("Y1", 0, start + mid), ("Y2", start + mid, len(dates))):
        grup = [(i, j) for i, j in kap if a <= i < b]
        tek(f"{ad} hepsi", [KG.tek_sonuc(C, Cf, i, j) for i, j in grup])
        for e in ESIKLER:
            tek(f"{ad} dayanıklılık >= {e}", [KG.tek_sonuc(C, Cf, i, j) for i, j in grup if DR[i, j] >= e])

    def olc(W):
        return {a: KS.olc(C, Cf, ent, W, key, start, ds, mid, *a) for a in KS.AYAR}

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
    for carpan, tur in ((1.0, "tam"), (0.5, "yarım")):
        for e in ESIKLER:
            sec = [(i, j) for i, j in kap if DR[i, j] >= e]
            ad = f">= {e} {tur}"
            if not sec:
                out(f"  {ad:<22} uygun sinyal yok")
                continue
            W = dict(temelW)
            W.update({k: carpan for k in sec})
            M = olc(W)
            R = {a: [] for a in KS.AYAR}
            for s in range(ALT):
                rng = np.random.default_rng(300 + s)
                W2 = dict(temelW)
                for x in rng.choice(len(kap), len(sec), replace=False):
                    W2[kap[x]] = carpan
                for a, m in olc(W2).items():
                    R[a].append(m["cagr"])
            say = [int((M[a]["cagr"] > np.array(R[a])).sum()) for a in KS.AYAR]
            iyi = sum(M[a]["cagr"] > temel[a]["cagr"] for a in KS.AYAR)
            m, t = M[KS.ANA], temel[KS.ANA]
            ok = (iyi >= 4 and m["dd"] >= t["dd"] - 3 and m["y1"] >= t["y1"] and m["y2"] >= t["y2"]
                  and min(say) >= 18)
            satir(ad, M, "GEÇTİ" if ok else "-")
            out(f"  {'':<22}ek sinyal {len(sec)}; temelden yüksek {iyi}/5; rastgeleyi geçtiği "
                + " ".join(f"{x}/{ALT}" for x in say))
            yillar.append((ad, m["yearly"]))
            if ok:
                gecen.append(ad)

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

    out()
    out(f"=== Son 20 günde dayanıklılığı >= 70 olan sinyaller (genişlik bugün %{gen[-1] * 100:.0f}) ===")
    out("Bilgi içindir, alım önerisi değildir.")
    T = len(dates)
    n = 0
    for i, j in sig:
        if i < T - 20 or DR[i, j] < 70:
            continue
        if i + 1 >= T:
            durum = "teyit bekliyor"
        else:
            durum = "teyitli" if C[i + 1, j] >= C[i, j] else "teyitsiz"
            durum += ", kapı kapalı" if kapali[i + 1] else ", kapı açık"
        out(f"  {dates[i]:%d.%m.%Y}  {close.columns[j].replace('.IS', ''):<8} dayanıklılık {DR[i, j]:3.0f}  {durum}")
        n += 1
    if not n:
        out("  yok")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    ist = pd.Timestamp.now(tz="Europe/Istanbul")
    if pd.Timestamp(close.index[-1]).date() == ist.date() and (ist.hour, ist.minute) < (18, 40):
        close, volume = close.iloc[:-1], volume.iloc[:-1]
    run(close, volume)
    with open("kuyruk_istisna_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
