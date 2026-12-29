"""
fon_kuyruk_test.py - Kuyruk sinyallerinde "fon alıyor" olanlar daha mı iyi gitmiş?

Sinyal  : kuyruk2 ile aynı (Büyük Hareket + ertesi gün teyidi). Giriş: ertesi günün kapanışı.
Fon     : sinyal gününden ÖNCE görülebilen son Fon Radarı listesi (fon_radar.json). Geleceği görmez.
Ölçü    : 21 / 63 / 126 gün sonraki getiri, aynı dönemde tüm hisselerin ortalamasına göre fark.
Kontrol : aynı ay içinde fon etiketleri 2000 kez karıştırılır (fark şans mı?).
Siteye ve portföye dokunmaz. Yatırım tavsiyesi değildir.
"""
import warnings

import numpy as np
import pandas as pd
import yfinance as yf

import kuyruk2 as K2

warnings.filterwarnings("ignore")
UFUKLAR = (21, 63, 126)
MALIYET = 0.8
TEKRAR = 2000


def veri_indir():
    semboller = []
    with open("bist_symbols.txt", encoding="utf-8") as f:
        for satir in f:
            for s in satir.split("#")[0].replace(",", " ").split():
                s = s.strip().upper()
                semboller.append(s if s.endswith(".IS") else s + ".IS")
    semboller = sorted(set(semboller))
    close, volume = [], []
    for k in range(0, len(semboller), 100):
        d = yf.download(semboller[k:k + 100], period="4y", auto_adjust=True, progress=False, threads=True)
        close.append(d["Close"])
        volume.append(d["Volume"])
    close = pd.concat(close, axis=1).sort_index().dropna(axis=1, how="all")
    volume = pd.concat(volume, axis=1).sort_index().reindex(columns=close.columns)
    close = close.dropna(axis=0, how="all")
    volume = volume.reindex(close.index)
    ist = pd.Timestamp.now(tz="UTC").tz_convert("Europe/Istanbul")
    if close.index[-1].date() == ist.date() and (ist.hour, ist.minute) < (18, 40):
        close, volume = close.iloc[:-1], volume.iloc[:-1]
    print(f"hisse: {close.shape[1]}  gün: {close.shape[0]}  son: {close.index[-1]:%Y-%m-%d}")
    return close, volume


def sinyal_tablosu(close, volume):
    P = K2.PARAM
    listeler = K2._fon_listeleri()
    if not listeler:
        raise SystemExit("fon_radar.json okunamadı ya da boş.")
    print(f"fon listesi: {len(listeler)} adet, ilk görülebilme {listeler[0][0]:%Y-%m-%d}, "
          f"son {listeler[-1][0]:%Y-%m-%d}")
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    T = len(close)
    cols = [c.replace(".IS", "") for c in close.columns]
    med = (close * volume).rolling(20, min_periods=10).median().to_numpy()
    ma50 = close.rolling(50, min_periods=40).mean()
    gen = (((close > ma50) & ma50.notna()).sum(axis=1)
           / ma50.notna().sum(axis=1).replace(0, np.nan)).to_numpy() * 100
    ii, jj = K2.BY.sinyaller(K2.BY.ozellikler(close, volume), P["cooldown"])
    satirlar = []
    for i, j in sorted(zip((int(a) for a in ii), (int(b) for b in jj))):
        t = i + P["delay"]
        if t >= T or not (np.isfinite(C[i, j]) and np.isfinite(C[t, j]) and C[t, j] > 0):
            continue
        if P["teyit"] is not None and (C[t, j] / C[i, j] - 1) * 100 < P["teyit"]:
            continue
        fon = K2._fon(listeler, cols[j], close.index[i].date(), P)
        if fon is None:
            continue
        r = {"hisse": cols[j], "tarih": close.index[i], "ay": f"{close.index[i]:%Y-%m}",
             "fon": fon["fon"], "seri": fon.get("fon_seri", 0),
             "hacim": med[i, j], "acik_kapi": not (gen[t] < P["genislik"])}
        for h in UFUKLAR:
            if t + h < T:
                getiri = (Cf[t + h, j] / C[t, j] - 1) * 100
                evren = np.nanmean(Cf[t + h] / Cf[t] - 1) * 100
                r[f"g{h}"] = getiri - MALIYET
                r[f"f{h}"] = getiri - evren
                r[f"z{h}"] = bool(np.nanmax(Cf[t:t + h + 1, j]) / C[t, j] >= 1.5)
        satirlar.append(r)
    return pd.DataFrame(satirlar)


