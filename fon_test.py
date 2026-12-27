"""
fon_test.py - Fon Radari testi: fonlarin topluca artirdigi hisseler sonra piyasayi gecmis mi?

Sitedeki hicbir dosyaya DOKUNMAZ. Veri: fon_veri/ (KAP portfoy dagilim raporlari) + Yahoo fiyatlari.
- Iki ay ust uste "tamam" okunan fonlar karsilastirilir (adet degisimi). Bedelsiz/bolunme duzeltilir.
- Bakis sizintisi yok: alis, o ayin son raporu yayinlandiktan SONRAKI ilk kapanis.
- Cikis 21 / 63 islem gunu sonra, maliyet %0,8. Kiyas: ayni gunlerde tum hisselerin ortalamasi.
Cikti: ekran, Actions ozeti, fon_test_sonuc.csv (ay ay), fon_son_ay.csv (son ayin listesi).
Yatirim tavsiyesi degildir.
"""
import glob
import os

import numpy as np
import pandas as pd
import yfinance as yf

VADE = (21, 63)
MALIYET = 0.8      # yuzde puan, gidis-donus
ESIK = 0.02        # %2'den kucuk adet degisimi "ayni" sayilir
MIN_FON = 5        # oran kurallari icin hisseyi tutan en az fon


def veri_oku():
    aylar = {}
    for yol in sorted(glob.glob("fon_veri/*_durum.csv")):
        ay = os.path.basename(yol)[:7]
        durum = pd.read_csv(yol)
        tam = durum[durum.durum == "tamam"]
        v = pd.read_csv(f"fon_veri/{ay}.csv")
        bozuk = v[(v.yuzde > 100) | (v.adet <= 0) | (v.tutar <= 0)].fon.unique()
        fonlar = set(tam.fon) - set(bozuk)
        v = v[v.fon.isin(fonlar)]
        yayin = pd.to_datetime(tam[tam.fon.isin(fonlar)].yayin, dayfirst=True).max()
        aylar[ay] = (fonlar, v.groupby(["fon", "hisse"])[["adet", "tutar"]].sum(), yayin)
    return aylar


def fiyat_indir():
    with open("bist_symbols.txt", encoding="utf-8") as f:
        kodlar = [k.strip().upper().replace(".IS", "") for k in f.read().split() if k.strip()]
    ham = yf.download([k + ".IS" for k in kodlar], start="2025-09-01", auto_adjust=True,
                      progress=False, group_by="column")
    c = ham["Close"].copy()
    c.columns = [x.replace(".IS", "") for x in c.columns]
    c.index = pd.to_datetime(c.index).tz_localize(None)
    c = c.dropna(axis=1, how="all").sort_index()
    if c.shape[1] < 300:
        raise SystemExit(f"Fiyat verisi eksik: yalniz {c.shape[1]} hisse indi")
    return c


def degisim(aylar, onceki, ay, fiyat):
    """Hisse basina: kac fon artirdi / azaltti / yeni girdi / tamamen cikti."""
    f0, v0, _ = aylar[onceki]
    f1, v1, _ = aylar[ay]
    ortak = f0 & f1
    a = v0[v0.index.get_level_values(0).isin(ortak)]
    b = v1[v1.index.get_level_values(0).isin(ortak)]
    t = a.join(b, how="outer", lsuffix="0", rsuffix="1").fillna(0.0)

    # bedelsiz duzeltmesi: rapordaki birim fiyat orani ile duzeltilmis piyasa fiyati orani farki
    birim0 = (a.tutar / a.adet).groupby(level=1).median()
    birim1 = (b.tutar / b.adet).groupby(level=1).median()
    ay_sonu = fiyat.resample("ME").last()
    s0 = ay_sonu.loc[pd.Period(onceki, "M").to_timestamp("M").normalize()]
    s1 = ay_sonu.loc[pd.Period(ay, "M").to_timestamp("M").normalize()]
    kat = ((s1 / s0) / (birim1 / birim0)).replace([np.inf, -np.inf], np.nan)
    kat = kat.where((kat > 1.15) | (kat < 0.87)).fillna(1.0)
    hisse = t.index.get_level_values(1)
    eski = t.adet0.to_numpy() * kat.reindex(hisse).fillna(1.0).to_numpy()
    yeni_adet = t.adet1.to_numpy()

    d = pd.DataFrame({
        "hisse": hisse,
        "artiran": (yeni_adet > eski * (1 + ESIK)).astype(int),
        "azaltan": (yeni_adet < eski * (1 - ESIK)).astype(int),
        "giren": ((eski == 0) & (yeni_adet > 0)).astype(int),
        "cikan": ((eski > 0) & (yeni_adet == 0)).astype(int),
        "tutan": 1,
    }).groupby("hisse").sum()
    d["net"] = d.artiran - d.azaltan
    d["oran"] = d.net / d.tutan
    return d


