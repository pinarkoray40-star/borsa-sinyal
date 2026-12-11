"""Icerden alim olay testi (PDF ek metninden yon ayristirmali).
Girdi: kap_icerden_ek.csv (kap_icerden_ek_topla.py ciktisi: no, yayin, ilgili, bildiren, bofa, ek_sayi, ek_uzun, metin).
1) Metinden yon (alim/satim), TL tutar, bildiren adi/tur ayristirilir; kapsam raporu basilir.
2) Gruplar: AL_sahip, SAT_sahip, AL_kurum, SAT_kurum (kurum = portfoy/banka/fon/aracı kurum), belirsiz.
3) Giris: yayin gununden SONRAKI ilk seansin kapanisi. 5/20/60 gun, likit evrenin ortalamasina gore fark (puan).
4) Taban: ayni hisselerin rastgele gunleri (200 tekrar). Ay kumeli t, iki yari, medyan, pozitif orani.
Yatirim tavsiyesi degildir."""
import re
import sys

import numpy as np
import pandas as pd

HORIZON = (5, 20, 60)
SEED = 11
CIKTI = "kap_icerden_ek_olay.csv"
KURUM_RX = re.compile(r"portf|\bfon\b|\bfonu\b|menkul|bank|securities|capital|asset management|emeklilik|sigorta|"
                      r"yat[ıi]r[ıi]m ortakl|aracı|araci|morgan|goldman|citi|ubs\b|jpmorgan|merrill|credit|deutsche|"
                      r"barclays|invest", re.I)
SAYI = r"-?\d[\d.]*(?:,\d+)?"


def sayi(x):
    x = x.strip().replace(".", "").replace(",", ".")
    try:
        return float(x)
    except ValueError:
        return np.nan


def konu(t):
    m = re.search(r"Konu\s+(.{0,70}?)(?:B[İI]LD[İI]R[İI]M|:|/)", t, re.I)
    return m.group(1).strip().lower() if m else ""


def ayristir(t, bildiren):
    """-> yon, tutar_tl, bildiren_ad, gorev"""
    yon = ""
    # 1) tablo: tarih + alim nominal + satim nominal + net
    alim = satim = 0.0
    bulundu = False
    for m in re.finditer(r"(\d{2}/\d{2}/\d{4})\s+(" + SAYI + r")\s+(" + SAYI + r")\s+(" + SAYI + r")", t):
        a, s_, n = sayi(m.group(2)), sayi(m.group(3)), sayi(m.group(4))
        if np.isnan(a) or np.isnan(s_):
            continue
        alim += a
        satim += s_
        bulundu = True
    if bulundu and (alim > 0 or satim > 0):
        net = alim - satim
        yon = "alim" if net > 0 else ("satim" if net < 0 else "")
    # 2) baslik
    if not yon:
        k = konu(t)
        if "sat" in k and "al" in k and "satın" not in k:
            yon = ""
        elif "satın al" in k or "satin al" in k or (k.startswith("pay al") and "sat" not in k):
            yon = "alim"
        elif "sat" in k:
            yon = "satim"
    # 3) aciklama
    if not yon:
        ta = re.search(r"([\d.]+(?:,\d+)?)\s*TL\s*tutar[ıi]nda\s+(al[ıi][şs]|sat[ıi][şs])", t, re.I)
        if ta:
            yon = "alim" if ta.group(2).lower().startswith("al") else "satim"
    tm = re.search(r"([\d.]+,\d{2})\s*TL\s*tutar", t)
    tutar = sayi(tm.group(1)) if tm else np.nan
    ad = ""
    m = re.search(r"Ticaret [ÜU]nvan[ıi]\s*(.+?)\s*:", t)
    if m:
        ad = m.group(1)
    else:
        m = re.search(r"kapsam[ıi]nda\s+(.+?)\s+taraf[ıi]ndan", bildiren or "")
        ad = m.group(1) if m else ""
        if not ad:
            m = re.search(r"Ad[ıi]\s+Soyad[ıi]\s*(.+?)\s*:", t)
            ad = m.group(1) if m else ""
    gm = re.search(r"G[öo]revi\s*(.+?)\s*:", t)
    return yon, tutar, ad.strip()[:80], (gm.group(1).strip()[:60] if gm else "")


