"""KAP kar payi portfoy 3: bakis sizintisiz verim + maliyet duyarliligi.

portfoy2'de verim, yfinance'te ex tarihinde temettu gercekten odenmis olaylarla sinirliydi
(odenmesi sonradan bilinen bir sey). Burada:
  verim = KAP duyuru tutari (brut TL/pay) / giris gunu fiyati (o gunun, bolunmeden onceki fiyati)
  Yahoo kapanislari bolunme/bedelsiz duzeltmeli oldugundan fiyat, giristen sonraki bolunme
  carpanlariyla geri carpilir. yfinance temettusu sadece dogrulama icin kullanilir.
Tum duyurular dahil (temettu sonradan odenmese ya da ex degisse de); cikis duyurudaki ex-1.
Setler:
  B  tum olaylar, KAP tutariyla verim (bakis sizintisiz)  <- asil sonuc
  A  eski set (yfinance ile dogrulananlar, yfinance tutariyla verim)  <- kiyas
Hisse maliyeti her yon %0,4 ve %1,0 (kucuk hisse kayma/likidite), XU100 gecis %0,1.
Bosta dilimler XU100'de. Plasebo: ayni giris/cikis gunleri, rastgele baska hisse.
Yatirim tavsiyesi degildir.
"""
import sys

import numpy as np
import pandas as pd
import yfinance as yf

import kap_karpayi_portfoy2 as p2
import kap_karpayi_test as kt

NLER = [5, 10, 20]
FILTRELER = [("v>=3 L>=20", 3, 20), ("v>=4 L>=20", 4, 20), ("v>=6 L>=20", 6, 20)]
HISSE_YONLER = [0.004, 0.010]
XU_YON = 0.001
PLASEBO_N = 100
RNG = np.random.default_rng(31)


def splits_cek(semboller):
    out = {}
    for n, s in enumerate(semboller):
        try:
            sp = yf.Ticker(s + ".IS").splits
        except Exception:
            continue
        if sp is None or len(sp) == 0:
            continue
        sp.index = kt.gunle(sp.index)
        sp = sp[(sp > 0) & (sp != 1)]
        if len(sp):
            out[s] = sp
        if (n + 1) % 100 == 0:
            print("bolunme cekildi", n + 1, "/", len(semboller))
    return out


def faktor(spl, s, tarih):
    sp = spl.get(s)
    if sp is None:
        return 1.0
    return float(np.prod(sp[sp.index > tarih].values)) if (sp.index > tarih).any() else 1.0


def olaylar(f, gunler, V, kol, yfd, spl):
    ev = []
    fiyatsiz, uyum, uyum_n = 0, 0, 0
    for _, r in f.iterrows():
        s = r["kod"]
        if s not in kol:
            fiyatsiz += 1
            continue
        j = kol[s]
        ex = r["ex"]
        if ex > gunler[-1] or r["ann"] < gunler[0]:
            continue
        i_ex = int(gunler.searchsorted(ex, side="left"))
        cikis = i_ex - 1
        i_e1 = int(gunler.searchsorted(r["ann"], side="right"))
        if cikis - i_e1 < 2 or i_e1 >= len(gunler) - 1:
            continue
        p0 = V[i_e1, j]
        if not np.isfinite(p0) or p0 <= 0 or not np.isfinite(V[cikis, j]):
            continue
        brut = float(r["brut_tl"])
        fk = faktor(spl, s, gunler[i_e1])
        verim_b = brut / (p0 * fk) * 100
        # eski set + dogrulama
        a, ok = brut, False
        d = yfd.get(s)
        if d is not None:
            yakin = d[(d.index >= ex - pd.Timedelta(days=10)) & (d.index <= ex + pd.Timedelta(days=10))]
            for t, v in yakin.items():
                if 0.02 <= v / brut <= 1.5:
                    a, ok = float(v), True
                    break
        verim_a = a / p0 * 100
        if ok:
            uyum_n += 1
            if abs((a / brut) * fk - 1) < 0.15:
                uyum += 1
        if verim_b > 40:
            continue
        ev.append(dict(s=s, j=j, e=i_e1, x=cikis, verim=verim_b, verim_a=verim_a, ok=ok,
                       lead=int(r["lead"]), ann=r["ann"]))
    print(f"fiyati olmayan (muhtemelen delist/listede yok) duyuru: {fiyatsiz}")
    if uyum_n:
        print(f"bolunme duzeltmesi dogrulamasi: yfinance eslesen {uyum_n} olayin %{100 * uyum / uyum_n:.0f}'inde "
              f"KAP tutari x bolunme carpani = yfinance tutari (+-%15)")
    return ev


def sonuc_satiri(ad, deger, xd, islem, atl):
    yl, xyl = p2.yillik(deger), p2.yillik(xd)
    return (f"{ad}: toplam {(deger[-1] - 1) * 100:+6.0f}% yillik {yl:+5.1f}% maxDD {p2.mdd(deger):5.1f}% "
            f"islem {islem} atlanan {atl} | XU100'e gore {yl - xyl:+5.1f} puan"), yl - xyl


