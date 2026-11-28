import numpy as np
import pandas as pd

from gunici_test import sembol_oku, indir

MALIYET = 0.8
KILIT = 9.5            # ilk 30 dk hareketi bundan buyukse tavan/taban kilidi, alinamaz
CIKIS = {"12:00": 720, "14:00": 840, "16:00": 960}
KOLON = ["c12:00", "c14:00", "c16:00", "kap"]


def olaylar(veri):
    satirlar = []
    for s, d in veri.items():
        idx = d.index
        if idx.tz is None:
            idx = idx.tz_localize("Europe/Istanbul")
        else:
            idx = idx.tz_convert("Europe/Istanbul")
        d = d.copy()
        d.index = idx
        d = d.sort_index()
        d["gun"] = d.index.date
        d["dk"] = d.index.hour * 60 + d.index.minute
        for gun, g in d.groupby("gun"):
            ilk = g[(g.dk >= 600) & (g.dk < 630)]
            giris = g[(g.dk >= 630) & (g.dk < 640)]
            if len(ilk) < 5 or giris.empty:
                continue
            if (ilk["Volume"] > 0).sum() < 5:
                continue
            if g["dk"].iloc[-1] < 1050:
                continue
            o = ilk["Open"].iloc[0]
            c = ilk["Close"].iloc[-1]
            e = giris["Open"].iloc[0]
            x = g["Close"].iloc[-1]
            if min(o, c, e, x) <= 0:
                continue
            tl = float((ilk["Close"] * ilk["Volume"]).sum())
            satir = {
                "gun": gun, "sym": s,
                "hareket": (c / o - 1) * 100,
                "tl": tl,
                "kap": (x / e - 1) * 100,
            }
            for ad, dk in CIKIS.items():
                h = g[(g.dk >= dk) & (g.dk < dk + 10)]
                if h.empty or h["Open"].iloc[0] <= 0:
                    satir["c" + ad] = np.nan
                else:
                    satir["c" + ad] = (h["Open"].iloc[0] / e - 1) * 100
            satirlar.append(satir)
    return pd.DataFrame(satirlar)


def rapor(ad, g, kol, ev, maliyet=MALIYET):
    g = g.dropna(subset=[kol])
    if len(g) < 20:
        print(f"{ad:<28} n={len(g)} (az)")
        return
    gunluk = g.groupby("gun")[kol].mean()
    fark = gunluk - ev[kol].reindex(gunluk.index)
    nd = len(fark)
    sd = fark.std()
    t = fark.mean() / (sd / np.sqrt(nd)) if nd > 2 and sd > 0 else 0.0
    yar = nd // 2
    f1 = fark.iloc[:yar].mean()
    f2 = fark.iloc[yar:].mean()
    brut = g[kol].mean()
    med = g[kol].median()
    net = brut - maliyet
    kaz = ((g[kol] - maliyet) > 0).mean() * 100
    print(f"{ad:<28} n={len(g):<5} gun={nd:<3} brut {brut:+.2f} med {med:+.2f}"
          f" | net {net:+.2f} kaz %{kaz:.0f}"
          f" | fark {fark.mean():+.2f} t={t:.1f} (Y1 {f1:+.2f} Y2 {f2:+.2f})")