def evren_ort(df, liq):
    A, L = df.values, liq.values
    out = np.full(len(df), np.nan)
    for i in range(len(df)):
        x = A[i][L[i] & ~np.isnan(A[i])]
        if len(x) >= 50:
            lo, hi = np.quantile(x, [0.01, 0.99])
            out[i] = np.clip(x, lo, hi).mean()
    return pd.Series(out, index=df.index)


def veri():
    import bilanco_test as bt
    from tavan_aday import sembol_oku
    closes, tl = bt.fiyatlar(sembol_oku())
    tl = tl.reindex(index=closes.index, columns=closes.columns)
    return closes, tl


def olaylar(yol, closes, tl):
    k = pd.read_csv(yol, dtype=str, keep_default_na=False)
    print(f"kayit: {len(k)}, BofA isaretli: {(k['bofa'] == '1').sum()}, ek yok: {(k['ek_sayi'] == '0').sum()}, "
          f"metinli: {(k['ek_uzun'].astype(float) >= 50).sum()}")
    td = pd.to_datetime(k["yayin"], format="%d.%m.%Y %H:%M:%S", errors="coerce")
    print("tarih araligi:", td.min(), "->", td.max())
    print("aya gore kayit:", td.dt.to_period("M").astype(str).value_counts().sort_index().to_dict())
    k = k[(k["bofa"] != "1") & (k["metin"].str.len() >= 50)].copy()
    rows = []
    for r in k.itertuples():
        yon, tutar, ad, gorev = ayristir(r.metin, r.bildiren)
        rows.append((yon, tutar, ad, gorev))
    k[["yon", "tutar", "ad", "gorev"]] = pd.DataFrame(rows, index=k.index)
    print("yon dagilimi:", k["yon"].replace("", "belirsiz").value_counts().to_dict())
    k["kurum"] = (k["ad"].str.contains(KURUM_RX) | k["bildiren"].str.contains(KURUM_RX)).astype(int)
    k["grup"] = np.where(k["yon"] == "", "belirsiz",
                         k["yon"].str.upper().str[:3].map({"ALI": "AL", "SAT": "SAT"}).fillna("?")
                         + np.where(k["kurum"] == 1, "_kurum", "_sahip"))
    k["dt"] = pd.to_datetime(k["yayin"], format="%d.%m.%Y %H:%M:%S", errors="coerce")
    k = k.dropna(subset=["dt"])
    k["kod"] = k["ilgili"].str.split(",")
    k = k.explode("kod")
    k["kod"] = k["kod"].str.strip()
    n_kod = k["kod"].isin(closes.columns).mean()
    print(f"hisse kodu fiyat verisinde: %{n_kod * 100:.0f}")
    k = k[k["kod"].isin(closes.columns)].copy()
    print("grup dagilimi (hisseli):", k["grup"].value_counts().to_dict())
    print("en sik bildiren (ilk 15):", k["ad"].value_counts().head(15).to_dict())
    print("en sik gorev (ilk 10):", k["gorev"].value_counts().head(10).to_dict())

    idx = closes.index
    med60 = tl.rolling(60, min_periods=30).median()
    liq = med60.rank(axis=1, pct=True) >= 0.3
    fwd = {h: closes.shift(-h) / closes - 1 for h in HORIZON}
    U = {h: evren_ort(fwd[h], liq).values for h in HORIZON}
    d0 = k["dt"].dt.normalize().values
    pe = idx.searchsorted(d0, side="right")  # yayin gununden sonraki ilk seans
    k["pe"] = pe
    k = k[(k["pe"] < len(idx) - 1) & (k["pe"] >= 60)].copy()
    pe = k["pe"].values
    ci = closes.columns.get_indexer(k["kod"])
    k["tarih"] = idx[pe]
    k["kume"] = k["tarih"].dt.to_period("M").astype(str)
    for h in HORIZON:
        k[f"ex{h}"] = (fwd[h].values[pe, ci] - U[h][pe]) * 100
    k["likr"] = (med60.rank(axis=1, pct=True)).values[pe, ci]
    k["bil_vol"] = k["tutar"] / med60.values[pe, ci]
    k = k[(k["likr"] >= 0.3)].copy()
    # ayni hisse 10 seans icinde tekrar -> ilkini tut (grup bazli)
    k = k.sort_values("tarih")
    k["blok"] = k["pe"] // 10
    k = k.drop_duplicates(["kod", "grup", "blok"], keep="first")
    print(f"test olaylari (likit, tekil): {len(k)}")
    return k, fwd, U, liq, idx, closes


