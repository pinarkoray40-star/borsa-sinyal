"""
uyumsuzluk_test.py - günlük "uyumsuzluk (divergence)" sinyali testi

Sitedeki hiçbir dosyaya DOKUNMAZ. Son 5 yıl, tüm BIST, günlük veri (dip_gunluk_test.py ile aynı veri).

Boğa uyumsuzluğu: fiyat bir önceki dipten DAHA DÜŞÜK dip yapıyor, gösterge DAHA YÜKSEK dip yapıyor.
Ayı uyumsuzluğu (kontrol): fiyat daha yüksek tepe, gösterge daha düşük tepe.

Göstergeler: RSI(14), MACD histogramı (12,26,9), OBV.
Bakış sızıntısı yok: bir dip, sağında K=3 gün daha yüksek kapanış gelince onaylanır; sinyal ve giriş
onay gününün kapanışıdır (o gün elimizde olan veriyle).
İki dip arası 8-60 işlem günü. Fiyat farkı en az %1, RSI farkı en az 2 puan.
Her varyantta işlem hacmi en düşük %30 hisse hariç. Aynı hissede sinyalden sonra 21 gün yeni sinyal sayılmaz.

Ölçüm: giriş onay günü kapanışı, çıkış 5 / 20 / 60 işlem günü sonra, maliyet %0,8 (gidiş-dönüş).
Kıyas: o gün tüm likit hisselerin ortalaması (evren farkı), ay kümeli t, iki yarı, yıl yıl,
plasebo (aynı hisse, rastgele günler, 200 çekiliş).

Sonuç: ekrana, GitHub Actions özet sayfasına ve uyumsuzluk_sonuc.csv'ye yazılır.
Gereken: pip install yfinance pandas numpy
"""
import os

import numpy as np
import pandas as pd

import signals as S

HORIZONS = (5, 20, 60)
K = 3                 # dip/tepe onayı için sağdaki gün sayısı
MINLAG = 8            # iki dip arası en az gün
MAXLAG = 60           # iki dip arası en çok gün
PRICE_MARGIN = 0.01   # fiyat farkı en az %1
RSI_MARGIN = 2.0      # RSI farkı en az 2 puan
COOLDOWN = 21
COST = 0.8            # yüzde puan, gidiş-dönüş
DRAWS = 200
SEED = 7
MIN_N = 30


# ---------------------------------------------------------------- göstergeler
def rsi14(close, n=14):
    d = close.diff()
    up = d.clip(lower=0)
    dn = -d.clip(upper=0)
    au = up.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    ad = dn.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = au / ad
    return 100 - 100 / (1 + rs)


def macd_hist(close):
    e12 = close.ewm(span=12, adjust=False, min_periods=12).mean()
    e26 = close.ewm(span=26, adjust=False, min_periods=26).mean()
    m = e12 - e26
    sig = m.ewm(span=9, adjust=False, min_periods=9).mean()
    return m - sig


def obv_of(close, volume):
    sign = np.sign(close.diff()).fillna(0.0)
    return (sign * volume.fillna(0.0)).cumsum()


# ---------------------------------------------------------------- dip / tepe onayı
def pivot_onay(close):
    """t gününde True: (t-K) günü, çevresindeki 2K+1 günün en düşük (dip) / en yüksek (tepe) kapanışı."""
    w = 2 * K + 1
    c = close.shift(K)
    dip = (c == close.rolling(w).min()) & c.notna()
    tepe = (c == close.rolling(w).max()) & c.notna()
    return dip.fillna(False).to_numpy(), tepe.fillna(False).to_numpy()


