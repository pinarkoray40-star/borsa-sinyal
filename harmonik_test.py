"""Harmonik formasyon testi (sadece alış yönlü) - 15 dk, 4 saat, günlük.

Geleceği görmez: dip, sağında 2 mum kapandıktan sonra bilinir; giriş ondan sonra aranır.
Giriş = D + 0.1*(C-D), stop = D - 0.1*(C-D), hedefler = D + (0.382 / 0.618 / 1.0)*(C-D)
"""
import numpy as np
import pandas as pd

TOL = 0.08                 # oran hata payı
LEFTS = (3, 5, 8, 13)      # zigzag sol uzunlukları
RIGHT = 2                  # dibin onayı için mum sayısı
BEKLE = 20                 # giriş tetiklenmesi için azami mum
TUT = 60                   # azami tutma (mum)
MALIYET = 0.8              # % alım + satım
HEDEF = (0.382, 0.618, 1.0)

# XAB, ABC, BCD, XAD aralıkları
KLASIK = {
    "Gartley":   ((.618, .618), (.382, .886), (1.13, 1.618), (.786, .786)),
    "Bat":       ((.382, .5),   (.382, .886), (1.618, 2.618), (.886, .886)),
    "Butterfly": ((.786, .786), (.382, .886), (1.618, 2.24), (1.27, 1.27)),
    "Crab":      ((.382, .618), (.382, .886), (2.24, 3.618), (1.618, 1.618)),
    "DeepCrab":  ((.886, .886), (.382, .886), (2.0, 3.618), (1.618, 1.618)),
    "Shark":     ((.382, .618), (1.13, 1.618), (1.618, 2.24), (.886, 1.13)),
}


def ters(p):
    b, c, d, e = p
    f = lambda r: (1 / r[1], 1 / r[0])
    return (f(d), f(c), f(b), f(e))


KALIP = dict(KLASIK)
KALIP.update({"Anti " + k: ters(v) for k, v in KLASIK.items()})


def icinde(x, r):
    return r[0] * (1 - TOL) <= x <= r[1] * (1 + TOL)


def formasyon(x, a, b, c, d):
    if not (a > x and b < a and c > b and d < c):
        return None
    xab = (a - b) / (a - x)
    abc = (c - b) / (a - b)
    bcd = (c - d) / (c - b)
    xad = (a - d) / (a - x)
    for ad, (p, q, r, s) in KALIP.items():
        if icinde(xab, p) and icinde(abc, q) and icinde(bcd, r) and icinde(xad, s):
            return ad
    # Cypher: D, XC hareketinin 0.786 geri çekilmesi
    if (icinde(xab, (.382, .618)) and icinde((c - x) / (a - x), (1.272, 1.414))
            and c > x and icinde((c - d) / (c - x), (.786, .786))):
        return "Cypher"
    return None


def sinyaller(h, l):
    """(onay mumu, formasyon, D mumu, C fiyatı, D fiyatı)"""
    n = len(h)
    out = {}
    for L in LEFTS:
        piv = []  # [mum, fiyat, tip]  tip: 1 tepe, -1 dip
        for t in range(L + RIGHT, n):
            i = t - RIGHT
            yeni = []
            if h[i] >= h[i - L:t + 1].max():
                yeni.append([i, h[i], 1])
            if l[i] <= l[i - L:t + 1].min():
                yeni.append([i, l[i], -1])
            for p in yeni:
                if piv and piv[-1][2] == p[2]:
                    if (p[1] - piv[-1][1]) * p[2] <= 0:
                        continue
                    piv[-1] = p
                else:
                    piv.append(p)
                if p[2] == -1 and len(piv) >= 5 and i not in out:
                    X, A, B, C, D = [v[1] for v in piv[-5:]]
                    ad = formasyon(X, A, B, C, D)
                    if ad:
                        out[i] = (t, ad, i, C, D)
    return sorted(out.values())


def seviyeler(c, d):
    w = c - d
    return d + .1 * w, d - .1 * w, [d + k * w for k in HEDEF]


