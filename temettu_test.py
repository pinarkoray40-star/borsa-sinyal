"""Halka arz sonrasi davranis testi (BIST).

Soru: Yeni listelenen hisse, listelenmeden k gun sonra alinirsa h gun sonra
XU100'e ve diger hisselere gore nasil gidiyor?

- Evren: bist_symbols.txt
- Halka arz = Yahoo verisinin ilk gunu, veri penceresinin (5 yil) basindan en az 30 gun sonra
- Giris: listelenme + k. islem gunu kapanisi (k = 1, 5, 10, 20, 40, 60)
- Cikis: giristen h gun sonra kapanis (h = 20, 60, 120, 252)
- Maliyet: %0,8 (gidis-gelis)
- Kiyas: XU100 ve ayni giris gunlerinde halka arz OLMAYAN tum hisselerin ortalamasi
- Yarilar: Y1 = ilk yari olaylar, Y2 = ikinci yari olaylar
"""
import os
import re
import sys
import numpy as np
import pandas as pd
import yfinance as yf

MALIYET = 0.8
KS = [1, 5, 10, 20, 40, 60]
HS = [20, 60, 120, 252]
SINIR_GUN = 30


def sembol_oku():
    ham = open("bist_symbols.txt", encoding="utf-8").read()
    s = re.split(r"[\s,;]+", ham)
    out = []
    for x in s:
        x = x.strip().upper().replace(".IS", "")
        if x and re.fullmatch(r"[A-Z0-9]{3,6}", x):
            out.append(x)
    return sorted(set(out))


def indir(semboller):
    fiyat = {}
    for i in range(0, len(semboller), 40):
        grup = semboller[i:i + 40]
        try:
            df = yf.download([s + ".IS" for s in grup], period="5y", interval="1d",
                             auto_adjust=True, progress=False, group_by="ticker",
                             threads=True)
        except Exception as e:
            print("indirme hatasi", i, e)
            continue
        for s in grup:
            try:
                c = df[s + ".IS"]["Close"].dropna()
                if len(c) > 20:
                    fiyat[s] = c
            except Exception:
                pass
        print("indirildi", min(i + 40, len(semboller)), "/", len(semboller))
    return fiyat


def ozet(ad, x):
    x = np.array(x, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) < 5:
        return f"{ad}: n={len(x)} (az)"
    t = x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if x.std(ddof=1) > 0 else 0
    return (f"{ad}: n={len(x)} ort {x.mean():+.1f} medyan {np.median(x):+.1f} "
            f"kazanan %{100 * (x > 0).mean():.0f} t={t:.1f}")


def main():
    semboller = sembol_oku()
    print("sembol", len(semboller))
    fiyat = indir(semboller)
    xu = yf.download("XU100.IS", period="5y", interval="1d", auto_adjust=True,
                     progress=False)["Close"]
    if isinstance(xu, pd.DataFrame):
        xu = xu.iloc[:, 0]
    xu = xu.dropna()
    tum = pd.DataFrame(fiyat).sort_index()
    gunler = tum.index
    ilk_gun = gunler[0]
    print("veri", len(fiyat), "hisse,", ilk_gun.date(), "-", gunler[-1].date())

    # halka arz tespiti
    ha = {}
    for s, c in fiyat.items():
        if (c.index[0] - ilk_gun).days >= SINIR_GUN:
            ha[s] = c.index[0]
    print("halka arz sayisi:", len(ha))
    ha_list = sorted(ha.items(), key=lambda kv: kv[1])
    print("ornek:", ", ".join(f"{s} {d.date()}" for s, d in ha_list[:8]), "...")
    if len(ha_list) < 10:
        print("yeterli halka arz yok")
        return
    orta = ha_list[len(ha_list) // 2][1]

    # ilk gun ve ilk hafta davranisi
    print("\n== LISTELENME SONRASI YOL (ilk kapanisa gore %, medyan/ort) ==")
    for k in [1, 5, 10, 20, 60, 120, 250]:
        v = []
        for s, d in ha.items():
            c = fiyat[s]
            if len(c) > k:
                v.append((c.iloc[k] / c.iloc[0] - 1) * 100)
        v = np.array(v)
        print(f"ilk kapanistan {k} gun sonra: n={len(v)} ort {v.mean():+.1f} medyan {np.median(v):+.1f} "
              f"yukarida %{100 * (v > 0).mean():.0f}")

    # olay testi
    print("\n== GIRIS k. GUN, CIKIS h GUN SONRA (XU100'e ve halka arz olmayanlara gore fark, puan) ==")
    ha_set = set(ha)
    digerleri = [s for s in fiyat if s not in ha_set]
    for k in KS:
        for h in HS:
            net, f_xu, f_ev, y1, y2 = [], [], [], [], []
            for s, d in ha.items():
                c = fiyat[s]
                if len(c) <= k + h:
                    continue
                g = c.index[k]
                cik = c.index[k + h]
                r = (c.iloc[k + h] / c.iloc[k] - 1) * 100 - MALIYET
                if g not in xu.index or cik not in xu.index:
                    continue
                rx = (xu.loc[cik] / xu.loc[g] - 1) * 100
                # evren: ayni giris-cikis gunlerinde halka arz olmayan hisselerin ortalamasi
                try:
                    a = tum.loc[g, digerleri]
                    b = tum.loc[cik, digerleri]
                    re_ = ((b / a - 1) * 100).dropna()
                    re_ = re_[(re_ > -99) & (re_ < 1000)]
                    rev = re_.mean()
                except Exception:
                    continue
                net.append(r)
                f_xu.append(r - rx)
                f_ev.append(r - rev)
                (y1 if d <= orta else y2).append(r - rev)
            if len(net) >= 10:
                print(f"k={k:2d} h={h:3d} | {ozet('net', net)} | XU100 fark ort {np.mean(f_xu):+.1f} "
                      f"medyan {np.median(f_xu):+.1f} | evren fark ort {np.mean(f_ev):+.1f} "
                      f"medyan {np.median(f_ev):+.1f} | Y1 {np.mean(y1) if y1 else float('nan'):+.1f} "
                      f"Y2 {np.mean(y2) if y2 else float('nan'):+.1f}")

    # en iyi/kotu halka arzlar (k=20, h=120)
    print("\n== K=20 GIRIS, H=120 GUN: EN IYI 10 / EN KOTU 10 ==")
    sonuc = []
    for s, d in ha.items():
        c = fiyat[s]
        if len(c) > 140:
            sonuc.append((s, d.date(), (c.iloc[140] / c.iloc[20] - 1) * 100))
    sonuc.sort(key=lambda x: x[2])
    for s, d, r in sonuc[-10:][::-1]:
        print(f"  {s} {d} {r:+.0f}%")
    print("  ...")
    for s, d, r in sonuc[:10]:
        print(f"  {s} {d} {r:+.0f}%")


if __name__ == "__main__":
    main()