def karistirma(d, sutun, rng):
    """Aynı ay içinde etiket karıştırma: gerçek farkı geçen çekilişlerin oranı (%)."""
    y = d[sutun].to_numpy(dtype=float)
    e = d["fon"].to_numpy(dtype=bool)
    gruplar = [np.flatnonzero(d["ay"].to_numpy() == a) for a in d["ay"].unique()]
    gercek = y[e].mean() - y[~e].mean()
    gecen = 0
    for _ in range(TEKRAR):
        s = e.copy()
        for g in gruplar:
            s[g] = rng.permutation(e[g])
        gecen += (y[s].mean() - y[~s].mean()) >= gercek
    return gecen / TEKRAR * 100


def satir(ad, x, h):
    if len(x) == 0:
        print(f"  {ad:10s} n=0")
        return
    print(f"  {ad:10s} n={len(x):3d} ort {x[f'g{h}'].mean():+6.1f} med {x[f'g{h}'].median():+6.1f} "
          f"fark {x[f'f{h}'].mean():+6.1f} kaz %{(x[f'g{h}'] > 0).mean() * 100:3.0f} "
          f"1,5x %{x[f'z{h}'].astype(float).mean() * 100:3.0f}")


def rapor(baslik, d, rng):
    print(f"\n===== {baslik} =====")
    for h in UFUKLAR:
        if f"g{h}" not in d:
            print(f"{h} gün: sonuçlanan sinyal yok")
            continue
        x = d.dropna(subset=[f"g{h}"])
        var, yok = x[x["fon"]], x[~x["fon"]]
        print(f"{h} GÜN (sonuçlanan {len(x)})")
        satir("fon VAR", var, h)
        satir("fon YOK", yok, h)
        if len(var) >= 10 and len(yok) >= 10:
            print(f"  VAR-YOK farkı {var[f'f{h}'].mean() - yok[f'f{h}'].mean():+.1f} puan, "
                  f"şans bunu %{karistirma(x, f'f{h}', rng):.0f} olasılıkla geçiyor")
        else:
            print("  örnek çok az (grup < 10), yorum yapılmaz")


def main():
    close, volume = veri_indir()
    d = sinyal_tablosu(close, volume)
    if d.empty:
        raise SystemExit("Fon listesi döneminde sinyal yok.")
    rng = np.random.default_rng(7)
    print(f"teyitli sinyal: {len(d)}  fonlu: {int(d['fon'].sum())}  "
          f"({d['tarih'].min():%Y-%m-%d} .. {d['tarih'].max():%Y-%m-%d})")
    rapor("TÜM SİNYALLER", d, rng)
    rapor("KAPI AÇIKKEN (Kuyruk 2 gibi)", d[d["acik_kapi"]], rng)
    esik = d["hacim"].median()
    rapor("YÜKSEK HACİMLİ YARI (büyüklük kontrolü)", d[d["hacim"] >= esik], rng)
    rapor("DÜŞÜK HACİMLİ YARI", d[d["hacim"] < esik], rng)

    print("\n===== 2+ AY ÜST ÜSTE ALINAN =====")
    for h in UFUKLAR:
        if f"g{h}" in d:
            print(f"{h} gün")
            satir("seri 2+", d[d["seri"] >= 2].dropna(subset=[f"g{h}"]), h)

    print("\nOkuma: fark = tüm hisse ortalamasına göre puan. Şans oranı %5 altıysa ciddiye alınır;")
    print("çok sayıda satır olduğu için tek bir iyi satır kanıt sayılmaz.")


if __name__ == "__main__":
    main()