def uyumsuzluk(close_arr, ind_arr, onay, boga, marj):
    """Her hisse için onay günlerinde bir önceki pivotla karşılaştırır. (T,N) bool döner."""
    T, N = close_arr.shape
    out = np.zeros((T, N), dtype=bool)
    for j in range(N):
        c = close_arr[:, j]
        x = ind_arr[:, j]
        prev = None
        for t in np.flatnonzero(onay[:, j]):
            p = t - K
            if prev is not None and MINLAG <= p - prev <= MAXLAG:
                if np.isfinite(c[p]) and np.isfinite(c[prev]) and np.isfinite(x[p]) and np.isfinite(x[prev]):
                    if boga:
                        if c[p] < c[prev] * (1 - PRICE_MARGIN) and x[p] > x[prev] + marj:
                            out[t, j] = True
                    else:
                        if c[p] > c[prev] * (1 + PRICE_MARGIN) and x[p] < x[prev] - marj:
                            out[t, j] = True
            prev = p
    return out


# ---------------------------------------------------------------- yardımcılar
def ileri(close, h):
    return (close.shift(-h) / close - 1).to_numpy() * 100


def sinyaller(mask):
    out_i, out_j = [], []
    for j in range(mask.shape[1]):
        last = -10**9
        for i in np.flatnonzero(mask[:, j]):
            if i - last >= COOLDOWN:
                out_i.append(i)
                out_j.append(j)
                last = i
    return np.array(out_i, dtype=int), np.array(out_j, dtype=int)


def kume_t(fark, kume):
    """Ay kümeli t: aynı aydaki sinyaller birlikte hareket edebilir."""
    n = len(fark)
    if n < 3:
        return np.nan
    m = fark.mean()
    e = fark - m
    s = pd.Series(e).groupby(kume).sum().to_numpy()
    se = np.sqrt((s ** 2).sum()) / n
    return float(m / se) if se > 0 else np.nan


def plasebo_hazirla(F):
    valid = np.isfinite(F)
    lens = valid.sum(axis=0)
    idxs = [np.flatnonzero(valid[:, j]) for j in range(F.shape[1])]
    cat = np.concatenate(idxs) if idxs else np.array([], dtype=int)
    starts = np.concatenate([[0], np.cumsum(lens)[:-1]]).astype(int)
    return cat, starts, lens


def plasebo_orani(F, jj, gercek, pb, rng):
    """Aynı hisseler, rastgele günler: ortalama fark gerçeği geçen çekiliş oranı (%)."""
    cat, starts, lens = pb
    l = lens[jj]
    ok = l > 0
    jj = jj[ok]
    l = l[ok]
    if len(jj) == 0:
        return np.nan
    gec = 0
    for _ in range(DRAWS):
        pick = cat[starts[jj] + (rng.random(len(jj)) * l).astype(int)]
        if F[pick, jj].mean() >= gercek:
            gec += 1
    return gec / DRAWS * 100


def varyantlar(feat, close_arr, rsi_arr, hi60_arr):
    """Varyant adı -> (T,N) bool maske."""
    b = {k: feat["boga_" + k] for k in ("rsi", "macd", "obv")}
    a = {k: feat["ayi_" + k] for k in ("rsi", "macd", "obv")}
    # pivottaki RSI (onaydan K gün önce)
    rsi_p = np.full_like(rsi_arr, np.nan)
    rsi_p[K:] = rsi_arr[:-K]
    asagi = (1 - close_arr / hi60_arr) >= 0.20
    V = {
        "BOĞA RSI": b["rsi"],
        "BOĞA MACD": b["macd"],
        "BOĞA OBV": b["obv"],
        "BOĞA RSI + MACD": b["rsi"] & b["macd"],
        "BOĞA RSI + OBV": b["rsi"] & b["obv"],
        "BOĞA MACD + OBV": b["macd"] & b["obv"],
        "BOĞA üçü birden": b["rsi"] & b["macd"] & b["obv"],
        "BOĞA RSI + pivotta RSI<35": b["rsi"] & (rsi_p < 35),
        "BOĞA RSI + zirveden %20+ aşağıda": b["rsi"] & asagi,
        "AYI RSI (kontrol)": a["rsi"],
        "AYI MACD (kontrol)": a["macd"],
        "AYI OBV (kontrol)": a["obv"],
        "AYI RSI + MACD (kontrol)": a["rsi"] & a["macd"],
    }
    return V


