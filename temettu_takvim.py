"""Temettu "ongorulebilir takvim" testi (BIST).

Gercek zamanda bilinen tek sey: hisse GECEN YIL temettu dagitti mi, ne zaman, ne kadar.
Kural: gecen yilki ex-tarihine 365 gun eklenir = TAHMINI ex-tarihi.
       Tahmini temettu verimi = gecen yilki temettu tutari / ALIM GUNU fiyati.
       verim >= esik ise tahmini ex-gunden k gun once al, tahmini ex-gunden 2 gun once sat
       (hisse gercekte temettu dagitsa da dagitmasa da, tarih kaysa da kaymasa da).
temettu_test.py'yi ice aktarir (ayni klasorde olmali).

Cikti:
 1. k=20/30/40 x esik 3/4/5/6: net getiri, XU100 ve evren farki, t (olay ve kumelenme duzeltmeli), yarilar
 2. tahminin tutma orani (gercek ex tahminden +-20 gun icinde mi) ve tutan/tutmayan ayri sonuc
 3. yil yil, plasebo
 4. BUGUN: onumuzdeki aylarin aday listesi (gecen yil temettu dagitanlar, tahmini ex, alim penceresi)
"""
import numpy as np
import pandas as pd
import yfinance as yf

import temettu_test as T

