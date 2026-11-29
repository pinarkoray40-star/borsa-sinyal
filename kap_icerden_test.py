"""KAP pay alim satim bildirimleri olay testi.
Olay: bildirim gunu. Giris: ertesi islem gunu kapanisi. Cikis: 5/20/60 islem gunu sonra.
Olcu: hisse getirisi - XU100 getirisi (puan).
Taban: ayni hisselerin rastgele gunlerdeki ayni olcusu.
Yatirim tavsiyesi degildir.
"""
import functools
import glob
import re
import time

import numpy as np
import pandas as pd
import yfinance as yf

print = functools.partial(print, flush=True)

UFUK = [5, 20, 60]
CHUNK = 40
ARA = 14  # ayni hedefte bu kadar gun icindeki tekrar bildirimler yeni olay sayilmaz


def csv_oku():
    yol = glob.glob("**/kap_icerden_kayit.csv", recursive=True)
    if not yol:
        raise SystemExit("kap_icerden_kayit.csv bulunamadi")
    return pd.read_csv(yol[0], dtype=str, encoding="utf-8-sig").fillna("")


def kodlar(s):
    return [k for k in re.split(r"[\s,;]+", str(s).upper())
            if re.fullmatch(r"[A-Z0-9]{3,6}", k)]


def olaylar(df):
    sat = []
    for _, r in df.iterrows():
        t = pd.to_datetime(r["yayin"][:10], format="%d.%m.%Y", errors="coerce")
        if pd.isna(t):
            continue
        if r["tur"] == "A":
            hd = kodlar(r["hedef"]) or kodlar(r["ilgili"])
            g = {"alim": "A_alim", "satim": "A_satim"}.get(r["yon"], "A_bilinmeyen")
            zengin = r["fiyat_alt"] != "" or r["nominal"] != ""
        elif r["tur"] == "B":
            hd = kodlar(r["ilgili"])
            g, zengin = "B_kisi_kurum", False
        else:
            continue
        for h in hd:
            sat.append((g, t, h + ".IS"))
            if g == "A_alim" and zengin:
                sat.append(("A_alim_zengin", t, h + ".IS"))
    return pd.DataFrame(sat, columns=["grup", "tarih", "sym"])


def seyrelt(ev):
    ev = ev.sort_values(["grup", "sym", "tarih"])
    keep, son = [], {}
    for i, r in ev.iterrows():
        k = (r["grup"], r["sym"])
        if k in son and (r["tarih"] - son[k]).days < ARA:
            continue
        son[k] = r["tarih"]
        keep.append(i)
    return ev.loc[keep]


def indir(semboller, bas):
    veri = {}
    for i in range(0, len(semboller), CHUNK):
        grup = semboller[i:i + CHUNK]
        df = None
        for _ in range(3):
            try:
                df = yf.download(grup, start=bas, auto_adjust=True,
                                 group_by="ticker", progress=False, threads=True)
                break
            except Exception as e:  # noqa: BLE001
                print("hata:", e)
                time.sleep(5)
        if df is None or df.empty:
            continue
        for s in grup:
            try:
                d = df[s] if isinstance(df.columns, pd.MultiIndex) else df
                c = d["Close"].dropna()
                if len(c) > 100:
                    c.index = pd.DatetimeIndex(c.index).tz_localize(None).normalize()
                    c = c[~c.index.duplicated()]
                    veri[s] = c
            except KeyError:
                pass
        time.sleep(1)
        print(f"indirildi {min(i + CHUNK, len(semboller))}/{len(semboller)} (var: {len(veri)})")
    return veri


def olcum(c, m, t):
    nan = [np.nan] * len(UFUK)
    i = c.index.searchsorted(t, side="right")
    if i >= len(c) or (c.index[i] - t).days > 7:
        return nan
    out = []
    for h in UFUK:
        if i + h >= len(c):
            out.append(np.nan)
            continue
        t0, t1 = c.index[i], c.index[i + h]
        m0, m1 = m.asof(t0), m.asof(t1)
        if pd.isna(m0) or pd.isna(m1) or m0 <= 0 or m1 <= 0:
            out.append(np.nan)
            continue
        r = c.iloc[i + h] / c.iloc[i] - 1
        out.append((r - (m1 / m0 - 1)) * 100)
    return out


