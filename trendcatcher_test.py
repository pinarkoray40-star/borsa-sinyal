"""TrendCatcher Pro testi: indikatör sinyali, aynı gün rastgele likit hisseden iyi mi?"""
import re
import numpy as np
import pandas as pd

LISTE = "bist_symbols.txt"
MALIYET = 0.8          # alış + satış toplam %
MIN_HACIM = 300_000
HATALI_SICRAMA = 0.25  # günlük %25 üstü hareket: veri hatası / bölünme say

# ad: (stop %, hedef %, azami gün)
CIKISLAR = {
    "stop1.8 hedef3.5": (1.8, 3.5, 20),
    "stop1.8 hedef6":   (1.8, 6.0, 20),
    "stopsuz 5 gün":    (None, None, 5),
    "stopsuz 20 gün":   (None, None, 20),
    "stopsuz 60 gün":   (None, None, 60),
}


def yukle():
    import yfinance as yf
    with open(LISTE, encoding="utf-8") as f:
        kodlar = [k.upper().replace(".IS", "") for k in re.split(r"[\s,;]+", f.read()) if k]
    kodlar = sorted(set(kodlar))
    veri = {}
    for i in range(0, len(kodlar), 50):
        grup = [k + ".IS" for k in kodlar[i:i + 50]]
        ham = yf.download(grup, period="5y", interval="1d", auto_adjust=True,
                          group_by="ticker", progress=False, threads=True)
        for t in grup:
            try:
                df = ham[t][["Open", "High", "Low", "Close", "Volume"]].dropna()
            except KeyError:
                continue
            if len(df) >= 130:
                veri[t[:-3]] = df
        print(f"indirildi: {min(i + 50, len(kodlar))}/{len(kodlar)}", flush=True)
    return veri


def sinyaller(df):
    o, l, c, v = df["Open"], df["Low"], df["Close"], df["Volume"]
    ema9 = c.ewm(span=9, adjust=False).mean()
    ema21 = c.ewm(span=21, adjust=False).mean()
    fark = c.diff()
    yukari = fark.clip(lower=0).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    asagi = (-fark.clip(upper=0)).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    rsi = 100 - 100 / (1 + yukari / asagi)

    hacim = v > MIN_HACIM
    dipte = l <= l.rolling(20).min() * 1.015
    kesti = (c > ema9) & (c.shift() <= ema9.shift())
    yesil = c > o

    eski = hacim & dipte & kesti & yesil & (ema9 > ema21) & (rsi > 32) & (rsi < 65)
    yeni = (hacim & kesti & yesil & (rsi < 65)
            & (dipte.astype(int).rolling(5).sum() > 0)
            & (rsi.rolling(5).min() < 40))
    return {"ESKI kod": eski, "YENI v2": yeni}


def sonuclar(df, stop, hedef, gun):
    """Her gün için: sinyal o gün gelseydi, ertesi açılışta alınan işlemin net %'si."""
    o, h, l, c = (df[k].to_numpy(float) for k in ["Open", "High", "Low", "Close"])
    n = len(c)
    bozuk = np.zeros(n, bool)
    bozuk[1:] = np.abs(c[1:] / c[:-1] - 1) > HATALI_SICRAMA
    cikti = np.full(n, np.nan)
    for i in range(n - 1):
        g = i + 1
        giris = o[g]
        if not giris > 0:
            continue
        son = g + gun - 1
        sat = None
        for j in range(g, min(son + 1, n)):
            if bozuk[j]:
                break
            if stop is not None:
                sp = giris * (1 - stop / 100)
                hp = giris * (1 + hedef / 100)
                if l[j] <= sp:                 # ikisi aynı gündeyse önce stop say
                    sat = min(o[j], sp)
                    break
                if h[j] >= hp:
                    sat = max(o[j], hp)
                    break
            if j == son:
                sat = c[j]
        if sat is not None:
            cikti[i] = (sat / giris - 1) * 100 - MALIYET
    return pd.Series(cikti, index=df.index)


def t_aylik(fark):
    """t değeri: aynı aydaki işlemler bağımsız sayılmaz."""
    ay = fark.groupby(fark.index.to_period("M")).mean()
    if len(ay) < 6 or ay.std() == 0:
        return np.nan
    return ay.mean() / (ay.std() / np.sqrt(len(ay)))


def calistir(veri):
    tum = {k: sinyaller(df) for k, df in veri.items()}
    adlar = list(next(iter(tum.values())).keys())
    sig = {a: pd.DataFrame({k: tum[k][a] for k in veri}).sort_index().eq(True) for a in adlar}
    likit = pd.DataFrame({k: df["Volume"] > MIN_HACIM for k, df in veri.items()}).sort_index().eq(True)
    gunler = likit.index
    orta = gunler[len(gunler) // 2]
    print(f"\nhisse {len(veri)} | {gunler[0].date()} - {gunler[-1].date()} | maliyet %{MALIYET}")
    print("giriş: ertesi gün açılış | taban: aynı gün tüm likit hisselerin ortalaması\n")

    for cikis, (stop, hedef, gun) in CIKISLAR.items():
        r = pd.DataFrame({k: sonuclar(df, stop, hedef, gun) for k, df in veri.items()}).sort_index()
        taban = r.where(likit).mean(axis=1)
        print(f"=== {cikis} ===")
        for a in adlar:
            s = r.where(sig[a]).stack().dropna()
            if len(s) < 30:
                print(f"{a:20s} işlem {len(s)} (yorum için az)")
                continue
            tarih = s.index.get_level_values(0)
            fark = pd.Series(s.to_numpy() - taban.reindex(tarih).to_numpy(), index=tarih)
            y1, y2 = fark[fark.index < orta].mean(), fark[fark.index >= orta].mean()
            t = t_aylik(fark)
            gecti = s.mean() > 0 and y1 > 0 and y2 > 0 and t >= 2.5
            print(f"{a:20s} işlem {len(s):5d} | net ort {s.mean():+6.2f} medyan {s.median():+6.2f} "
                  f"kazanan %{(s > 0).mean() * 100:2.0f} | tabana fark {fark.mean():+6.2f} "
                  f"(Y1 {y1:+.2f} Y2 {y2:+.2f}) t={t:.1f} | {'GEÇTİ' if gecti else 'geçmedi'}")
        print()

    print("=== SON 5 GÜNÜN SİNYALLERİ (YENI v2) ===")
    son = sig["YENI v2"].tail(5).stack()
    for tarih, kod in son[son].index:
        print(tarih.date(), kod)
    if not son.any():
        print("yok")


if __name__ == "__main__":
    calistir(yukle())