def islem(o, h, l, c, bas, giris, stop, hedefler):
    """bas mumundan itibaren. Aynı mumda stop ve hedef varsa stop sayılır."""
    n = len(c)
    g = None
    for j in range(bas, min(bas + BEKLE, n)):
        if o[j] <= stop:
            return {"durum": "iptal"}
        if h[j] >= giris:
            fiyat = max(o[j], giris)
            if fiyat >= hedefler[0]:
                return {"durum": "iptal"}
            g = j
            break
        if l[j] <= stop:
            return {"durum": "iptal"}
    if g is None:
        return {"durum": "bekliyor" if bas + BEKLE > n else "iptal"}

    r = lambda px: (px / fiyat - 1) * 100
    tut = 0              # kaç hedef tuttu
    son = None           # çıkış fiyatı (ilk stop / süre)
    s3, kalan, parca = stop, 3, 0.0   # kademeli: 1/3 + 1/3 + 1/3
    bitti = False
    for j in range(g, min(g + TUT, n)):
        # giriş mumunda sıra bilinmez: dip stopa değdiyse stop say
        if son is None and l[j] <= stop:
            son = min(o[j], stop) if j > g else stop
        if kalan and l[j] <= s3:
            px = min(o[j], s3) if j > g else s3
            parca += kalan * r(px)
            kalan = 0
        if son is None:
            while tut < 3 and h[j] >= hedefler[tut]:
                tut += 1
        if kalan and j > g:
            while kalan and h[j] >= hedefler[3 - kalan]:
                parca += r(hedefler[3 - kalan])
                kalan -= 1
                s3 = max(s3, fiyat)
        if (son is not None or tut == 3) and not kalan:
            bitti = True
            break
    acik = not bitti and g + TUT > n
    bitis = c[min(g + TUT, n) - 1]
    if kalan:
        parca += kalan * r(bitis)

    def hepsi(k):  # tamamını k. hedefte sat
        if tut >= k:
            return r(hedefler[k - 1])
        return r(son if son is not None else bitis)

    return {"durum": "acik" if acik else "kapandi", "giris_mum": g, "giris": fiyat,
            "T1": tut >= 1, "T2": tut >= 2, "T3": tut >= 3, "stop_oldu": son is not None,
            "hepsi_T1": hepsi(1) - MALIYET, "hepsi_T2": hepsi(2) - MALIYET,
            "kademeli": parca / 3 - MALIYET}


def tara(df, hisse, periyot, rng):
    o, h, l, c = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
    sat, kiyas = [], []
    for t, ad, i, C, D in sinyaller(h, l):
        giris, stop, hd = seviyeler(C, D)
        if stop <= 0:
            continue
        s = islem(o, h, l, c, t + 1, giris, stop, hd)
        kayit = {"hisse": hisse, "periyot": periyot, "formasyon": ad,
                 "tarih": df.index[t], "giris_seviye": round(giris, 2),
                 "stop": round(stop, 2), "T1_fiyat": round(hd[0], 2),
                 "T2_fiyat": round(hd[1], 2), "T3_fiyat": round(hd[2], 2),
                 "son_fiyat": round(c[-1], 2)}
        kayit.update(s)
        sat.append(kayit)
        if s["durum"] != "kapandi":
            continue
        # kıyas: aynı hissede rastgele an, aynı uzaklıkta stop ve hedefler
        for _ in range(5):
            j = int(rng.integers(20, max(21, len(c) - TUT)))
            if j >= len(c) - 1:
                continue
            k = o[j] / s["giris"]
            x = islem(o, h, l, c, j, o[j], stop * k, [v * k for v in hd])
            if x["durum"] == "kapandi":
                x["periyot"] = periyot
                kiyas.append(x)
    return sat, kiyas


def dort_saat(df):
    g = [df.index.date, np.where(df.index.hour < 14, 10, 14)]
    y = df.groupby(g).agg({"Open": "first", "High": "max", "Low": "min", "Close": "last"})
    y.index = [pd.Timestamp(d) + pd.Timedelta(hours=int(s)) for d, s in y.index]
    return y


