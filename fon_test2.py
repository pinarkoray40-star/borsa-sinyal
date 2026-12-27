"""
fon_test2.py - Fon Radari ikinci kontrol: kazanc fonlardan mi, yukselisin devamindan mi?

Secilen her hisse, gecen 21 gunde EN BENZER yukselen ama fonlarin net ALMADIGI 10 hisseyle kiyaslanir.
 Kiyas 1: tum borsadan benzerler.
 Kiyas 2: yalniz fonlarin tuttugu (en az 5 fon) hisselerden benzerler (buyukluk etkisini de azaltir).
fon_test.py ayni klasorde olmali. Sitedeki hicbir dosyaya dokunmaz. Yatirim tavsiyesi degildir.
"""
import os
import warnings

import numpy as np
import pandas as pd

import fon_test as ft

warnings.filterwarnings("ignore")
KOMSU = 10
KURALLAR = ("A) Net alan fon >= 5", "C) En cok net alinan 10")


def main():
    aylar = ft.veri_oku()
    fiyat = ft.fiyat_indir()
    sirali = sorted(aylar)
    satirlar = []
    for onceki, ay in zip(sirali, sirali[1:]):
        d = ft.degisim(aylar, onceki, ay, fiyat)
        giris = fiyat.index.searchsorted(aylar[ay][2].normalize(), side="right")
        for h in ft.VADE:
            if giris < 21 or giris + h >= len(fiyat):
                continue
            getiri = (fiyat.iloc[giris + h] / fiyat.iloc[giris] - 1) * 100
            gecmis = (fiyat.iloc[giris] / fiyat.iloc[giris - 21] - 1) * 100
            gecerli = gecmis.dropna().index.intersection(getiri.dropna().index)
            alinan = set(d[d.net > 0].index)
            havuzlar = {
                "tum borsa": [k for k in gecerli if k not in alinan],
                "fon hisseleri": [k for k in d[(d.tutan >= ft.MIN_FON) & (d.net <= 0)].index if k in gecerli],
            }
            secimler = ft.kurallar(d)
            for ad in KURALLAR:
                secim = [k for k in secimler[ad] if k in gecerli]
                for havuz_ad, havuz in havuzlar.items():
                    if not secim or len(havuz) < KOMSU:
                        continue
                    g = gecmis[havuz]
                    benzer = [(g - gecmis[k]).abs().nsmallest(KOMSU).index for k in secim]
                    satirlar.append({
                        "ay": ay, "vade": h, "kural": ad, "kiyas": havuz_ad,
                        "fark": np.mean([getiri[k] - getiri[b].mean() for k, b in zip(secim, benzer)]),
                        "secim_gecmis": gecmis[secim].mean(),
                        "benzer_gecmis": np.mean([gecmis[b].mean() for b in benzer]),
                    })
    s = pd.DataFrame(satirlar)
    s.round(2).to_csv("fon_test2_sonuc.csv", index=False)

    metin = ["FON RADARI KONTROL 2 (fark = secilen - benzer yukselen ama alinmayan, puan; maliyet iki tarafta ayni)"]
    for (h, ad, kiyas), g in s.groupby(["vade", "kural", "kiyas"]):
        f = g.fark
        t = f.mean() / (f.std(ddof=1) / np.sqrt(len(f))) if len(f) > 2 and f.std() > 0 else np.nan
        yari = len(f) // 2
        metin.append(
            f"\n{h} gun | {ad} | kiyas: {kiyas}\n"
            f"   fark {f.mean():+.2f} | ortanca {f.median():+.2f} | arti ay {(f > 0).sum()}/{len(f)} | t {t:.1f}\n"
            f"   ilk yari {f.iloc[:yari].mean():+.2f} / ikinci {f.iloc[yari:].mean():+.2f}\n"
            f"   onceki 21g: secilen {g.secim_gecmis.mean():+.1f} / benzer {g.benzer_gecmis.mean():+.1f}")

    cikti = "\n".join(metin)
    print(cikti)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write("```\n" + cikti + "\n```\n")


if __name__ == "__main__":
    main()
