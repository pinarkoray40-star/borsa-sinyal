"""
fon_test3.py - fikir testi: "surekli alinan, satani az olan hisse daha iyi"

Satani az : artiran fon en az 5 VE azaltan, hareket eden fonlarin en cok %25'i.
Surekli   : artiran - azaltan > 0, ust uste 2 ya da 3 ay.
Kiyas 1   : tum hisselerin ortalamasi (maliyet %0,8 dusulur).
Kiyas 2   : fonlarin tuttugu, gecen 21 gunde benzer yukselmis ama net alinmayan 10 hisse (asil olcu).
fon_test.py, bist_symbols.txt, fon_veri/ ayni yerde olmali. Yatirim tavsiyesi degildir.
"""
import os
import warnings

import numpy as np
import pandas as pd

import fon_test as ft

warnings.filterwarnings("ignore")
SURE = 21
KOMSU = 10


def satani_az(d):
    return set(d[(d.artiran >= 5) & (d.azaltan <= 0.25 * (d.artiran + d.azaltan))].index)


def kurallar(gecmis_d):
    """gecmis_d: aylik degisim tablolari, sonuncusu bu ay."""
    d = gecmis_d[-1]
    art = [set(x[x.net > 0].index) for x in gecmis_d]
    k = {"0) Eski kural: net >= 5": set(d[d.net >= 5].index), "1) Satani az": satani_az(d)}
    if len(gecmis_d) >= 2:
        k["2) 2 ay ust uste alinan (net>=5)"] = set(d[d.net >= 5].index) & art[-2]
        k["4) Satani az + 2 ay ust uste"] = satani_az(d) & art[-2]
    if len(gecmis_d) >= 3:
        k["3) 3 ay ust uste alinan (net>=5)"] = set(d[d.net >= 5].index) & art[-2] & art[-3]
    return k


def main():
    aylar = ft.veri_oku()
    fiyat = ft.fiyat_indir()
    sirali = sorted(aylar)
    ds, satirlar, son = [], [], None
    for onceki, ay in zip(sirali, sirali[1:]):
        d = ft.degisim(aylar, onceki, ay, fiyat)
        ds.append(d)
        k = kurallar(ds[-3:])
        son = (ay, k)
        giris = fiyat.index.searchsorted(aylar[ay][2].normalize(), side="right")
        if giris < 21 or giris + SURE >= len(fiyat):
            continue
        getiri = (fiyat.iloc[giris + SURE] / fiyat.iloc[giris] - 1) * 100
        gecmis = (fiyat.iloc[giris] / fiyat.iloc[giris - 21] - 1) * 100
        gecerli = gecmis.dropna().index.intersection(getiri.dropna().index)
        havuz = [h for h in d[(d.tutan >= ft.MIN_FON) & (d.net <= 0)].index if h in gecerli]
        for ad, secim in k.items():
            secim = sorted(h for h in secim if h in gecerli)
            if not secim or len(havuz) < KOMSU:
                continue
            g = gecmis[havuz]
            benzer = [getiri[(g - gecmis[h]).abs().nsmallest(KOMSU).index].mean() for h in secim]
            satirlar.append({"ay": ay, "kural": ad, "hisse": len(secim),
                             "piyasa": getiri[secim].mean() - 0.8 - getiri.mean(),
                             "benzer": float(np.mean(getiri[secim].to_numpy() - np.array(benzer)))})
    s = pd.DataFrame(satirlar)
    s.round(2).to_csv("fon_test3_sonuc.csv", index=False)

    metin = ["FIKIR TESTI: surekli alinan / satani az (21 islem gunu, puan)"]
    for ad, g in s.groupby("kural"):
        metin.append(f"\n{ad}\n   ay {len(g)} | ort hisse {g.hisse.mean():.0f} | piyasaya gore {g.piyasa.mean():+.2f}")
        f = g.benzer
        t = f.mean() / (f.std(ddof=1) / np.sqrt(len(f))) if len(f) > 2 and f.std() > 0 else np.nan
        yari = len(f) // 2
        metin.append(f"   BENZERE gore {f.mean():+.2f} | arti ay {(f > 0).sum()}/{len(f)} | t {t:.1f}"
                     f"\n   ilk yari {f.iloc[:yari].mean():+.2f} / ikinci {f.iloc[yari:].mean():+.2f}")
    ay, k = son
    metin.append(f"\nSON AY {ay} LISTELERI:")
    for ad, secim in sorted(k.items()):
        metin.append(f"{ad}: {', '.join(sorted(secim)) or '-'}")

    cikti = "\n".join(metin)
    print(cikti)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write("```\n" + cikti + "\n```\n")


if __name__ == "__main__":
    main()
