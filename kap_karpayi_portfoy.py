"""KAP kar payi portfoy simulasyonu (BIST).

kap_karpayi_test.py'deki sinyalin uygulanabilir halini olcer:
  Sinyal : ilk nakit kar payi duyurusunda verim >= V ve ex'e >= L gun var
  Giris  : duyuru sonrasi ilk islem gunu kapanis (E1)
  Cikis  : ex gunundan bir onceki kapanis
Portfoy: sermaye N esit dilime bolunur. Her dilim bos ise o gunun sinyallerinden (verimi en
yuksek once) birini alir, ex-1'de satar. Dolu dilim yoksa sinyal atlanir. Bos dilim nakitte durur.
Maliyet: gidis-donus %0,8 (her yon %0,4).
Kiyas: XU100 ayni donem, XU100 ayni maruziyetle (gunluk portfoy maruziyeti x XU100 getirisi),
alfa = maruziyet basina yillik fazla getiri (%),
plasebo (ayni giris/cikis gunleri, her olay icin rastgele baska hisse, 100 cekilis: ayni maruziyet takvimi).
Verim: duyuru tutari (yfinance ile dogrulanmis, bolunme duzeltmeli) / giris fiyati.
Yatirim tavsiyesi degildir.
"""
import sys

import numpy as np
import pandas as pd
import yfinance as yf

import kap_karpayi_test as kt

MALIYET_YON = kt.MALIYET / 200.0
NLER = [5, 10, 20]
FILTRELER = [("v>=3 L>=20", 3, 20), ("v>=4 L>=20", 4, 20), ("v>=6 L>=20", 6, 20)]
PLASEBO_N = 100
RNG = np.random.default_rng(11)


def olay_listesi(f, gunler, V, kol, yfd):
    ev = []
    for _, r in f.iterrows():
        s = r["kod"]
        if s not in kol:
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
        a, ok = float(r["brut_tl"]), False
        d = yfd.get(s)
        if d is not None:
            yakin = d[(d.index >= ex - pd.Timedelta(days=10)) & (d.index <= ex + pd.Timedelta(days=10))]
            for t, v in yakin.items():
                if 0.02 <= v / a <= 1.5:
                    a, ok = float(v), True
                    break
        verim = a / p0 * 100
        if verim > 40 or not ok:
            continue
        ev.append(dict(s=s, j=j, e=i_e1, x=cikis, verim=verim, lead=int(r["lead"]), ann=r["ann"]))
    return ev


def simule(ev, n, V, bas, son):
    """Gunluk portfoy degeri (baslangic 1.0), maruziyet orani, islem ve atlanan sayisi."""
    giris = {}
    for k, o in enumerate(ev):
        giris.setdefault(o["e"], []).append(k)
    kasa = np.ones(n) / n          # her dilimin nakit degeri
    poz = [None] * n               # (olay k, adet)
    deger = np.zeros(son - bas + 1)
    maruz = np.zeros(son - bas + 1)
    islem, atlanan = 0, 0
    for d in range(bas, son + 1):
        # cikislar
        for i in range(n):
            if poz[i] is not None:
                k, adet = poz[i]
                if ev[k]["x"] == d:
                    kasa[i] = adet * V[d, ev[k]["j"]] * (1 - MALIYET_YON)
                    poz[i] = None
        # girisler
        adaylar = sorted(giris.get(d, []), key=lambda k: -ev[k]["verim"])
        for k in adaylar:
            bos = [i for i in range(n) if poz[i] is None]
            if not bos:
                atlanan += 1
                continue
            i = bos[0]
            p = V[d, ev[k]["j"]]
            poz[i] = (k, kasa[i] * (1 - MALIYET_YON) / p)
            kasa[i] = 0.0
            islem += 1
        toplam, dolu = 0.0, 0.0
        for i in range(n):
            if poz[i] is None:
                toplam += kasa[i]
            else:
                k, adet = poz[i]
                v = adet * V[d, ev[k]["j"]]
                toplam += v
                dolu += v
        deger[d - bas] = toplam
        maruz[d - bas] = dolu / toplam if toplam > 0 else 0.0
    return deger, maruz, islem, atlanan


def metrik(deger, gun_sayisi):
    toplam = (deger[-1] / deger[0] - 1) * 100
    yil = gun_sayisi / 252.0
    yillik = ((deger[-1] / deger[0]) ** (1 / yil) - 1) * 100 if yil > 0 and deger[-1] > 0 else np.nan
    tepe = np.maximum.accumulate(deger)
    mdd = ((deger / tepe) - 1).min() * 100
    return toplam, yillik, mdd