def calistir(close, volume):
    T, N = close.shape
    c_arr = close.to_numpy()
    rsi = rsi14(close)
    mh = macd_hist(close)
    obv = obv_of(close, volume)
    dip, tepe = pivot_onay(close)

    feat = {}
    for ad, ind, marj in (("rsi", rsi, RSI_MARGIN), ("macd", mh, 0.0), ("obv", obv, 0.0)):
        x = ind.to_numpy()
        feat["boga_" + ad] = uyumsuzluk(c_arr, x, dip, True, marj)
        feat["ayi_" + ad] = uyumsuzluk(c_arr, x, tepe, False, marj)

    ciro = (close * volume).rolling(20).mean()
    likit = ciro.rank(axis=1, pct=True) >= 0.30
    gecerli = (likit & close.notna() & close.shift(60).notna()).to_numpy()

    hi60 = close.rolling(60).max().to_numpy()
    V = varyantlar(feat, c_arr, rsi.to_numpy(), hi60)

    idx = close.index
    kume_gun = (idx.year * 12 + idx.month).to_numpy()
    yillar = idx.year.to_numpy()
    yil_listesi = sorted(set(yillar.tolist()))
    rng = np.random.default_rng(SEED)

    fwd, mk, F, PB = {}, {}, {}, {}
    for h in HORIZONS:
        fwd[h] = ileri(close, h)
        a = np.where(gecerli, fwd[h], np.nan)
        with np.errstate(all="ignore"):
            mk[h] = np.nanmean(a, axis=1)
        F[h] = np.where(gecerli, fwd[h] - mk[h][:, None], np.nan)
        PB[h] = plasebo_hazirla(F[h])

    rows = []
    for ad, mask in V.items():
        mask = mask & gecerli
        ii, jj = sinyaller(mask)
        for h in HORIZONS:
            r = {"varyant": ad, "h": h}
            ret = fwd[h][ii, jj] if len(ii) else np.array([])
            fark = F[h][ii, jj] if len(ii) else np.array([])
            ok = np.isfinite(ret) & np.isfinite(fark)
            ret, fark, ti, tj = ret[ok], fark[ok], ii[ok], jj[ok]
            n = len(ret)
            r["n"] = n
            if n == 0:
                rows.append(r)
                continue
            r["net_ort"] = float(ret.mean() - COST)
            r["net_med"] = float(np.median(ret) - COST)
            r["kazan_pct"] = float(((ret - COST) > 0).mean() * 100)
            r["fark"] = float(fark.mean())
            r["fark_med"] = float(np.median(fark))
            r["t_kume"] = kume_t(fark, kume_gun[ti])
            ilk = ti < T // 2
            r["y1"] = float(fark[ilk].mean()) if ilk.sum() >= 10 else np.nan
            r["y2"] = float(fark[~ilk].mean()) if (~ilk).sum() >= 10 else np.nan
            r["plasebo_pct"] = plasebo_orani(F[h], tj, fark.mean(), PB[h], rng) if n >= 10 else np.nan
            for y in yil_listesi:
                m = yillar[ti] == y
                r[f"yil{y}_n"] = int(m.sum())
                r[f"yil{y}"] = float(fark[m].mean()) if m.sum() >= 8 else np.nan
            rows.append(r)
    res = pd.DataFrame(rows)
    evren = {h: float(np.nanmean(np.where(gecerli, fwd[h], np.nan))) for h in HORIZONS}
    return res, evren, yil_listesi


