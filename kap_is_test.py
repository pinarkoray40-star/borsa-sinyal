"""kap_is_test.py - KAP 'Yeni Is Iliskisi', 'Ihale Sureci / Sonucu', 'Sozlesme Imzalanmasi' bildirimlerinin olay testi.
Hicbir dosyayi degistirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kap_is_test_rapor.txt).

Giris: bildirimden sonraki ilk seans kapanisi (gunici bildirimde 17:30'dan once yayinlananlar ayni gun kapanis,
sonrakiler ve tatil bildirimleri ilk acik gun kapanisi). E2 = bir gun sonraki kapanis (daha temkinli).
Getiri: giristen H=1/5/20/60 gun sonrasi, ayni gunlerin likit evren ortalamasina gore fark (puan).
Likit evren: 20 gun medyan TL hacmi en dusuk %30 haric. Ayni hisse + ayni konu 14 gun icinde tekrar ederse ilki alinir.
t_hisse = hisse bazli, t_gun = giris gunu bazli kumelenme duzeltmeli t.
Plasebo: ayni hisseler, rastgele gunler (200 cekilis); geceni orani = plaseboda ortalamasi gerceginden buyuk olanlar.
Not: hisse listesi bugunun listesi (hayatta kalma yanliligi); tutar/taraf bilgisi yok; gunici bildirimde ayni gun kapanisa
girmek hafif iyimser. Yatirim tavsiyesi degildir.
"""
import warnings

import numpy as np
import pandas as pd

import kuyruk_gelistir as KG
import signals as S

warnings.filterwarnings("ignore")

LINES = []
MALIYET = 0.8
H = (1, 5, 20, 60)
ADV_ESIK = 0.30
PLASEBO = 200
GRUPAD = {"YIS": "YENI IS ILISKISI", "IHALE": "IHALE SURECI / SONUCU", "SOZ": "SOZLESME IMZALANMASI"}


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def grup_bul(konu):
    k = str(konu)
    if k.startswith("Yeni"):
        return "YIS"
    if "hale" in k:
        return "IHALE"
    if "zle" in k:
        return "SOZ"
    return ""


def olaylari_oku():
    df = pd.read_csv("kap_is_olaylar.csv", dtype=str).fillna("")
    df["t"] = pd.to_datetime(df["yayin"], format="%d.%m.%Y %H:%M:%S", errors="coerce")
    df = df[df["t"].notna()].copy()
    df["kodlar"] = df["kodlar"].str.replace(" ", "").str.upper()
    df = df[df["kodlar"].str.count(",") == 0]
    df = df[df["kodlar"] != ""].copy()
    df["kod"] = df["kodlar"]
    df["grup"] = df["konu"].map(grup_bul)
    df = df[df["grup"] != ""].copy()
    df["bilgili"] = df["baslik"].str.strip().str.len() > df["konu"].str.strip().str.len() + 12
    return df


def tekillestir(ev, gun=14):
    ev = ev.sort_values("t")
    keep, son = [], {}
    for k, g, t in zip(ev["kod"], ev["grup"], ev["t"]):
        key = (k, g)
        if key in son and (t - son[key]).days < gun:
            keep.append(False)
            continue
        son[key] = t
        keep.append(True)
    return ev[np.array(keep)]


def ileri(C, h):
    F = np.full(C.shape, np.nan)
    with np.errstate(all="ignore"):
        F[:-h] = C[h:] / C[:-h] - 1
    return np.clip(F, -0.9, 3.0)


def evren_ort(F, lik):
    ok = lik & np.isfinite(F)
    s = np.where(ok, F, 0.0).sum(axis=1)
    n = ok.sum(axis=1)
    return np.where(n >= 30, s / np.maximum(n, 1), np.nan)