def kurallar(d):
    g = d[d.tutan >= MIN_FON]
    n = max(1, len(g) // 5)
    return {
        "A) Net alan fon >= 5": d[d.net >= 5].index,
        "B) Alim orani en yuksek %20": g.oran.sort_values(ascending=False).head(n).index,
        "C) En cok net alinan 10": d[d.net > 0].net.sort_values(ascending=False).head(10).index,
        "D) Yeni giren fon >= 3": d[d.giren >= 3].index,
        "K1) Net satan fon >= 5 (kontrol)": d[d.net <= -5].index,
        "K2) Alim orani en dusuk %20 (kontrol)": g.oran.sort_values().head(n).index,
    }


def main():
    aylar = veri_oku()
    fiyat = fiyat_indir()
    sirali = sorted(aylar)
    satirlar = []
    son = None
    for onceki, ay in zip(sirali, sirali[1:]):
        d = degisim(aylar, onceki, ay, fiyat)
        yayin = aylar[ay][2]
        son = (ay, yayin, d)
        giris = fiyat.index.searchsorted(yayin.normalize(), side="right")
        for h in VADE:
            if giris + h >= len(fiyat):
                continue
            getiri = (fiyat.iloc[giris + h] / fiyat.iloc[giris] - 1) * 100
            evren = getiri.mean()
            onceki_ay = (fiyat.iloc[giris] / fiyat.iloc[max(0, giris - 21)] - 1) * 100
            for ad, liste in kurallar(d).items():
                r = getiri.reindex(liste).dropna()
                if r.empty:
                    continue
                satirlar.append({
                    "ay": ay, "vade": h, "kural": ad, "hisse": len(r),
                    "getiri": r.mean() - MALIYET, "piyasa": evren,
                    "fark": r.mean() - MALIYET - evren,
                    "gecen_oran": (r - MALIYET > evren).mean() * 100,
                    "onceki_21g_fark": onceki_ay.reindex(r.index).mean() - onceki_ay.mean(),
                })
    s = pd.DataFrame(satirlar)
    s.round(2).to_csv("fon_test_sonuc.csv", index=False)

    metin = ["FON RADARI TESTI (maliyet %0,8; fark = piyasa ortalamasina gore puan)"]
    for h in VADE:
        metin.append(f"\n=== {h} islem gunu ===")
        for ad, g in s[s.vade == h].groupby("kural"):
            f = g.fark
            t = f.mean() / (f.std(ddof=1) / np.sqrt(len(f))) if len(f) > 2 and f.std() > 0 else np.nan
            yari = len(g) // 2
            metin.append(
                f"{ad}\n   ay {len(g)} | ort hisse {g.hisse.mean():.0f} | fark {f.mean():+.2f}"
                f" | ortanca {f.median():+.2f} | arti ay {(f > 0).sum()}/{len(f)} | t {t:.1f}"
                f" | ilk yari {f.iloc[:yari].mean():+.2f} / ikinci {f.iloc[yari:].mean():+.2f}"
                f" | alistan onceki 21g {g.onceki_21g_fark.mean():+.2f}")
    metin.append("\nNot: ay sayisi cok az; 63 gunluk pencereler ust uste biner (t oldugundan buyuk gorunur).")

    ay, yayin, d = son
    d = d.sort_values(["net", "oran"], ascending=False)
    d.round(2).to_csv("fon_son_ay.csv")
    metin.append(f"\nSON AY {ay} (yayin {yayin:%d.%m.%Y}) en cok net alinan 15:")
    for k, r in d.head(15).iterrows():
        metin.append(f"  {k:6s} net {int(r.net):+d} (artiran {int(r.artiran)}, azaltan {int(r.azaltan)},"
                     f" yeni {int(r.giren)}, tutan {int(r.tutan)})")

    cikti = "\n".join(metin)
    print(cikti)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("```\n" + cikti + "\n```\n")


if __name__ == "__main__":
    main()
