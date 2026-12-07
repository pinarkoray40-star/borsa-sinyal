"""KAP kar payi sinyali: likidite / kapasite kontrolu.

Soru: portfoy3'teki sonuc (B seti, verim >= %3/4/6, ex'e >= 20 gun) hangi portfoy buyuklugune
kadar uygulanabilir? Pozisyon, hissenin gunluk islem hacminin buyuk bir kismini tutarsa giris/cikis
fiyati kayar ya da hic yapilamaz.

Olcu: ADV = giris gununden onceki 20 islem gununun medyan TL hacmi (hacim x kapanis; gunun kendisi
dahil degil, bakis sizintisi yok). Katilim = pozisyon TL / ADV.
Pozisyon = portfoy buyuklugu S / N (baslangic dilimi; dilimler getiriyle buyudugu icin kabaca).
Yahoo hacmi bolunmeyle uyumlu mu: bolunme olan hisselerde bolunme oncesi/sonrasi medyan hacim orani
olculur; hacim duzeltilmemisse fiyat bolunme carpaniyla geri carpilir (otomatik).
Senaryolar: katilim tavani %5 ve %10 (tavani asan olay atlanir, dilim XU100'de kalir),
tavansiz. Hisse maliyeti her yon %0,4 ve %1,0, XU100 gecis %0,1.
Cikis likiditesi: ex-1 gunundeki medyan ADV'ye de bakilir (min(giris, cikis) kullanilir).
Yatirim tavsiyesi degildir.
"""
import sys

import numpy as np
import pandas as pd
import yfinance as yf

import kap_karpayi_portfoy2 as p2
import kap_karpayi_portfoy3 as p3
import kap_karpayi_test as kt

NLER = [10]
FILTRELER = [("v>=3 L>=20", 3, 20), ("v>=4 L>=20", 4, 20), ("v>=6 L>=20", 6, 20)]
BUYUKLUKLER = [1e6, 5e6, 20e6, 100e6]            # portfoy buyuklugu (TL)
TAVANLAR = [0.05, 0.10, None]                     # katilim tavani
HISSE_YONLER = [0.004, 0.010]
XU_YON = 0.001
PENCERE = 20


def indir_cv(semboller):
    kap, hac = {}, {}
    for i in range(0, len(semboller), 40):
        grup = semboller[i:i + 40]
        try:
            df = yf.download([s + ".IS" for s in grup], period="5y", interval="1d",
                             auto_adjust=False, progress=False, group_by="ticker", threads=True)
        except Exception as e:
            print("indirme hatasi", i, e)
            continue
        for s in grup:
            try:
                c = df[s + ".IS"]["Close"].dropna()
                v = df[s + ".IS"]["Volume"]
                if len(c) > 100:
                    c.index = kt.gunle(c.index)
                    v.index = kt.gunle(v.index)
                    kap[s] = c[~c.index.duplicated()]
                    hac[s] = v[~v.index.duplicated()]
            except Exception:
                pass
        print("fiyat+hacim indirildi", min(i + 40, len(semboller)), "/", len(semboller))
    return kap, hac


def hacim_duzeltmesi_testi(spl, hac, gunler):
    """Bolunme sonrasi/oncesi medyan hacim orani; duzeltilmemisse ~carpan, duzeltilmisse ~1; esik: carpanin geometrik ortasi."""
    oran = []
    for s, sp in spl.items():
        if s not in hac:
            continue
        v = hac[s].reindex(gunler)
        for t, c in sp.items():
            i = int(gunler.searchsorted(t))
            if i < 25 or i > len(gunler) - 25 or c < 1.5:
                continue
            once = np.nanmedian(v.values[i - 22:i - 2])
            sonra = np.nanmedian(v.values[i + 2:i + 22])
            if once and np.isfinite(once) and once > 0 and np.isfinite(sonra):
                oran.append((sonra / once, c))
    if len(oran) < 5:
        print("hacim duzeltme testi: yeterli bolunme yok, hacim duzeltilmis varsayildi")
        return False
    r = np.array([x[0] for x in oran])
    c = np.array([x[1] for x in oran])
    medr, medc = np.median(r), np.median(c)
    duzeltilmemis = medr > np.sqrt(medc)
    print(f"hacim duzeltme testi: {len(oran)} bolunme, medyan hacim orani (sonra/once) {medr:.2f}, "
          f"medyan carpan {medc:.2f} -> hacim {'DUZELTILMEMIS (fiyat bolunme carpaniyla geri carpilir)' if duzeltilmemis else 'duzeltilmis'}")
    return duzeltilmemis


def adv_hesapla(ev, gunler, V, H, spl, kol_ad, duz_yok):
    for o in ev:
        s = kol_ad[o["j"]]
        def adv(i):
            a, b = max(i - PENCERE, 0), i
            c = V[a:b, o["j"]]
            h = H[a:b, o["j"]]
            if duz_yok:
                carp = np.array([p3.faktor(spl, s, gunler[k]) for k in range(a, b)])
                c = c * carp
            t = c * h
            t = t[np.isfinite(t) & (t > 0)]
            return float(np.median(t)) if len(t) >= 8 else np.nan
        o["adv_g"] = adv(o["e"])
        o["adv_c"] = adv(o["x"])
        o["adv"] = np.nanmin([o["adv_g"], o["adv_c"]]) if np.isfinite(o["adv_g"]) or np.isfinite(o["adv_c"]) else np.nan