def run(ev, close, volume):
    close = close.copy()
    volume = volume.copy()
    ad = [str(c).upper().replace(".IS", "") for c in close.columns]
    close.columns = ad
    volume.columns = ad
    dates = pd.DatetimeIndex(close.index)
    if dates.tz is not None:
        dates = dates.tz_localize(None)
    dv = dates.values.astype("datetime64[ns]")
    C = close.to_numpy(dtype=float)
    T, N = C.shape
    tlv = (close * volume).rolling(20, min_periods=15).median().to_numpy(dtype=float)
    with np.errstate(all="ignore"):
        thr = np.nanquantile(tlv, ADV_ESIK, axis=1)
    lik = np.isfinite(tlv) & (tlv >= thr[:, None])
    kol = {}
    for i, c in enumerate(ad):
        kol.setdefault(c, i)

    EX = {}
    for h in H:
        F = ileri(C, h)
        U = evren_ort(F, lik)
        EX[h] = np.where(lik, (F - U[:, None]) * 100, np.nan)
    F0 = np.full(C.shape, np.nan)
    with np.errstate(all="ignore"):
        F0[1:] = np.clip(C[1:] / C[:-1] - 1, -0.9, 3.0)
    U0 = evren_ort(F0, lik)
    TEPKI = np.where(lik, (F0 - U0[:, None]) * 100, np.nan)

    n_ham = len(ev)
    ev = ev[ev["kod"].isin(kol)].copy()
    n_kod = len(ev)
    ev = tekillestir(ev)
    n_tek = len(ev)
    ev["j"] = ev["kod"].map(kol)
    gun = ev["t"].dt.normalize().to_numpy().astype("datetime64[ns]")
    pos = dv.searchsorted(gun, side="left")
    isg = (pos < T) & (dv[np.minimum(pos, T - 1)] == gun)
    dk = (ev["t"].dt.hour * 60 + ev["t"].dt.minute).to_numpy()
    gunici = isg & (dk < 17 * 60 + 30)
    e = np.where(isg & ~gunici, pos + 1, pos)
    ev["e"] = e
    ev["gunici"] = gunici
    ev = ev[ev["e"] < T - 1].copy()
    ok = np.isfinite(C[ev["e"].to_numpy(), ev["j"].to_numpy()]) & lik[ev["e"].to_numpy(), ev["j"].to_numpy()]
    ev = ev[ok].copy()
    ev["yil"] = ev["t"].dt.year

    out(f"Fiyat verisi: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse. Bildirim: tek kodlu {n_ham}, "
        f"fiyati olan {n_kod}, tekillestirilmis {n_tek}, likit ve giris fiyatli {len(ev)}.")
    for g, a in GRUPAD.items():
        d = ev[ev["grup"] == g]
        out(f"  {a}: {len(d)} olay, {d['kod'].nunique()} hisse, gunici %{d['gunici'].mean() * 100:.0f}")

    def tcl(x, g):
        n = len(x)
        m = x.mean()
        sg = pd.Series(x - m).groupby(g).sum()
        se = np.sqrt((sg ** 2).sum()) / n
        return m / se if se > 0 else np.nan

    def deger(d, h, ofs=0):
        e_ = d["e"].to_numpy() + ofs
        j_ = d["j"].to_numpy()
        iyi = e_ < T
        x = np.full(len(d), np.nan)
        x[iyi] = EX[h][e_[iyi], j_[iyi]]
        return x, e_, j_

    def tablo(baslik, d, ofs=0):
        out()
        out(f"{baslik} (n={len(d)})")
        if len(d) < 8:
            out("  n<8, atlandi")
            return
        for h in H:
            x, e_, j_ = deger(d, h, ofs)
            ok_ = np.isfinite(x)
            if ok_.sum() < 8:
                continue
            xx, ee, jj = x[ok_], e_[ok_], j_[ok_]
            out(f"  H{h:<3} n{len(xx):<5} ort {xx.mean():+6.2f}  med {np.median(xx):+6.2f}  poz %{(xx > 0).mean() * 100:3.0f}"
                f"  t_hisse {tcl(xx, jj):+5.1f}  t_gun {tcl(xx, ee):+5.1f}")
        x20, _, _ = deger(d, 20, ofs)
        if np.isfinite(x20).sum() >= 8:
            out(f"  H20 maliyet sonrasi (%{MALIYET}): {np.nanmean(x20) - MALIYET:+.2f}")

    def ayrintilar(baslik, d, ofs=0):
        d = d.sort_values("t")
        yar = d["t"].median()
        for h in (5, 20):
            x, _, _ = deger(d, h, ofs)
            parca = []
            for y in sorted(d["yil"].unique()):
                m = (d["yil"].to_numpy() == y) & np.isfinite(x)
                parca.append(f"{y}: n{m.sum()} {np.nanmean(x[m]):+.1f}" if m.sum() >= 5 else f"{y}: n{m.sum()} -")
            y1 = (d["t"].to_numpy() <= yar.to_datetime64()) & np.isfinite(x)
            y2 = (d["t"].to_numpy() > yar.to_datetime64()) & np.isfinite(x)
            out(f"  yil yil H{h}: " + " | ".join(parca))
            out(f"  yarilar H{h}: Y1 n{y1.sum()} {np.nanmean(x[y1]):+.2f} | Y2 n{y2.sum()} {np.nanmean(x[y2]):+.2f}")

    def tepki(d, ofs=0):
        e_ = d["e"].to_numpy() + ofs
        j_ = d["j"].to_numpy()
        iyi = e_ < T
        v = TEPKI[e_[iyi], j_[iyi]]
        v = v[np.isfinite(v)]
        if len(v):
            out(f"  giris gunune kadar gelen tepki (evren farki): ort {v.mean():+.2f} med {np.median(v):+.2f}")

    def plasebo(d, h):
        x, _, j_ = deger(d, h)
        ok_ = np.isfinite(x)
        if ok_.sum() < 8:
            return
        gercek = x[ok_].mean()
        rng = np.random.default_rng(7 + h)
        cache = {}
        ort = np.zeros(PLASEBO)
        n = 0
        for j in j_[ok_]:
            if j not in cache:
                col = EX[h][:, j]
                cache[j] = col[np.isfinite(col)]
            v = cache[j]
            if len(v) == 0:
                continue
            ort += v[(rng.random(PLASEBO) * len(v)).astype(int)]
            n += 1
        ort /= max(n, 1)
        out(f"  plasebo H{h}: gercek {gercek:+.2f} vs plasebo ort {ort.mean():+.2f}, plaseboda >= gercek %{(ort >= gercek).mean() * 100:.0f}")

    yis = ev[ev["grup"] == "YIS"]
    tablo("YENI IS ILISKISI - tumu (E1: bildirim sonrasi ilk kapanis)", yis)
    tepki(yis)
    ayrintilar("yis", yis)
    plasebo(yis, 5)
    plasebo(yis, 20)
    tablo("YENI IS ILISKISI - gunici (17:30 oncesi)", yis[yis["gunici"]])
    tablo("YENI IS ILISKISI - aksam / gece / tatil", yis[~yis["gunici"]])
    tablo("YENI IS ILISKISI - ozeti bilgili (taraf / konu yazili)", yis[yis["bilgili"]])
    ayrintilar("yis bilgili", yis[yis["bilgili"]])
    tablo("YENI IS ILISKISI - ozeti bos (sadece baslik)", yis[~yis["bilgili"]])
    tablo("YENI IS ILISKISI - tumu, E2 (bir gun sonra giris)", yis, ofs=1)

    ih = ev[ev["grup"] == "IHALE"]
    tablo("IHALE SURECI / SONUCU - tumu", ih)
    tepki(ih)
    ayrintilar("ihale", ih)
    plasebo(ih, 5)
    plasebo(ih, 20)
    tablo("IHALE SURECI / SONUCU - ozeti bilgili", ih[ih["bilgili"]])
    tablo("IHALE SURECI / SONUCU - aksam / gece / tatil", ih[~ih["gunici"]])

    sz = ev[ev["grup"] == "SOZ"]
    tablo("SOZLESME IMZALANMASI - tumu", sz)
    tablo("SOZLESME IMZALANMASI - TSPOR haric", sz[sz["kod"] != "TSPOR"])

    out()
    out("Not: hisse listesi bugunun listesi (hayatta kalma yanliligi); bildirimde tutar/taraf bilgisi kullanilmadi; "
        "gunici bildirimde ayni gun kapanisa girmek hafif iyimser (E2 daha temkinli); cok sayida kesit bakildi, "
        "tek basina kanit degil.")


def main():
    ev = olaylari_oku()
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(ev, close, volume)
    with open("kap_is_test_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