def indir(semboller, **kw):
    import yfinance as yf
    for k in range(0, len(semboller), 50):
        grup = semboller[k:k + 50]
        try:
            v = yf.download([s + ".IS" for s in grup], group_by="ticker", auto_adjust=True,
                            progress=False, threads=True, **kw)
        except Exception as e:
            print("indirme hatasi:", e)
            continue
        for s in grup:
            try:
                d = v[s + ".IS"][["Open", "High", "Low", "Close"]].dropna()
            except KeyError:
                continue
            if len(d) < 100:
                continue
            if d.index.tz is not None:
                d.index = d.index.tz_convert("Europe/Istanbul").tz_localize(None)
            yield s, d


def satir(ad, x):
    print(f"{ad:<16} n={len(x):<6} T1 %{x.T1.mean()*100:4.0f}  T2 %{x.T2.mean()*100:4.0f}  "
          f"T3 %{x.T3.mean()*100:4.0f}  stop %{x.stop_oldu.mean()*100:4.0f} | net ort: "
          f"T1'de sat {x.hepsi_T1.mean():+.2f}  T2'de sat {x.hepsi_T2.mean():+.2f}  "
          f"kademeli {x.kademeli.mean():+.2f}")


def main():
    with open("bist_symbols.txt", encoding="utf-8") as f:
        semboller = [s.split("#")[0].strip().upper().replace(".IS", "") for s in f]
    semboller = [s for s in semboller if s]
    rng = np.random.default_rng(1)
    sat, kiyas = [], []
    isler = [("gunluk", dict(period="5y", interval="1d"), None),
             ("4saat", dict(period="730d", interval="1h"), dort_saat),
             ("15dk", dict(period="60d", interval="15m"), None)]
    for periyot, kw, cevir in isler:
        adet = 0
        for hisse, df in indir(semboller, **kw):
            if cevir:
                df = cevir(df)
            a, b = tara(df, hisse, periyot, rng)
            sat += a
            kiyas += b
            adet += 1
        print(periyot, "hisse:", adet)

    s = pd.DataFrame(sat)
    k = pd.DataFrame(kiyas)
    if s.empty or "T1" not in s:
        print("Sinyal yok")
        return
    s.to_csv("harmonik_sinyaller.csv", index=False)
    kapali = s[s.durum == "kapandi"].copy()
    kapali[["T1", "T2", "T3", "stop_oldu"]] = kapali[["T1", "T2", "T3", "stop_oldu"]].astype(bool)
    for p in ("gunluk", "4saat", "15dk"):
        x = kapali[kapali.periyot == p].sort_values("tarih")
        if x.empty:
            continue
        print(f"\n===== {p} =====")
        satir("SINYAL", x)
        satir("RASTGELE", k[k.periyot == p].astype({"T1": bool, "T2": bool, "T3": bool, "stop_oldu": bool}))
        satir("ilk yari", x.iloc[:len(x) // 2])
        satir("ikinci yari", x.iloc[len(x) // 2:])
        for ad, grup in x.groupby("formasyon"):
            if len(grup) >= 30:
                satir(ad, grup)

    print("\n===== GUNCEL (giris bekleyen / acik) =====")
    g = s[s.durum.isin(["bekliyor", "acik"])].sort_values("tarih", ascending=False)
    for p in ("gunluk", "4saat", "15dk"):
        print("\n--", p)
        for _, r in g[g.periyot == p].head(25).iterrows():
            print(f"{r.hisse:<6} {r.durum:<8} {r.formasyon:<14} {r.tarih:%d.%m %H:%M} "
                  f"giris {r.giris_seviye} stop {r.stop} hedef {r.T1_fiyat}/{r.T2_fiyat}/{r.T3_fiyat} "
                  f"son {r.son_fiyat}")


if __name__ == "__main__":
    main()
