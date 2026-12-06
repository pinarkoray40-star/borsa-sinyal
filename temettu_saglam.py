"""Temettu saglamlik testi (BIST): strateji A = ex-gunden k gun once al, ex-gunden 1 gun once sat.

temettu_test.py'yi ice aktarir (ayni klasorde olmali).

Kontroller:
 1. k = 10/20/30/40 ve verim esigi >= 3/4/5/6 (verim iki tanimla: ex-oncesi fiyata gore ve GIRIS fiyatina gore)
 2. t olay bazli ve KUMELENME duzeltmeli (ayni haftadaki olaylar tek sayilir)
 3. en iyi 5 olay cikarilinca fark
 4. yil yil, ay dagilimi
 5. PLASEBO: ayni hisseler, rastgele baska gunler (ayni tutma suresi), 100 cekilis
"""
import numpy as np
import pandas as pd
import yfinance as yf

import temettu_test as T

MALIYET = T.MALIYET
KS = [10, 20, 30, 40]
ESIKLER = [3, 4, 5, 6]
PLASEBO = 100


def t_deger(x):
    x = np.array(x, dtype=float)
    x = x[np.isfinite(x)]
    if len(x) < 5 or x.std(ddof=1) == 0:
        return float("nan")
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))


def main():
    semboller = T.sembol_oku()
    fiyat = T.indir(semboller)
    xu = yf.download("XU100.IS", period="5y", interval="1d", auto_adjust=False,
                     progress=False)["Close"]
    if isinstance(xu, pd.DataFrame):
        xu = xu.iloc[:, 0]
    xu = xu.dropna()
    xu.index = T.gunle(xu.index)

    tum = pd.DataFrame(fiyat).sort_index()
    gunler = tum.index
    V = tum.values
    xuv = xu.reindex(gunler).ffill().values
    kol = {s: i for i, s in enumerate(tum.columns)}
    print("hisse", len(fiyat), "gun", len(gunler), gunler[0].date(), "-", gunler[-1].date())

    ev = T.temettuler(fiyat)
    olay = []
    for s, t, a in ev:
        i = int(gunler.searchsorted(t))
        if i < 61 or i >= len(gunler) - 1:
            continue
        j = kol[s]
        p0 = V[i - 1, j]
        if not np.isfinite(p0) or p0 <= 0:
            continue
        verim = a / p0 * 100
        if verim > 40:
            continue
        olay.append(dict(s=s, j=j, i=i, verim=verim, a=a, t=t))
    olay.sort(key=lambda o: o["t"])
    print("islenen temettu olayi:", len(olay))
    orta = olay[len(olay) // 2]["t"]
    print("yari siniri:", orta.date())

    onbellek = {}

    def evren(e, x):
        k = (e, x)
        if k not in onbellek:
            r = (V[x] / V[e] - 1) * 100
            r = r[np.isfinite(r)]
            r = r[(r > -99) & (r < 1000)]
            onbellek[k] = float(r.mean()) if len(r) else np.nan
        return onbellek[k]

    def sonuc(j, e, x):
        pe, px = V[e, j], V[x, j]
        if not (np.isfinite(pe) and np.isfinite(px)) or pe <= 0:
            return None
        r = (px / pe - 1) * 100 - MALIYET
        rx = (xuv[x] / xuv[e] - 1) * 100 if np.isfinite(xuv[e]) and np.isfinite(xuv[x]) else np.nan
        re_ = evren(e, x)
        if not (np.isfinite(rx) and np.isfinite(re_)):
            return None
        return r, r - rx, r - re_

    def topla(k, esik, tanim):
        out = []
        for o in olay:
            e, x = o["i"] - k - 1, o["i"] - 2
            if e < 0 or x <= e:
                continue
            if tanim == "giris":
                pe = V[e, o["j"]]
                if not np.isfinite(pe) or pe <= 0:
                    continue
                v = o["a"] / pe * 100
            else:
                v = o["verim"]
            if v < esik:
                continue
            r = sonuc(o["j"], e, x)
            if r is None:
                continue
            out.append((o, r))
        return out

    print("\n== 1-3) k x esik x verim tanimi (A stratejisi) ==")
    print("tanim k  esik |    n  net ort  med  kaz | XU100 f | evren f ort  med  t olay  t kume(n) | Y1  Y2 | en iyi5 cikarilinca")
    for tanim in ["ex-oncesi", "giris"]:
        for k in KS:
            for esik in ESIKLER:
                lst = topla(k, esik, tanim)
                if len(lst) < 15:
                    print(f"{tanim:9s} {k:2d} >={esik}  | n={len(lst)} (az)")
                    continue
                net = np.array([r[0] for _, r in lst])
                fx = np.array([r[1] for _, r in lst])
                fe = np.array([r[2] for _, r in lst])
                hafta = {}
                for o, r in lst:
                    hafta.setdefault(o["t"].to_period("W"), []).append(r[2])
                hm = np.array([np.mean(v) for v in hafta.values()])
                y1 = [r[2] for o, r in lst if o["t"] <= orta]
                y2 = [r[2] for o, r in lst if o["t"] > orta]
                f5 = np.sort(fe)[:-5].mean() if len(fe) > 10 else np.nan
                print(f"{tanim:9s} {k:2d} >={esik}  | {len(lst):4d} {net.mean():+6.1f} {np.median(net):+5.1f} "
                      f"%{100 * (net > 0).mean():2.0f} | {fx.mean():+5.1f} | {fe.mean():+5.1f} {np.median(fe):+5.1f} "
                      f"{t_deger(fe):5.1f}  {t_deger(hm):5.1f}({len(hm)}) | {np.mean(y1) if y1 else float('nan'):+5.1f} "
                      f"{np.mean(y2) if y2 else float('nan'):+5.1f} | {f5:+5.1f}")

    # ayrinti: k=20, esik 4, ex-oncesi
    lst = topla(20, 4, "ex-oncesi")
    print(f"\n== 4) AYRINTI k=20, verim>=4 (ex-oncesi), n={len(lst)} ==")
    print("-- yil yil (evren farki ort / medyan / n) --")
    yil = {}
    for o, r in lst:
        yil.setdefault(o["t"].year, []).append(r[2])
    for y in sorted(yil):
        v = np.array(yil[y])
        print(f"  {y}: n={len(v):3d} ort {v.mean():+5.1f} med {np.median(v):+5.1f} kazanan(evren ustu) %{100 * (v > 0).mean():.0f}")
    print("-- ay dagilimi (olay sayisi, evren farki ort) --")
    ay = {}
    for o, r in lst:
        ay.setdefault(o["t"].month, []).append(r[2])
    for m in sorted(ay):
        v = np.array(ay[m])
        print(f"  ay {m:2d}: n={len(v):3d} ort {v.mean():+5.1f}")
    print("-- en iyi 8 / en kotu 8 olay (net %) --")
    srt = sorted(lst, key=lambda z: z[1][0])
    for o, r in srt[-8:][::-1]:
        print(f"  {o['s']} {o['t'].date()} verim %{o['verim']:.1f} net {r[0]:+.1f}")
    print("  ...")
    for o, r in srt[:8]:
        print(f"  {o['s']} {o['t'].date()} verim %{o['verim']:.1f} net {r[0]:+.1f}")

    # plasebo
    print(f"\n== 5) PLASEBO: ayni hisseler, rastgele gunler, ayni tutma suresi ({PLASEBO} cekilis) ==")
    rng = np.random.default_rng(7)
    for k in [10, 20, 30]:
        for esik in [4]:
            lst = topla(k, esik, "ex-oncesi")
            if len(lst) < 30:
                continue
            gercek = np.mean([r[2] for _, r in lst])
            tut = k - 1
            ortalar = []
            for _ in range(PLASEBO):
                v = []
                for o, _r in lst:
                    for _deneme in range(10):
                        e = int(rng.integers(0, len(gunler) - tut - 1))
                        r = sonuc(o["j"], e, e + tut)
                        if r is not None:
                            v.append(r[2])
                            break
                if v:
                    ortalar.append(np.mean(v))
            ortalar = np.array(ortalar)
            print(f"  k={k} verim>=4: gercek {gercek:+.1f} | plasebo ort {ortalar.mean():+.1f} "
                  f"(aralik {np.percentile(ortalar, 5):+.1f} .. {np.percentile(ortalar, 95):+.1f}) "
                  f"| gercegi gecen plasebo %{100 * (ortalar >= gercek).mean():.0f}")


if __name__ == "__main__":
    main()
