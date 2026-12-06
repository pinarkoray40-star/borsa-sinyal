"""Temettu testi (BIST).

Soru: Temettu (kar payi) dagitim gunu (ex-date) oncesi ya da sonrasi alim kazandiriyor mu?

Stratejiler (hepsi kapanis fiyati, maliyet %0,8, kiyas XU100 ve ayni gunlerde tum evren ortalamasi):
  A  ex-gunden k gun once al, ex-gunden 1 gun once sat (temettu almadan; "temettu oncesi yukselis")
  B  ex-gunden k gun once al, ex-gun kapanisinda sat, temettuyu %10 stopajla ekle (temettuyu alir)
  C  ex-gun kapanisinda al, h gun sonra sat ("temettu sonrasi toparlanma")
Kovalar: temettu verimi (temettu / ex-gunden onceki kapanis): <1, 1-2, 2-4, 4+ (%)
Yarilar: Y1 = olaylarin ilk yarisi, Y2 = ikinci yarisi
Veri: yfinance, 5 yil, Close (bolunme/bedelsize duzeltilmis, temettuye duzeltilmemis)
"""
import re
import numpy as np
import pandas as pd
import yfinance as yf

MALIYET = 0.8
STOPAJ = 0.10
KS = [20, 10, 5, 1]
HS = [5, 20, 60]
KOVALAR = [("<1", 0, 1), ("1-2", 1, 2), ("2-4", 2, 4), ("4+", 4, 1000)]


def sembol_oku():
    ham = open("bist_symbols.txt", encoding="utf-8").read()
    out = []
    for x in re.split(r"[\s,;]+", ham):
        x = x.strip().upper().replace(".IS", "")
        if x and re.fullmatch(r"[A-Z0-9]{3,6}", x):
            out.append(x)
    return sorted(set(out))


def gunle(idx):
    idx = pd.DatetimeIndex(idx)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    return idx.normalize()


def indir(semboller):
    fiyat = {}
    for i in range(0, len(semboller), 40):
        grup = semboller[i:i + 40]
        try:
            df = yf.download([s + ".IS" for s in grup], period="5y", interval="1d",
                             auto_adjust=False, progress=False, group_by="ticker",
                             threads=True)
        except Exception as e:
            print("indirme hatasi", i, e)
            continue
        for s in grup:
            try:
                c = df[s + ".IS"]["Close"].dropna()
                if len(c) > 100:
                    c.index = gunle(c.index)
                    fiyat[s] = c[~c.index.duplicated()]
            except Exception:
                pass
        print("fiyat indirildi", min(i + 40, len(semboller)), "/", len(semboller))
    return fiyat


def temettuler(fiyat):
    ev = []
    for n, s in enumerate(fiyat):
        try:
            d = yf.Ticker(s + ".IS").dividends
        except Exception:
            continue
        if d is None or len(d) == 0:
            continue
        d.index = gunle(d.index)
        for t, a in d.items():
            if a > 0:
                ev.append((s, t, float(a)))
        if (n + 1) % 100 == 0:
            print("temettu cekildi", n + 1, "/", len(fiyat))
    return ev


def satir(ad, net, fxu, fev, y1, y2):
    net, fxu, fev = map(lambda v: np.array(v, dtype=float), (net, fxu, fev))
    if len(net) < 10:
        return f"{ad:10s} n={len(net)} (az)"
    se = fev.std(ddof=1)
    t = fev.mean() / (se / np.sqrt(len(fev))) if se > 0 else 0
    return (f"{ad:10s} n={len(net):4d} net ort {net.mean():+5.1f} med {np.median(net):+5.1f} "
            f"kaz %{100 * (net > 0).mean():2.0f} | XU100 fark {fxu.mean():+5.1f} "
            f"| evren fark ort {fev.mean():+5.1f} med {np.median(fev):+5.1f} t={t:4.1f} "
            f"| Y1 {np.mean(y1) if y1 else float('nan'):+5.1f} Y2 {np.mean(y2) if y2 else float('nan'):+5.1f}")


def main():
    semboller = sembol_oku()
    fiyat = indir(semboller)
    xu = yf.download("XU100.IS", period="5y", interval="1d", auto_adjust=False,
                     progress=False)["Close"]
    if isinstance(xu, pd.DataFrame):
        xu = xu.iloc[:, 0]
    xu = xu.dropna()
    xu.index = gunle(xu.index)

    tum = pd.DataFrame(fiyat).sort_index()
    gunler = tum.index
    V = tum.values
    xuv = xu.reindex(gunler).ffill().values
    kol = {s: i for i, s in enumerate(tum.columns)}
    print("hisse", len(fiyat), "gun", len(gunler), gunler[0].date(), "-", gunler[-1].date())

    ev = temettuler(fiyat)
    print("ham temettu olayi:", len(ev))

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
    print("islenen temettu olayi:", len(olay))
    if len(olay) < 50:
        print("olay az, bitti")
        return
    olay.sort(key=lambda o: o["t"])
    orta = olay[len(olay) // 2]["t"]
    print("yari sinirI:", orta.date())

    onbellek = {}

    def evren(e, x):
        k = (e, x)
        if k not in onbellek:
            r = (V[x] / V[e] - 1) * 100
            r = r[np.isfinite(r)]
            r = r[(r > -99) & (r < 1000)]
            onbellek[k] = float(r.mean()) if len(r) else np.nan
        return onbellek[k]

    def hesapla(o, e, x, temettu_ekle):
        j = o["j"]
        pe, px = V[e, j], V[x, j]
        if not (np.isfinite(pe) and np.isfinite(px)) or pe <= 0:
            return None
        r = (px / pe - 1) * 100 - MALIYET
        if temettu_ekle:
            r += o["a"] / pe * 100 * (1 - STOPAJ)
        rx = (xuv[x] / xuv[e] - 1) * 100 if np.isfinite(xuv[e]) and np.isfinite(xuv[x]) else np.nan
        re_ = evren(e, x)
        if not (np.isfinite(rx) and np.isfinite(re_)):
            return None
        return r, r - rx, r - re_

    stratejiler = []
    for k in KS:
        stratejiler.append((f"A k={k}", lambda o, k=k: (o["i"] - k - 1, o["i"] - 2, False)))
        stratejiler.append((f"B k={k}", lambda o, k=k: (o["i"] - k - 1, o["i"], True)))
    for h in HS:
        stratejiler.append((f"C h={h}", lambda o, h=h: (o["i"], min(o["i"] + h, len(gunler) - 1), False)))

    for ad, fn in stratejiler:
        print(f"\n== {ad} ==")
        for kn, lo, hi in [("TUMU", 0, 1000)] + KOVALAR:
            net, fxu, fev, y1, y2 = [], [], [], [], []
            for o in olay:
                if not (lo <= o["verim"] < hi):
                    continue
                e, x, te = fn(o)
                if e < 0 or x <= e:
                    continue
                r = hesapla(o, e, x, te)
                if r is None:
                    continue
                net.append(r[0]); fxu.append(r[1]); fev.append(r[2])
                (y1 if o["t"] <= orta else y2).append(r[2])
            print(satir("verim " + kn, net, fxu, fev, y1, y2))

    # son 30 gunun yaklasan/yeni temettu olaylari (bilgi)
    print("\n== SON 20 TEMETTU OLAYI ==")
    for o in olay[-20:]:
        print(f"  {o['s']} {o['t'].date()} verim %{o['verim']:.1f}")


if __name__ == "__main__":
    main()