def main():
    semboller = sembol_oku()
    print(f"sembol: {len(semboller)}  maliyet: %{MALIYET}", flush=True)
    veri = indir(semboller)
    df = olaylar(veri)
    if df.empty:
        print("olay yok")
        return
    df = df[df["hareket"].abs() < KILIT].copy()
    ev = df.groupby("gun")[KOLON].mean()
    gunler = sorted(df["gun"].unique())
    print(f"hisse: {len(veri)}  gun: {len(gunler)} ({gunler[0]} .. {gunler[-1]})"
          f"  olay: {len(df)}")
    print(f"EVREN kapanis brut ort {df['kap'].mean():+.2f} medyan {df['kap'].median():+.2f}")

    h = df["hareket"]
    d5 = df[h <= -5]

    print("=" * 110)
    print("A) HAREKET ARALIGI (10:30 giris, kapanis cikis)")
    rapor("hareket <= -3", df[h <= -3], "kap", ev)
    rapor("hareket <= -5", d5, "kap", ev)
    rapor("hareket <= -7", df[h <= -7], "kap", ev)
    rapor("-5 ile -7 arasi", df[(h <= -5) & (h > -7)], "kap", ev)
    rapor("-7 ile -9,5 arasi", df[(h <= -7)], "kap", ev)

    print("=" * 110)
    print("B) CIKIS SAATI (giris 10:30 acilis)")
    for ad, g in (("hareket <= -3", df[h <= -3]), ("hareket <= -5", d5)):
        for kol, etiket in (("c12:00", "12:00"), ("c14:00", "14:00"),
                            ("c16:00", "16:00"), ("kap", "kapanis")):
            rapor(f"{ad} cikis {etiket}", g, kol, ev)

    print("=" * 110)
    print("C) LIKIDITE (ilk 30 dk TL hacmi, tum olaylar uzerinden)")
    q25, q50, q75 = df["tl"].quantile([0.25, 0.5, 0.75])
    print(f"TL hacim ceyrekleri: q25 {q25:,.0f}  q50 {q50:,.0f}  q75 {q75:,.0f}")
    print(f"hareket<=-5 grubunun medyan TL hacmi: {d5['tl'].median():,.0f}")
    rapor("<=-5 hacim alt %50", d5[d5["tl"] < q50], "kap", ev)
    rapor("<=-5 hacim ust %50", d5[d5["tl"] >= q50], "kap", ev)
    rapor("<=-5 hacim ust %25", d5[d5["tl"] >= q75], "kap", ev)
    d3 = df[h <= -3]
    rapor("<=-3 hacim ust %50", d3[d3["tl"] >= q50], "kap", ev)
    rapor("<=-3 hacim ust %25", d3[d3["tl"] >= q75], "kap", ev)

    print("=" * 110)
    print("D) MALIYET DUYARLILIGI (hareket <= -5, kapanis cikis)")
    brut = d5["kap"]
    for m in (0.4, 0.8, 1.2, 1.6, 2.0):
        print(f"maliyet %{m:.1f}: net {brut.mean() - m:+.2f}  medyan {brut.median() - m:+.2f}"
              f"  kazanan %{((brut - m) > 0).mean() * 100:.0f}")

    print("=" * 110)
    print("E) SAGLAMLIK (hareket <= -5, kapanis cikis)")
    gm = d5.groupby("gun")["kap"].mean().sort_values(ascending=False)
    print(f"gun sayisi: {len(gm)}  pozitif brut gun orani: %{(gm > 0).mean() * 100:.0f}"
          f"  gun basina ort olay: {len(d5) / len(gm):.1f}")
    en_iyi3 = list(gm.index[:3])
    kalan = d5[~d5["gun"].isin(en_iyi3)]
    print(f"en iyi 3 gun ({', '.join(str(x) for x in en_iyi3)}) cikinca: n={len(kalan)}"
          f" brut {kalan['kap'].mean():+.2f} net {kalan['kap'].mean() - MALIYET:+.2f}"
          f" medyan {kalan['kap'].median():+.2f}")
    en_kotu3 = list(gm.index[-3:])
    print(f"en kotu 3 gun: brut ort {gm.iloc[-3:].mean():+.2f}")
    d5 = d5.copy()
    d5["hafta"] = pd.to_datetime(d5["gun"]).dt.strftime("%G-W%V")
    print("haftalik (n olay, brut ort, net ort):")
    for hf, g in d5.groupby("hafta"):
        print(f"  {hf}: n={len(g):<4} brut {g['kap'].mean():+.2f} net {g['kap'].mean() - MALIYET:+.2f}")
    sayim = d5["sym"].value_counts()
    top5 = sayim.head(5)
    print("en sik gorunen hisseler:",
          ", ".join(f"{k.replace('.IS', '')}({v})" for k, v in top5.items()),
          f"| ilk 5'in payi %{top5.sum() / len(d5) * 100:.0f}"
          f" | farkli hisse {sayim.shape[0]}")
    tek = d5[~d5["sym"].isin(top5.index)]
    print(f"ilk 5 hisse cikinca: n={len(tek)} brut {tek['kap'].mean():+.2f}"
          f" net {tek['kap'].mean() - MALIYET:+.2f}")

    print("=" * 110)
    print("Not: 4+ degisken denendi, en iyisini secmek sisirir; gun sayisi az (~60 gun, 5dk Yahoo siniri).")
    print("fark = grubun gunluk ort - evren gunluk ort (ayni cikis); t gun bazinda.")


if __name__ == "__main__":
    main()
