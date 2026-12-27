"""
fon_basari.py - hangi fonlarin ALDIKLARI sonraki 1 ayda daha cok yukselmis? Ustunluk suruyor mu?

Alim = fonun bir onceki aya gore adedini artirdigi (ya da yeni aldigi) hisse.
Giris: o ayin son raporu yayinlandiktan sonraki ilk kapanis (kopyalayabilecegin an). Sure 21 islem gunu.
fark = alinanlarin ortalama getirisi - tum hisselerin ortalamasi (puan, maliyetsiz).
fon_test.py, bist_symbols.txt, fon_veri/ ayni yerde olmali. Yatirim tavsiyesi degildir.
"""
import glob
import os
import warnings

import numpy as np
import pandas as pd

import fon_test as ft

warnings.filterwarnings("ignore")
SURE = 21
MIN_AY = 8       # en az bu kadar ay alimi olculen fon siralanir
MIN_ALIM = 3     # bir ayda en az bu kadar hisse aldiysa o ay sayilir


def alimlar(aylar, onceki, ay, fiyat):
    """(fon, hisse) listesi: bu ay adedi artan ya da yeni alinan."""
    f0, v0, _ = aylar[onceki]
    f1, v1, _ = aylar[ay]
    ortak = f0 & f1
    a = v0[v0.index.get_level_values(0).isin(ortak)]
    b = v1[v1.index.get_level_values(0).isin(ortak)]
    t = a.add_suffix("0").join(b.add_suffix("1"), how="outer").fillna(0.0)
    birim0 = (a.tutar / a.adet).groupby(level=1).median()
    birim1 = (b.tutar / b.adet).groupby(level=1).median()
    ay_sonu = fiyat.resample("ME").last()
    s0 = ay_sonu.loc[pd.Period(onceki, "M").to_timestamp("M").normalize()]
    s1 = ay_sonu.loc[pd.Period(ay, "M").to_timestamp("M").normalize()]
    kat = ((s1 / s0) / (birim1 / birim0)).replace([np.inf, -np.inf], np.nan)
    kat = kat.where((kat > 1.15) | (kat < 0.87)).fillna(1.0)
    eski = t.adet0.to_numpy() * kat.reindex(t.index.get_level_values(1)).fillna(1.0).to_numpy()
    return t.index[t.adet1.to_numpy() > eski * (1 + ft.ESIK)]


def main():
    aylar = ft.veri_oku()
    fiyat = ft.fiyat_indir()
    adlar = {}
    for yol in sorted(glob.glob("fon_veri/*_durum.csv")):
        for r in pd.read_csv(yol).itertuples():
            adlar[r.fon] = str(r.unvan).split(" PORTF")[0][:14]
    sirali = sorted(aylar)
    satirlar, son = [], None
    for onceki, ay in zip(sirali, sirali[1:]):
        al = alimlar(aylar, onceki, ay, fiyat)
        son = (ay, al)
        giris = fiyat.index.searchsorted(aylar[ay][2].normalize(), side="right")
        if giris + SURE >= len(fiyat):
            continue
        getiri = (fiyat.iloc[giris + SURE] / fiyat.iloc[giris] - 1) * 100
        piyasa = getiri.mean()
        d = al.to_frame(index=False)
        d["r"] = getiri.reindex(d.hisse).to_numpy()
        for fon, g in d.dropna().groupby("fon"):
            if len(g) >= MIN_ALIM:
                satirlar.append({"ay": ay, "fon": fon, "fark": g.r.mean() - piyasa, "alim": len(g)})
    s = pd.DataFrame(satirlar)

    def ozet(g):
        return pd.Series({"ay": len(g), "fark": g.fark.mean(), "arti": (g.fark > 0).sum()})

    tablo = s.groupby("fon")[["fark"]].apply(ozet)
    tablo = tablo[tablo.ay >= MIN_AY].sort_values("fark", ascending=False)
    tablo.round(2).to_csv("fon_basari.csv")

    metin = [f"FON BASARI: {len(tablo)} fon (en az {MIN_AY} ay). fark = alimlarin 1 ayda piyasaya gore puani"]

    aylar_s = sorted(s.ay.unique())
    yari = aylar_s[: len(aylar_s) // 2]
    ilk = s[s.ay.isin(yari)].groupby("fon").fark.agg(["mean", "count"])
    iki = s[~s.ay.isin(yari)].groupby("fon").fark.agg(["mean", "count"])
    o = ilk.join(iki, lsuffix="1", rsuffix="2", how="inner")
    o = o[(o.count1 >= 4) & (o.count2 >= 4)]
    n = max(1, len(o) // 5)
    sirasi = o.sort_values("mean1", ascending=False)
    metin += ["", "=== USTUNLUK SURUYOR MU? ===",
              f"{len(o)} fon; ilk 6 aya gore 5'te birlik gruplar, sonraki 6 ayda ne yaptilar:",
              f"  ilk yarinin EN IYILERI: once {sirasi.head(n).mean1.mean():+.2f} -> sonra {sirasi.head(n).mean2.mean():+.2f}",
              f"  ilk yarinin EN KOTULERI: once {sirasi.tail(n).mean1.mean():+.2f} -> sonra {sirasi.tail(n).mean2.mean():+.2f}",
              f"  tum fonlar (sonraki 6 ay): {o.mean2.mean():+.2f}",
              f"  sira iliskisi: {o.mean1.rank().corr(o.mean2.rank()):+.2f}  (0 = tamamen sans, 1 = hep ayni)"]

    for baslik, parca in (("EN IYI 10", tablo.head(10)), ("EN KOTU 5", tablo.tail(5))):
        metin += ["", f"=== {baslik} ==="]
        for fon, r in parca.iterrows():
            metin.append(f"{fon:5s} {adlar.get(fon, ''):14s} {r.fark:+.1f} | {int(r.arti)}/{int(r.ay)} ay arti")

    ay, al = son
    metin += ["", f"=== EN IYI 5 FONUN SON ALDIKLARI ({ay}) ==="]
    for fon in tablo.head(5).index:
        h = sorted(k for f, k in al if f == fon)
        metin.append(f"{fon}: {', '.join(h[:15]) or '-'}{' ...' if len(h) > 15 else ''}")

    cikti = "\n".join(metin)
    print(cikti)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("```\n" + cikti + "\n```\n")


if __name__ == "__main__":
    main()