# ---------------------------------------------------------------- rapor
def rapor(res, evren, yil_listesi, n_hisse, ilk_tarih, son_tarih):
    f = lambda x, d=2: "—" if pd.isna(x) else f"{x:+.{d}f}"
    g = lambda x: "—" if pd.isna(x) else f"{x:.0f}"
    L = ["# Günlük uyumsuzluk (divergence) testi\n",
         f"{n_hisse} hisse, {ilk_tarih} - {son_tarih}. Giriş = dip/tepe onay gününün kapanışı (onay = sağda {K} gün). "
         f"Maliyet %{COST} dahil (Net sütunları). Fark = hissenin getirisi - o gün tüm likit hisselerin ortalaması. "
         "t = ay kümeli. Plasebo = aynı hisseler rastgele günler, ortalama farkı gerçeği geçen çekiliş yüzdesi "
         "(küçük olması iyi: %5 altı anlamlı).\n"]
    for h in HORIZONS:
        L += [f"## {h} işlem günü sonra (evren ortalaması {evren[h]:+.2f}%)\n",
              "| Varyant | Sinyal | Net ort. % | Net med. % | Kazanan % | Evren farkı | Med. fark | t (küme) | Yarı 1 | Yarı 2 | Plasebo ≥ gerçek % |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        for _, r in res[res["h"] == h].iterrows():
            n = int(r["n"])
            guv = "" if n >= MIN_N else " ⚠"
            L.append("| %s%s | %d | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                r["varyant"], guv, n, f(r.get("net_ort")), f(r.get("net_med")), g(r.get("kazan_pct")),
                f(r.get("fark")), f(r.get("fark_med")), f(r.get("t_kume"), 1),
                f(r.get("y1")), f(r.get("y2")), g(r.get("plasebo_pct"))))
        L.append("")
    h = 20
    L += [f"## Yıl yıl evren farkı ({h} gün, sinyal sayısı parantezde, 8'den azsa —)\n",
          "| Varyant | " + " | ".join(str(y) for y in yil_listesi) + " |",
          "|---|" + "---|" * len(yil_listesi)]
    for _, r in res[res["h"] == h].iterrows():
        hucre = []
        for y in yil_listesi:
            v = r.get(f"yil{y}")
            n = r.get(f"yil{y}_n")
            hucre.append("—" if pd.isna(v) else f"{v:+.1f} ({int(n)})")
        L.append(f"| {r['varyant']} | " + " | ".join(hucre) + " |")
    L += ["",
          f"⚠ = {MIN_N}'dan az sinyal.",
          "Nasıl okunur: boğa uyumsuzluğu çalışıyorsa (1) evren farkı artıda ve medyan fark da artıda, (2) t (küme) en az 2,5-3, "
          "(3) Yarı 1 ve Yarı 2 ikisi de artıda, (4) plasebo ≥ gerçek %5 altında, (5) yıl yıl çoğunlukla artıda, "
          "(6) AYI kontrol satırları boğadan belirgin kötü olmalı. Bunlardan biri tutmuyorsa tesadüf say.",
          "Uyarılar: güncel hisse listesi kullanıldığı için delist olmuş hisseler yok (iyimser). 13 varyant x 3 süre denendi, "
          "tesadüfen iyi görünen satır çıkabilir; yalnızca tutarlı olanı ciddiye al. Küçük hisselerde gerçek kayma %0,8'den büyük olabilir."]
    return "\n".join(L)


def main():
    import yfinance  # noqa: F401
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol, 5 yıllık günlük veri indiriliyor...")
    close, volume = S.fetch_all(symbols, "5y")
    print(f"{close.shape[1]} hisse, {close.shape[0]} gün")
    res, evren, yil_listesi = calistir(close, volume)
    res.to_csv("uyumsuzluk_sonuc.csv", index=False, encoding="utf-8-sig")
    txt = rapor(res, evren, yil_listesi, close.shape[1], f"{close.index[0]:%d.%m.%Y}", f"{close.index[-1]:%d.%m.%Y}")
    print(txt)
    ozet = os.environ.get("GITHUB_STEP_SUMMARY")
    if ozet:
        with open(ozet, "a", encoding="utf-8") as fh:
            fh.write(txt + "\n")


if __name__ == "__main__":
    main()