def taban(veri, m):
    sat = []
    for s, c in veri.items():
        for j in range(1, len(c) - 1, 5):
            sat.append(olcum(c, m, c.index[j - 1]))
    a = np.array(sat, dtype=float)
    return [(np.nanmean(a[:, k]), np.nanmedian(a[:, k])) for k in range(len(UFUK))]


def blok(ad, ev, tab):
    print(f"\n{ad}  olay={len(ev)}  hisse={ev['sym'].nunique()}")
    for k, h in enumerate(UFUK):
        col = f"a{h}"
        x = ev[col].dropna()
        if len(x) < 15:
            print(f"  {h:>2}g n={len(x)} (az)")
            continue
        ort, med, sd = x.mean(), x.median(), x.std()
        t = (ort - tab[k][0]) / (sd / np.sqrt(len(x))) if sd > 0 else 0.0
        satir = (f"  {h:>2}g n={len(x):<4} ort {ort:+.1f} med {med:+.1f}"
                 f" | fark {ort - tab[k][0]:+.1f} / {med - tab[k][1]:+.1f} t={t:.1f}")
        if h == 20:
            e = ev.dropna(subset=[col]).sort_values("tarih")
            y = len(e) // 2
            satir += (f" (Y1 {e[col].iloc[:y].mean() - tab[k][0]:+.1f}"
                      f" Y2 {e[col].iloc[y:].mean() - tab[k][0]:+.1f})")
        print(satir)


def main():
    df = csv_oku()
    print(f"kayit {len(df)}  A {(df['tur'] == 'A').sum()}  B {(df['tur'] == 'B').sum()}"
          f"  T {(df['tur'] == 'T').sum()}")
    b = df[df["tur"] == "B"]
    print(f"B kayitlarinda hedef (ilgili) dolu: {sum(1 for x in b['ilgili'] if kodlar(x))}/{len(b)}")
    ev = olaylar(df)
    print("olay sayisi (seyreltmeden):", ev["grup"].value_counts().to_dict())
    ev = seyrelt(ev)
    print("olay sayisi (14 gun seyreltilmis):", ev["grup"].value_counts().to_dict())

    semboller = sorted(ev["sym"].unique())
    veri = indir(semboller, "2023-06-01")
    xu = indir(["XU100.IS"], "2023-06-01").get("XU100.IS")
    if xu is None:
        raise SystemExit("XU100 verisi alinamadi")
    print(f"fiyati olan hedef hisse: {len(veri)}/{len(semboller)}")

    ev = ev[ev["sym"].isin(veri)].copy()
    ol = [olcum(veri[r["sym"]], xu, r["tarih"]) for _, r in ev.iterrows()]
    for k, h in enumerate(UFUK):
        ev[f"a{h}"] = [x[k] for x in ol]

    tab = taban(veri, xu)
    print("\nTABAN (ayni hisselerin rastgele gunleri, XU100'e gore ort / medyan, puan):")
    for k, h in enumerate(UFUK):
        print(f"  {h:>2}g ort {tab[k][0]:+.1f}  medyan {tab[k][1]:+.1f}")

    print("\n" + "=" * 80)
    for g in ["A_alim", "A_alim_zengin", "A_satim", "A_bilinmeyen", "B_kisi_kurum"]:
        blok(g, ev[ev["grup"] == g], tab)

    print("\n" + "=" * 80)
    print("Not: fark = grup - taban (puan). Ayni hissede tekrar bildirimler 14 gunde tek olay;")
    print("bilinmeyen/kisi-kurum gruplarinda alim-satim ayrimi yok. t sisik olabilir (olaylar ust uste biner).")


if __name__ == "__main__":
    main()