def main():
    f = kt.olaylari_oku()
    semboller = sorted(set(f["kod"]))
    fiyat = kt.indir(semboller)
    xu = yf.download("XU100.IS", period="5y", interval="1d", auto_adjust=False, progress=False)["Close"]
    if isinstance(xu, pd.DataFrame):
        xu = xu.iloc[:, 0]
    xu = xu.dropna()
    xu.index = kt.gunle(xu.index)
    tum = pd.DataFrame(fiyat).sort_index().ffill()
    gunler = tum.index
    V = tum.values
    xuv = xu.reindex(gunler).ffill().bfill().values
    kol = {s: i for i, s in enumerate(tum.columns)}
    print("hisse", len(fiyat), "gun", len(gunler), gunler[0].date(), "-", gunler[-1].date())
    yfd = kt.yf_temettu(list(fiyat))
    spl = splits_cek(list(fiyat))
    ev_tum = olaylar(f, gunler, V, kol, yfd, spl)
    ok_sayi = sum(o["ok"] for o in ev_tum)
    print(f"olay (bakis sizintisiz, tum): {len(ev_tum)} | eski setin dogrulanmis olayi: {ok_sayi}")
    tum_j = np.arange(V.shape[1])

    for ad, vmin, lmin in FILTRELER:
        evb = sorted([o for o in ev_tum if o["verim"] >= vmin and o["lead"] >= lmin], key=lambda o: o["e"])
        eva = sorted([dict(o, verim=o["verim_a"]) for o in ev_tum
                      if o["ok"] and o["verim_a"] >= vmin and o["lead"] >= lmin], key=lambda o: o["e"])
        if len(evb) < 20:
            print(f"\n### {ad}: olay az ({len(evb)})")
            continue
        bas = min(o["e"] for o in evb) - 1
        son = max(o["x"] for o in evb)
        xd = xuv[bas:son + 1] / xuv[bas]
        idx = gunler[bas:son + 1]
        print(f"\n################ {ad}  B olay {len(evb)} | A olay {len(eva)}  donem {gunler[bas].date()} - "
              f"{gunler[son].date()}  XU100 yillik {p2.yillik(xd):+.1f}% maxDD {p2.mdd(xd):.1f}%")
        for hy in HISSE_YONLER:
            p2.HISSE_YON = hy
            print(f"== hisse maliyeti her yon %{hy * 100:.1f} (gidis-donus %{hy * 200:.1f}), XU100 gecis %{XU_YON * 100:.1f}")
            for n in NLER:
                d, isl, atl = p2.simule_xu(evb, n, V, xuv, bas, son, XU_YON)
                satir, fark = sonuc_satiri(f"B N={n:2d}", d, xd, isl, atl)
                print(satir)
                if n == 10:
                    print("   " + p2.yil_yil(d, xd, idx))
                    if hy == HISSE_YONLER[0]:
                        sonuc = []
                        for _ in range(PLASEBO_N):
                            ev2 = []
                            for o in evb:
                                for _ in range(20):
                                    j2 = int(RNG.choice(tum_j))
                                    if np.isfinite(V[o["e"], j2]) and np.isfinite(V[o["x"], j2]) and V[o["e"], j2] > 0:
                                        ev2.append(dict(o, j=j2))
                                        break
                            d2, _, _ = p2.simule_xu(ev2, n, V, xuv, bas, son, XU_YON)
                            sonuc.append(p2.yillik(d2) - p2.yillik(xd))
                        sonuc = np.array(sonuc)
                        print(f"   plasebo (ayni gunlerde rastgele hisse): fark ort {sonuc.mean():+.1f} "
                              f"med {np.median(sonuc):+.1f} | gercek {fark:+.1f} | plaseboda >= gercek %{100 * (sonuc >= fark).mean():.0f}")
            if hy == HISSE_YONLER[0] and len(eva) >= 20:
                d, isl, atl = p2.simule_xu(eva, 10, V, xuv, bas, son, XU_YON)
                satir, _ = sonuc_satiri("A N=10 (eski set, kiyas)", d, xd, isl, atl)
                print(satir)
        # elenen olaylar: eski sette olmayanlarin tek tek getirisi (ex-1 cikis, maliyet dusuk)
        elenen = [o for o in evb if not o["ok"]]
        if elenen:
            net = []
            for o in elenen:
                p0, p1 = V[o["e"], o["j"]], V[o["x"], o["j"]]
                if np.isfinite(p0) and np.isfinite(p1) and p0 > 0:
                    net.append((p1 / p0 - 1) * 100 - kt.MALIYET)
            if net:
                print(f"   eski sette olmayan (dogrulanamayan) {len(net)} olay: net ort {np.mean(net):+.1f} "
                      f"med {np.median(net):+.1f} kaz %{100 * (np.array(net) > 0).mean():.0f}")
    print("\nNot: hisse listesi bugunun listesi (hayatta kalma yanlisligi kalir); CSV Subat-Temmuz duyurularini kapsar.")


if __name__ == "__main__":
    sys.exit(main())
