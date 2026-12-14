"""Klasik kirilim formasyonlari testi (gunluk, sadece alis). harmonik_test.py ayni klasorde olmali.

Kirilim: kapanis boyun cizgisinin ustune ilk kez cikar -> ertesi gun acilista alinir.
Hedefler: giris + 0.5 / 1.0 / 1.5 x formasyon yuksekligi. Stop: formasyonun son dibi.
"""
import numpy as np
import pandas as pd
import harmonik_test as ht

N = 5        # tepe/dip icin iki yandaki mum sayisi
SURE = 30    # son dipten sonra kirilim icin azami mum


def pivotlar(x, tepe):
    f = np.max if tepe else np.min
    return [i for i in range(N, len(x) - N) if x[i] == f(x[i - N:i + N + 1])]


def kirilim(c, bas, boyun, stop):
    """bas mumundan sonra boyunu ilk asan kapanis; once stop kirilirsa iptal."""
    for t in range(bas, min(bas + SURE, len(c))):
        if c[t] < stop:
            return None
        if c[t] > boyun and c[t - 1] <= boyun:
            return t
    return None


def bul(h, l, c):
    """(kirilim mumu, formasyon, stop, yukseklik)"""
    tp, dp = pivotlar(h, True), pivotlar(l, False)
    out = []

    def ekle(ad, bas, boyun, stop, yuk):
        t = kirilim(c, bas, boyun, stop)
        if t is not None and yuk > 0:
            out.append((t, ad, stop, yuk))

    # ikili dip: iki dip birbirine %3 yakin, arada en az %8 tepki, oncesinde dusus
    for a, b in zip(dp, dp[1:]):
        if 10 <= b - a <= 60 and abs(l[b] / l[a] - 1) <= .03:
            boyun, dip = h[a:b + 1].max(), min(l[a], l[b])
            if boyun / dip >= 1.08 and a >= 40 and h[a - 40:a].max() / l[a] >= 1.15:
                ekle("Ikili dip", b + N, boyun, dip, boyun - dip)

    # ters omuz-bas-omuz: ortadaki dip en derin, omuzlar %5 yakin
    for a, b, d in zip(dp, dp[1:], dp[2:]):
        if d - a <= 120 and l[b] < min(l[a], l[d]) * .97 and abs(l[d] / l[a] - 1) <= .05:
            boyun = max(h[a:b + 1].max(), h[b:d + 1].max())
            ekle("Ters OBO", d + N, boyun, l[d], boyun - l[b])

    # yukselen ucgen: iki tepe %2 yakin, aradaki ve sonraki dip yukseliyor
    for a, b in zip(tp, tp[1:]):
        if 10 <= b - a <= 60 and abs(h[b] / h[a] - 1) <= .02:
            onceki = [i for i in dp if a < i < b]
            sonraki = [i for i in dp if b < i <= b + SURE]
            if onceki and sonraki and l[sonraki[0]] > l[onceki[-1]] * 1.02:
                boyun = max(h[a], h[b])
                ekle("Yukselen ucgen", sonraki[0] + N, boyun, l[sonraki[0]],
                     boyun - l[onceki[-1]])

    # bayrak: 15 gunde en az %25 yukselis, sonra 5-15 gun sig geri cekilme
    son = -99
    for t in range(40, len(c)):
        for k in range(5, 16):
            p = t - k
            if p - 15 < 0 or h[p] < h[p - 15:t].max():
                continue
            taban = l[p - 15:p].min()
            dip = l[p + 1:t].min()
            boyun = h[p + 1:t].max()
            if (h[p] / taban >= 1.25 and dip >= h[p] - .5 * (h[p] - taban)
                    and c[t] > boyun and c[t - 1] <= boyun and t - son > 10):
                out.append((t, "Bayrak", dip, h[p] - taban))
                son = t
            break

    # fincan-kulp: %12-35 derin canak, sag kenar sol kenara %5 yakin, sig kulp
    for a in tp:
        for b in tp:
            if not 30 <= b - a <= 150 or abs(h[b] / h[a] - 1) > .05:
                continue
            seg = l[a:b + 1]
            dip = seg.min()
            yer = seg.argmin() / (b - a)
            derin = 1 - dip / h[a]
            if not (.12 <= derin <= .35 and .25 <= yer <= .75) or h[a + 1:b].max() > h[a] * 1.02:
                continue
            boyun = h[b]
            t = next((t for t in range(b + N, min(b + SURE, len(c)))
                      if c[t] > boyun and c[t - 1] <= boyun), None)
            if t is not None:
                kulp = l[b + 1:t].min()
                if kulp >= h[b] - .5 * (h[b] - dip):
                    out.append((t, "Fincan kulp", kulp, h[a] - dip))
            break

    tekil, gorulen = [], set()
    for s in sorted(out):
        if (s[0], s[1]) not in gorulen:
            gorulen.add((s[0], s[1]))
            tekil.append(s)
    return tekil