def alfa(deger, maruz, xr):
    """Maruziyet basina yillik fazla getiri (%): gunluk (portfoy - maruziyet x XU100) toplami / maruz gun."""
    gunluk = np.diff(deger) / deger[:-1]
    m = maruz[:-1]
    if m.sum() <= 0:
        return np.nan
    return (gunluk - m * xr).sum() / m.sum() * 252 * 100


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
    ev_tum = olay_listesi(f, gunler, V, kol, yfd)
    print("dogrulanmis olay:", len(ev_tum))

    for ad, vmin, lmin in FILTRELER:
        ev = [o for o in ev_tum if o["verim"] >= vmin and o["lead"] >= lmin]
        ev.sort(key=lambda o: o["e"])
        if len(ev) < 20:
            print(f"\n### {ad}: olay az ({len(ev)})")
            continue
        bas = min(o["e"] for o in ev) - 1
        son = max(o["x"] for o in ev)
        ng = son - bas
        xu_get = (xuv[son] / xuv[bas] - 1) * 100
        evren_oran = V[son] / V[bas] - 1
        evren_get = np.nanmean(evren_oran[np.isfinite(evren_oran)]) * 100
        print(f"\n################ {ad}  olay {len(ev)}  donem {gunler[bas].date()} - {gunler[son].date()} "
              f"({ng} gun)  XU100 {xu_get:+.0f}%  evren(esit agirlik, al-tut) {evren_get:+.0f}%")
        xr = np.diff(xuv[bas:son + 1]) / xuv[bas:son]
        for n in NLER:
            deger, maruz, islem, atl = simule(ev, n, V, bas, son)
            t, y, dd = metrik(deger, ng)
            # ayni maruziyette XU100
            gunluk = np.diff(deger) / deger[:-1]
            bm = np.cumprod(1 + maruz[:-1] * xr)
            xm_get = (bm[-1] - 1) * 100
            al = alfa(deger, maruz, xr)
            print(f"-- N={n:2d}: toplam {t:+6.0f}%  yillik {y:+5.1f}%  maxDD {dd:5.1f}%  maruziyet {100 * maruz.mean():3.0f}%  "
                  f"islem {islem} atlanan {atl}  | ayni maruziyette XU100 {xm_get:+6.0f}%  fark {t - xm_get:+6.0f}  "
                  f"| alfa (maruziyet basina yillik) {al:+5.1f}%")
            # yil yil
            satir = []
            idx = gunler[bas:son + 1]
            for yl in sorted(set(idx.year)):
                m = np.where(idx.year == yl)[0]
                if len(m) < 5:
                    continue
                a0 = deger[max(m[0] - 1, 0)]
                a1 = deger[m[-1]]
                x0 = xuv[bas + max(m[0] - 1, 0)]
                x1 = xuv[bas + m[-1]]
                satir.append(f"{yl}: {(a1 / a0 - 1) * 100:+.0f}% (XU {(x1 / x0 - 1) * 100:+.0f}%)")
            print("   " + " | ".join(satir))
            if n == 10:
                # plasebo: giris gunu rastgele, ayni hisse ve sure
                sonuc = []
                tum_j = np.arange(V.shape[1])
                for _ in range(PLASEBO_N):
                    ev2 = []
                    for o in ev:
                        # ayni giris/cikis gunleri, rastgele baska hisse (ayni maruziyet takvimi)
                        for _ in range(20):
                            j2 = int(RNG.choice(tum_j))
                            if np.isfinite(V[o["e"], j2]) and np.isfinite(V[o["x"], j2]) and V[o["e"], j2] > 0:
                                ev2.append(dict(o, j=j2))
                                break
                    d2, m2, _, _ = simule(ev2, n, V, bas, son)
                    sonuc.append(alfa(d2, m2, xr))
                sonuc = np.array(sonuc)
                print(f"   plasebo (N=10, ayni gunlerde rastgele hisse): alfa ort {np.nanmean(sonuc):+.1f}% "
                      f"med {np.nanmedian(sonuc):+.1f}% | gercek {al:+.1f}% | plaseboda >= gercek %{100 * (sonuc >= al).mean():.0f}")

    # bugunun adaylari: CSV yalniz Subat-Temmuz kapsar
    print("\nNot: CSV Subat-Temmuz duyurularini kapsar; canli kullanim icin toplayici sezon boyunca yeniden calismali.")


if __name__ == "__main__":
    sys.exit(main())