MALIYET = T.MALIYET
KS = [20, 30, 40]
ESIKLER = [3, 4, 5, 6]
PLASEBO = 100
ARALIK = 20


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
    son = gunler[-1]
    print("hisse", len(fiyat), "gun", len(gunler), gunler[0].date(), "-", son.date())

    ev = T.temettuler(fiyat)
    gercek = {}
    for s, t, a in ev:
        gercek.setdefault(s, []).append(t)
    print("ham temettu olayi:", len(ev))

    # tahminler: gecen yilin her temettusu icin bu yilki tahmini ex-tarihi
    tahmin = []
    for s, t, a in ev:
        if s not in kol:
            continue
        pred = t + pd.Timedelta(days=365)
        if pred > son:
            continue
        i = int(gunler.searchsorted(pred))
        if i < 61 or i >= len(gunler) - 1:
            continue
        # gercekte +-ARALIK gun icinde ex var mi
        tut = any(abs((g - pred).days) <= ARALIK for g in gercek.get(s, []) if g != t)
        tahmin.append(dict(s=s, j=kol[s], i=i, t=pred, a=a, tut=tut))
    tahmin.sort(key=lambda o: o["t"])
    print("tahmin sayisi:", len(tahmin), "| tahmini tarih araligi:", tahmin[0]["t"].date(), "-", tahmin[-1]["t"].date())
    orta = tahmin[len(tahmin) // 2]["t"]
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

    def topla(k, esik):
        out = []
        for o in tahmin:
            e, x = o["i"] - k - 1, o["i"] - 2
            if e < 0 or x <= e:
                continue
            pe = V[e, o["j"]]
            if not np.isfinite(pe) or pe <= 0:
                continue
            v = o["a"] / pe * 100
            if v < esik or v > 40:
                continue
            r = sonuc(o["j"], e, x)
            if r is None:
                continue
            out.append((o, r, v))
        return out

    print("\n== 1) TAHMINLE ALIM: k x esik ==")
    print("k  esik |    n  net ort  med  kaz | XU100 f | evren f ort  med  t olay  t kume(n) | Y1  Y2 | en iyi5 cik | tahmin tuttu %")
    for k in KS:
        for esik in ESIKLER:
            lst = topla(k, esik)
            if len(lst) < 15:
                print(f"{k:2d} >={esik} | n={len(lst)} (az)")
                continue
            net = np.array([r[0] for _, r, _ in lst])
            fx = np.array([r[1] for _, r, _ in lst])
            fe = np.array([r[2] for _, r, _ in lst])
            hafta = {}
            for o, r, _ in lst:
                hafta.setdefault(o["t"].to_period("W"), []).append(r[2])
            hm = np.array([np.mean(v) for v in hafta.values()])
            y1 = [r[2] for o, r, _ in lst if o["t"] <= orta]
            y2 = [r[2] for o, r, _ in lst if o["t"] > orta]
            f5 = np.sort(fe)[:-5].mean()
            tut = 100 * np.mean([o["tut"] for o, _, _ in lst])
            print(f"{k:2d} >={esik} | {len(lst):4d} {net.mean():+6.1f} {np.median(net):+5.1f} %{100 * (net > 0).mean():2.0f} "
                  f"| {fx.mean():+5.1f} | {fe.mean():+5.1f} {np.median(fe):+5.1f} {t_deger(fe):5.1f}  {t_deger(hm):5.1f}({len(hm)}) "
                  f"| {np.mean(y1) if y1 else float('nan'):+5.1f} {np.mean(y2) if y2 else float('nan'):+5.1f} | {f5:+5.1f} | %{tut:.0f}")

    lst = topla(20, 4)
    print(f"\n== 2) k=20, tahmini verim>=4, n={len(lst)}: TAHMIN TUTTU / TUTMADI ==")
    for ad, cond in [("tuttu (gercek ex +-20 gun icinde)", True), ("tutmadi (ex yok / baska tarih)", False)]:
        v = np.array([r[2] for o, r, _ in lst if o["tut"] == cond])
        n = np.array([r[0] for o, r, _ in lst if o["tut"] == cond])
        if len(v) >= 5:
            print(f"  {ad}: n={len(v)} net ort {n.mean():+.1f} med {np.median(n):+.1f} | evren farki ort {v.mean():+.1f} med {np.median(v):+.1f}")

    print("\n== 3) YIL YIL (k=20, verim>=4, evren farki) ==")
    yil = {}
    for o, r, _ in lst:
        yil.setdefault(o["t"].year, []).append(r[2])
    for y in sorted(yil):
        v = np.array(yil[y])
        print(f"  {y}: n={len(v):3d} ort {v.mean():+5.1f} med {np.median(v):+5.1f} evren ustu %{100 * (v > 0).mean():.0f}")

    print(f"\n== PLASEBO (k=20, verim>=4; ayni hisseler rastgele gunler, {PLASEBO} cekilis) ==")
    rng = np.random.default_rng(11)
    gerc = np.mean([r[2] for _, r, _ in lst])
    ortalar = []
    for _ in range(PLASEBO):
        v = []
        for o, _r, _v in lst:
            for _d in range(10):
                e = int(rng.integers(0, len(gunler) - 20))
                r = sonuc(o["j"], e, e + 19)
                if r is not None:
                    v.append(r[2])
                    break
        if v:
            ortalar.append(np.mean(v))
    ortalar = np.array(ortalar)
    print(f"  gercek {gerc:+.1f} | plasebo ort {ortalar.mean():+.1f} (aralik {np.percentile(ortalar, 5):+.1f} .. {np.percentile(ortalar, 95):+.1f}) "
          f"| gercegi gecen plasebo %{100 * (ortalar >= gerc).mean():.0f}")

    # BUGUN: onumuzdeki donem adaylari
    print("\n== 4) BUGUN: GECEN YIL TEMETTU DAGITANLAR -> TAHMINI EX VE ALIM PENCERESI ==")
    print(f"son veri {son.date()} | verim = gecen yilki tutar / son kapanis | alim ~ tahmini ex - (k+1) is gunu (resmi tatiller sayilmadi)")
    adaylar = []
    for s, t, a in ev:
        if s not in kol:
            continue
        pred = t + pd.Timedelta(days=365)
        if not (son < pred <= son + pd.Timedelta(days=200)):
            continue
        p = V[-1, kol[s]]
        if not np.isfinite(p) or p <= 0:
            continue
        v = a / p * 100
        if 4 <= v <= 40:
            adaylar.append((pred, s, t, v))
    adaylar.sort()
    print(f"aday sayisi (verim>=4): {len(adaylar)}")
    print("hisse | gecen ex | tahmini ex | verim% | alim k=20 | alim k=40")
    for pred, s, t, v in adaylar:
        a20 = pred - pd.offsets.BDay(21)
        a40 = pred - pd.offsets.BDay(41)
        print(f"{s:6s} {t.date()} {pred.date()} {v:5.1f} {a20.date()} {a40.date()}")


if __name__ == "__main__":
    main()