def katilim_tablosu(ev, n):
    print(f"-- katilim dagilimi (pozisyon = S/{n}; ADV = min(giris, cikis) 20 gun medyan TL hacim)")
    adv = np.array([o["adv"] for o in ev], dtype=float)
    ok = adv[np.isfinite(adv)]
    print(f"   ADV (TL) olay {len(ok)}/{len(ev)}: medyan {np.median(ok) / 1e6:.1f} milyon, "
          f"%25 {np.percentile(ok, 25) / 1e6:.1f} milyon, %10 {np.percentile(ok, 10) / 1e6:.1f} milyon")
    for S in BUYUKLUKLER:
        poz = S / n
        k = poz / ok
        print(f"   S={S / 1e6:5.0f} milyon TL (pozisyon {poz / 1e6:5.2f} milyon): katilim medyan %{100 * np.median(k):5.1f} | "
              f"<=%5 olan olay %{100 * (k <= 0.05).mean():3.0f} | <=%10 %{100 * (k <= 0.10).mean():3.0f} | "
              f"<=%20 %{100 * (k <= 0.20).mean():3.0f}")


def main():
    f = kt.olaylari_oku()
    semboller = sorted(set(f["kod"]))
    fiyat, hacim = indir_cv(semboller)
    xu = yf.download("XU100.IS", period="5y", interval="1d", auto_adjust=False, progress=False)["Close"]
    if isinstance(xu, pd.DataFrame):
        xu = xu.iloc[:, 0]
    xu = xu.dropna()
    xu.index = kt.gunle(xu.index)
    tum = pd.DataFrame(fiyat).sort_index()
    gunler = tum.index
    Vf = tum.ffill().values
    H = pd.DataFrame(hacim).reindex(index=gunler, columns=tum.columns).values
    xuv = xu.reindex(gunler).ffill().bfill().values
    kol = {s: i for i, s in enumerate(tum.columns)}
    kol_ad = {i: s for s, i in kol.items()}
    print("hisse", len(fiyat), "gun", len(gunler), gunler[0].date(), "-", gunler[-1].date())
    yfd = kt.yf_temettu(list(fiyat))
    spl = p3.splits_cek(list(fiyat))
    duz_yok = hacim_duzeltmesi_testi(spl, hacim, gunler)
    ev_tum = p3.olaylar(f, gunler, Vf, kol, yfd, spl)
    adv_hesapla(ev_tum, gunler, Vf, H, spl, kol_ad, duz_yok)
    sayi = sum(np.isfinite(o["adv"]) for o in ev_tum)
    print(f"olay {len(ev_tum)} | hacmi olan {sayi}")

    for ad, vmin, lmin in FILTRELER:
        evb = sorted([o for o in ev_tum if o["verim"] >= vmin and o["lead"] >= lmin], key=lambda o: o["e"])
        if len(evb) < 20:
            print(f"\n### {ad}: olay az ({len(evb)})")
            continue
        bas = min(o["e"] for o in evb) - 1
        son = max(o["x"] for o in evb)
        xd = xuv[bas:son + 1] / xuv[bas]
        xyl = p2.yillik(xd)
        print(f"\n################ {ad}  olay {len(evb)}  donem {gunler[bas].date()} - {gunler[son].date()}  "
              f"XU100 yillik {xyl:+.1f}%")
        for n in NLER:
            katilim_tablosu(evb, n)
            for hy in HISSE_YONLER:
                p2.HISSE_YON = hy
                print(f"== hisse maliyeti her yon %{hy * 100:.1f}, N={n}: XU100'e gore yillik fark (puan) | yillik getiri | atlanan olay %")
                for S in BUYUKLUKLER:
                    satir = []
                    for tavan in TAVANLAR:
                        if tavan is None:
                            ev = evb
                        else:
                            poz = S / n
                            ev = [o for o in evb if np.isfinite(o["adv"]) and poz / o["adv"] <= tavan]
                        if len(ev) < 5:
                            satir.append(f"tavan %{'-' if tavan is None else int(tavan * 100)}: olay {len(ev)} (az)")
                            continue
                        d, isl, atl = p2.simule_xu(ev, n, Vf, xuv, bas, son, XU_YON)
                        yl = p2.yillik(d)
                        atlanan = 100 * (1 - len(ev) / len(evb))
                        etiket = "tavansiz" if tavan is None else f"tavan %{int(tavan * 100)}"
                        satir.append(f"{etiket}: {yl - xyl:+5.1f} | {yl:+5.1f}% | atlanan %{atlanan:2.0f}")
                    print(f"   S={S / 1e6:5.0f} milyon: " + " || ".join(satir))
    print("\nNot: hacim Yahoo verisi; bolunme/bedelsiz donemlerinde tutarsiz olabilir. Kucuk hisselerde "
          "kayma %0,4-1,0 varsayimindan yuksek olabilir. Hisse listesi bugunun listesi.")


if __name__ == "__main__":
    sys.exit(main())