def tara(df, hisse, rng):
    o, h, l, c = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
    sat, kiyas = [], []
    for t, ad, stop, yuk in bul(h, l, c):
        kayit = {"hisse": hisse, "formasyon": ad, "tarih": df.index[t],
                 "stop": round(stop, 2), "son_fiyat": round(c[-1], 2)}
        if t + 1 >= len(c):  # bugun kirdi, yarin acilista alinacak
            giris = c[t]
            kayit["durum"] = "bekliyor"
        else:
            giris = o[t + 1]
        hd = [giris + k * yuk for k in (.5, 1.0, 1.5)]
        kayit.update({"giris_seviye": round(giris, 2), "T1_fiyat": round(hd[0], 2),
                      "T2_fiyat": round(hd[1], 2), "T3_fiyat": round(hd[2], 2)})
        if "durum" not in kayit:
            kayit.update(ht.islem(o, h, l, c, t + 1, giris, stop, hd))
        sat.append(kayit)
        if kayit["durum"] != "kapandi":
            continue
        for _ in range(5):
            j = int(rng.integers(20, max(21, len(c) - ht.TUT)))
            if j >= len(c) - 1:
                continue
            k = o[j] / kayit["giris"]
            x = ht.islem(o, h, l, c, j, o[j], stop * k, [v * k for v in hd])
            if x["durum"] == "kapandi":
                x["formasyon"] = ad
                kiyas.append(x)
    return sat, kiyas


def main():
    with open("bist_symbols.txt", encoding="utf-8") as f:
        semboller = [s.split("#")[0].strip().upper().replace(".IS", "") for s in f]
    semboller = [s for s in semboller if s]
    rng = np.random.default_rng(1)
    sat, kiyas = [], []
    for hisse, df in ht.indir(semboller, period="5y", interval="1d"):
        a, b = tara(df, hisse, rng)
        sat += a
        kiyas += b
    s, k = pd.DataFrame(sat), pd.DataFrame(kiyas)
    if s.empty or "T1" not in s:
        print("Sinyal yok")
        return
    s.to_csv("formasyon_sinyaller.csv", index=False)
    kolon = ["T1", "T2", "T3", "stop_oldu"]
    x = s[s.durum == "kapandi"].copy()
    x[kolon] = x[kolon].astype(bool)
    k[kolon] = k[kolon].astype(bool)

    print("\n===== GUNCEL =====")
    g = s[s.durum.isin(["bekliyor", "acik"])].sort_values("tarih", ascending=False)
    for _, r in g.head(30).iterrows():
        print(f"{r.hisse:<6} {r.durum:<8} {r.formasyon:<15} {r.tarih:%d.%m} giris {r.giris_seviye} "
              f"stop {r.stop} hedef {r.T1_fiyat}/{r.T2_fiyat}/{r.T3_fiyat} son {r.son_fiyat}")

    # sonuc en altta: logun sonunda gorunsun
    for ad, grup in x.groupby("formasyon"):
        grup = grup.sort_values("tarih")
        print(f"\n===== {ad} =====")
        ht.satir("SINYAL", grup)
        ht.satir("RASTGELE", k[k.formasyon == ad])
        ht.satir("ilk yari", grup.iloc[:len(grup) // 2])
        ht.satir("ikinci yari", grup.iloc[len(grup) // 2:])


if __name__ == "__main__":
    main()