def kume_t(d, kol):
    m = d.groupby("kume")[kol].mean().dropna()
    if len(m) < 6:
        return np.nan
    sd = m.std(ddof=1)
    return m.mean() / (sd / np.sqrt(len(m))) if sd > 0 else 0.0


def taban(d, h, fwd, U, liq, idx, closes, rng, tekrar=200):
    """ayni hisselerin rastgele gunleri: ort fark dagilimi"""
    F = fwd[h].values
    Uh = U[h]
    L = liq.values
    ci = closes.columns.get_indexer(d["kod"])
    aday = []
    for c in ci:
        g = np.where(L[60:len(idx) - h - 1, c] & ~np.isnan(F[60:len(idx) - h - 1, c]))[0] + 60
        aday.append(g)
    out = []
    for _ in range(tekrar):
        v = []
        for c, g in zip(ci, aday):
            if len(g):
                t = rng.choice(g)
                v.append((F[t, c] - Uh[t]) * 100)
        out.append(np.nanmean(v))
    return np.array(out)


def rapor(k, fwd, U, liq, idx, closes):
    rng = np.random.default_rng(SEED)
    orta = k["tarih"].median()
    sat = []
    for g, d in k.groupby("grup"):
        for h in HORIZON:
            col = f"ex{h}"
            x = d[col].dropna()
            if len(x) < 10:
                continue
            t = kume_t(d, col)
            y1, y2 = d[d["tarih"] <= orta][col].mean(), d[d["tarih"] > orta][col].mean()
            tb = taban(d.dropna(subset=[col]), h, fwd, U, liq, idx, closes, rng)
            p = (tb >= x.mean()).mean() if x.mean() >= 0 else (tb <= x.mean()).mean()
            sat.append((g, h, len(x), x.mean(), x.median(), (x > 0).mean() * 100, t, y1, y2, np.nanmean(tb), p))
    t = pd.DataFrame(sat, columns=["grup", "h", "n", "ort", "med", "poz%", "t", "Y1", "Y2", "taban", "p_taban"])
    print("\n=== GRUP x UFUK (fark, puan; evrenin ortalamasina gore) ===")
    print(t.round(2).to_string(index=False))
    # buyuk alimlar: tutar / gunluk hacim
    a = k[k["grup"] == "AL_sahip"].dropna(subset=["bil_vol"])
    if len(a) >= 40:
        a = a.assign(boy=pd.qcut(a["bil_vol"], 3, labels=["kucuk", "orta", "buyuk"], duplicates="drop"))
        print("\n=== AL_sahip: alim tutari / gunluk hacim (uc kova) ===")
        for h in HORIZON:
            print(f"ufuk {h}g:", a.groupby("boy", observed=True)[f"ex{h}"].agg(["count", "mean", "median"]).round(2).to_dict("index"))
    t.to_csv("kap_icerden_ek_sonuc.csv", index=False)
    return t


def ozet(t):
    print("\n=== OZET ===")
    a = t[(t["grup"] == "AL_sahip") & (t["h"].isin([20, 60]))]
    saglam = a[(a["t"] >= 2) & (a["Y1"] > 0) & (a["Y2"] > 0) & (a["p_taban"] < 0.05)]
    if len(saglam):
        print("ALIM (sahip) icin SAGLAM aday ufuklar:", saglam[["h", "n", "ort", "t"]].round(2).to_dict("records"))
    else:
        print("ALIM (sahip): t>=2 + iki yari pozitif + taban p<0,05 birlikte saglanmadi -> sinyal yok")


def main():
    yol = sys.argv[1] if len(sys.argv) > 1 else "kap_icerden_ek.csv"
    closes, tl = veri()
    k, fwd, U, liq, idx, closes = olaylar(yol, closes, tl)
    t = rapor(k, fwd, U, liq, idx, closes)
    ozet(t)
    k.drop(columns=["metin"]).to_csv(CIKTI, index=False)


if __name__ == "__main__":
    main()
