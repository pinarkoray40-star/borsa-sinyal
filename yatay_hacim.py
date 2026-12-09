# -*- coding: utf-8 -*-
"""
Yatay hisselerde olagan disi hacim artisi testi (BIST, gunluk, ~5 yil, Yahoo).

Sinyal (sinyal gunu = i):
  - son W gun (i-1 ve oncesi) kapanis bandi dar: max/min - 1 <= BAND  ("yatay")
  - hacim, onceki 60 gun medyan hacminin >= K kati
  - gun yonu: yukari (>= +%2) / sakin (|getiri| < %2) / asagi (<= -%2)
  - likit: onceki 20 gun medyan TL hacim >= ADV_MIN
  - ayni hissede 21 gun ara (cooldown)
Giris: ertesi gun kapanisi. Maliyet %0,8.

Olcu 1: 20/60/120 gun sonra getiri - ayni giris gununde likit evren ortalamasi (puan)
Olcu 2: Kuyruk tarzi izleyen stop %25, azami 252 gun; ayni giris gunlerinde
        rastgele likit hisse (20 cekilis) ile kiyas.
"""
import os
import re
import sys
import time
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

MALIYET = 0.008
ADV_MIN = 2_000_000
VOL_PENCERE = 60
COOLDOWN = 21
YARI = pd.Timestamp("2024-07-01")
HORIZON = (20, 60, 120)
STOP = 0.25
MAXD = 252
RANDOM_N = 20
SEED = 11
PENCERE = (60, 120, 250)
BANTLAR = (0.30, 0.50)
KATLAR = (3, 5)
YONLER = ("yukari", "sakin", "asagi")
GUNLUK = 0.02
LIMIT_GUNLUK = 0.25  # bundan buyuk gunluk hareket veri hatasi sayilir


# ----------------------------------------------------------------- veri
def semboller():
    yol = "bist_symbols.txt"
    if not os.path.exists(yol):
        print("bist_symbols.txt bulunamadi (repo ana klasorunde olmali)")
        sys.exit(1)
    ham = open(yol, encoding="utf-8").read()
    out = []
    for t in re.split(r"[\s,;]+", ham):
        t = t.strip().upper().replace(".IS", "")
        if t and re.fullmatch(r"[A-Z0-9]{3,8}", t) and t not in out:
            out.append(t)
    return out


def veri_yukle(syms):
    import yfinance as yf

    closes, vols = {}, {}
    B = 80
    for k in range(0, len(syms), B):
        batch = [s + ".IS" for s in syms[k:k + B]]
        df = None
        for _ in range(3):
            try:
                df = yf.download(batch, period="5y", interval="1d",
                                 auto_adjust=True, group_by="ticker",
                                 threads=True, progress=False)
                if df is not None and not df.empty:
                    break
            except Exception:
                time.sleep(3)
        if df is None or df.empty:
            continue
        for s in batch:
            try:
                d = df[s] if isinstance(df.columns, pd.MultiIndex) else df
                c = d["Close"].dropna()
                if len(c) < 300:
                    continue
                v = d["Volume"].reindex(c.index)
                idx = pd.to_datetime(c.index)
                if getattr(idx, "tz", None) is not None:
                    idx = idx.tz_localize(None)
                idx = idx.normalize()
                c.index = idx
                v.index = idx
                c = c[~c.index.duplicated()]
                v = v[~v.index.duplicated()]
                closes[s[:-3]] = c
                vols[s[:-3]] = v
            except Exception:
                pass
        print(f"  veri: {min(k + B, len(syms))}/{len(syms)} istendi, {len(closes)} hisse", flush=True)
    C = pd.DataFrame(closes).sort_index()
    V = pd.DataFrame(vols).reindex(C.index)
    C = C[C.notna().sum(axis=1) >= 0.2 * C.shape[1]]
    V = V.reindex(C.index)
    C = C.ffill(limit=5)
    V = V.fillna(0).where(C.notna())
    return C, V


# ----------------------------------------------------------------- yardimci
def olaylar(mask):
    """Bool matris (T x N) -> cooldown'lu (i, j) listesi."""
    ev = []
    for j in range(mask.shape[1]):
        idx = np.flatnonzero(mask[:, j])
        last = -10 ** 9
        for i in idx:
            if i - last >= COOLDOWN:
                ev.append((int(i), j))
                last = i
    return ev


def kume_t(d, aylar):
    d = np.asarray(d, float)
    n = len(d)
    if n < 8:
        return np.nan
    m = d.mean()
    s = pd.Series(d - m).groupby(np.asarray(aylar)).sum()
    se = np.sqrt((s ** 2).sum()) / n
    return m / se if se > 0 else np.nan


def fx(x, d=1):
    if x is None or not np.isfinite(x):
        return "   -  "
    return f"{x:+.{d}f}"


def stop_sonuc(seg):
    peak = np.maximum.accumulate(seg)
    hit = np.flatnonzero(seg <= peak * (1 - STOP))
    k = hit[0] if hit.size else len(seg) - 1
    return seg[k] / seg[0] - 1


def ozet(ex, dt):
    ex = np.asarray(ex, float) * 100
    if len(ex) == 0:
        return None
    dt = pd.DatetimeIndex(dt)
    y1 = ex[dt < YARI]
    y2 = ex[dt >= YARI]
    return dict(
        n=len(ex), ort=ex.mean(), med=float(np.median(ex)),
        t=kume_t(ex, dt.strftime("%Y-%m")),
        y1=y1.mean() if len(y1) >= 5 else np.nan,
        y2=y2.mean() if len(y2) >= 5 else np.nan,
    )


# ----------------------------------------------------------------- ana test
def calistir(C, V, csv_yol="yatay_hacim_sinyaller.csv"):
    T, N = C.shape
    tick = list(C.columns)
    dates = C.index
    Cn = C.values.astype(float)
    prev = C.shift(1)
    ret1 = C / prev - 1
    vmed = V.shift(1).rolling(VOL_PENCERE, min_periods=40).median()
    vk = V / vmed.where(vmed > 0)
    adv = (C * V).shift(1).rolling(20, min_periods=15).median()
    OK = (adv >= ADV_MIN) & C.notna()
    OKn = OK.values
    R1 = ret1.values
    VK = vk.values
    ADV = adv.values

    U, FW = {}, {}
    for h in HORIZON:
        F = C.shift(-h) / C - 1
        FW[h] = F.values
        U[h] = F.where(OK).mean(axis=1).values

    BAND = {}
    for W in PENCERE:
        hi = prev.rolling(W, min_periods=int(W * 0.9)).max()
        lo = prev.rolling(W, min_periods=int(W * 0.9)).min()
        BAND[W] = (hi / lo - 1).values

    print(f"\nHisse {N}, gun {T}, {dates[0].date()} .. {dates[-1].date()}")
    print(f"Likit evren (20g medyan TL hacim >= {ADV_MIN/1e6:.0f} mn): gunluk ortalama {OKn.sum(axis=1).mean():.0f} hisse")

    rng = np.random.default_rng(SEED)
    stop_cache = {}

    def stop_tek(e, j):
        key = (e, j)
        if key not in stop_cache:
            seg = Cn[e:e + MAXD + 1, j]
            stop_cache[key] = stop_sonuc(seg) if np.isfinite(seg).all() else np.nan
        return stop_cache[key]

    kayitlar = []
    csv_satir = []
    aday_son = {}

    with np.errstate(invalid="ignore"):
        for W in PENCERE:
            for B in BANTLAR:
                flat = BAND[W] <= B
                for K in KATLAR:
                    volok = VK >= K
                    for yon in YONLER:
                        if yon == "yukari":
                            dm = (R1 >= GUNLUK) & (R1 < LIMIT_GUNLUK)
                        elif yon == "sakin":
                            dm = np.abs(R1) < GUNLUK
                        else:
                            dm = (R1 <= -GUNLUK) & (R1 > -LIMIT_GUNLUK)
                        mask = flat & volok & dm & OKn
                        ev = olaylar(mask)
                        ayar = f"W{W} B{int(B*100)} K{K} {yon}"

                        ex = {h: [] for h in HORIZON}
                        dx = {h: [] for h in HORIZON}
                        stop_ev = []
                        for (i, j) in ev:
                            if i >= T - 10 and yon != "asagi" and W >= 120:
                                a = aday_son.setdefault((j, i), dict(W=0, B=9, K=0, yon=set()))
                                a["W"] = max(a["W"], W)
                                a["B"] = min(a["B"], B)
                                a["K"] = max(a["K"], K)
                                a["yon"].add(yon)
                            e = i + 1
                            if e >= T or not np.isfinite(Cn[e, j]):
                                continue
                            satir = dict(ayar=ayar, hisse=tick[j], sinyal=dates[i].date(),
                                         giris=dates[e].date(), band=round(BAND[W][i, j] * 100, 1),
                                         hacim_kat=round(VK[i, j], 1), gun_getiri=round(R1[i, j] * 100, 1),
                                         adv_mn=round(ADV[i, j] / 1e6, 1))
                            for h in HORIZON:
                                if e + h < T:
                                    r = FW[h][e, j]
                                    u = U[h][e]
                                    if np.isfinite(r) and np.isfinite(u):
                                        ex[h].append(r - MALIYET - u)
                                        dx[h].append(dates[e])
                                        satir[f"net{h}"] = round((r - MALIYET) * 100, 1)
                            if e + MAXD <= T - 1:
                                s = stop_tek(e, j)
                                if np.isfinite(s):
                                    stop_ev.append((e, j, s - MALIYET))
                                    satir["stop_net"] = round((s - MALIYET) * 100, 1)
                            csv_satir.append(satir)

                        kay = dict(ayar=ayar, W=W, B=B, K=K, yon=yon, n_sinyal=len(ev))
                        for h in HORIZON:
                            kay[h] = ozet(ex[h], dx[h])

                        # --- stop + rastgele kiyas
                        if len(stop_ev) >= 10:
                            sig = np.array([x[2] for x in stop_ev])
                            rnd = np.full((len(stop_ev), RANDOM_N), np.nan)
                            for q, (e, j, _) in enumerate(stop_ev):
                                adaylar = np.flatnonzero(OKn[e, :] & np.isfinite(Cn[e, :]) &
                                                         np.isfinite(Cn[e + MAXD, :]))
                                if len(adaylar) == 0:
                                    continue
                                pick = rng.choice(adaylar, size=RANDOM_N, replace=True)
                                for z, jj in enumerate(pick):
                                    s2 = stop_tek(e, int(jj))
                                    if np.isfinite(s2):
                                        rnd[q, z] = s2 - MALIYET
                            rm = np.nanmean(rnd, axis=0) * 100
                            rmed = np.nanmedian(rnd, axis=0) * 100
                            srt = np.sort(sig)[::-1]
                            toplam = sig.sum()
                            kay["stop"] = dict(
                                n=len(sig), ort=sig.mean() * 100, med=float(np.median(sig) * 100),
                                kaz=(sig > 0).mean() * 100, k100=(sig >= 1.0).mean() * 100,
                                top5=(srt[:5].sum() / toplam * 100) if toplam > 0 else np.nan,
                                r_ort=float(np.nanmean(rm)), r_min=float(np.nanmin(rm)),
                                r_max=float(np.nanmax(rm)), r_med=float(np.nanmean(rmed)),
                                gecen=int((rm < sig.mean() * 100).sum()),
                                islem=[(tick[j], dates[e].date(), s * 100) for (e, j, s) in stop_ev],
                            )
                        kayitlar.append(kay)

    # ------------------------------------------------------------ Tablo 1
    print("\n" + "=" * 100)
    print("TABLO 1: sabit vade getirisi - ayni giris gunu likit evren ortalamasi (puan)")
    print("giris ertesi gun kapanis, maliyet %0,8 dusulmus; t = ay kumelemeli; Y1/Y2 = 2024-07-01 oncesi/sonrasi")
    print("ADAY = n>=40, 60g fark>0, t>=2, Y1>0 ve Y2>0")
    print("=" * 100)
    aday1 = []
    for yon in YONLER:
        etiket = {"yukari": "gun getirisi >= +%2 (hacimli yukselis)",
                  "sakin": "|gun getirisi| < %2 (sessiz birikim)",
                  "asagi": "gun getirisi <= -%2 (hacimli dusus)"}[yon]
        print(f"\n--- yon: {yon} - {etiket}")
        print(" ayar            n   | 20g    | 60g    med     t     Y1     Y2   | 120g   | n120 |")
        for k in kayitlar:
            if k["yon"] != yon:
                continue
            a20, a60, a120 = k[20], k[60], k[120]
            n = a60["n"] if a60 else 0
            flag = ""
            if a60 and n >= 40 and a60["ort"] > 0 and a60["t"] >= 2 and a60["y1"] > 0 and a60["y2"] > 0:
                flag = " ADAY"
                aday1.append(k["ayar"])
            if a60:
                print(f" W{k['W']:<3} B{int(k['B']*100):<2} K{k['K']}  {k['n_sinyal']:>4} | "
                      f"{fx(a20['ort'] if a20 else None):>6} | {fx(a60['ort']):>6} {fx(a60['med']):>6} "
                      f"{fx(a60['t']):>5} {fx(a60['y1']):>6} {fx(a60['y2']):>6} | "
                      f"{fx(a120['ort'] if a120 else None):>6} | {(a120['n'] if a120 else 0):>4} |{flag}")
            else:
                print(f" W{k['W']:<3} B{int(k['B']*100):<2} K{k['K']}  {k['n_sinyal']:>4} | (60g verisi yok)")

    # ------------------------------------------------------------ Tablo 2
    print("\n" + "=" * 100)
    print(f"TABLO 2: Kuyruk tarzi izleyen stop %{int(STOP*100)}, azami {MAXD} gun (sadece tam sureli islemler)")
    print("rastgele = ayni giris gunlerinde rastgele likit hisse, 20 cekilis; gecen = sinyalin yendigi cekilis")
    print("ADAY = n>=30, gecen>=18/20 ve ortalama rastgeleden yuksek")
    print("=" * 100)
    aday2 = []
    for yon in YONLER:
        print(f"\n--- yon: {yon}")
        print(" ayar            n  |  ort   med  kaz%  >=100%  top5% | rastgele ort (min..max) | gecen")
        for k in kayitlar:
            if k["yon"] != yon or "stop" not in k:
                continue
            s = k["stop"]
            flag = ""
            if s["n"] >= 30 and s["gecen"] >= 18 and s["ort"] > s["r_ort"]:
                flag = " ADAY"
                aday2.append(k["ayar"])
            print(f" W{k['W']:<3} B{int(k['B']*100):<2} K{k['K']}  {s['n']:>4} | "
                  f"{fx(s['ort']):>6} {fx(s['med']):>5} {s['kaz']:>4.0f} {s['k100']:>6.1f} "
                  f"{(s['top5'] if np.isfinite(s['top5']) else 0):>6.0f} | "
                  f"{fx(s['r_ort']):>6} ({fx(s['r_min'])}..{fx(s['r_max'])}) | {s['gecen']:>2}/20{flag}")

    # ------------------------------------------------------------ en iyi ayar
    print("\n" + "=" * 100)
    print("EN IYI ISLEMLER")
    print("=" * 100)
    uygun = [k for k in kayitlar if "stop" in k and k["stop"]["n"] >= 30]
    secim = None
    aday_k = [k for k in uygun if k["ayar"] in aday2]
    if aday_k:
        secim = max(aday_k, key=lambda k: k["stop"]["ort"])
    elif uygun:
        secim = max(uygun, key=lambda k: k["stop"]["ort"])
    if secim:
        print(f"Ayar: {secim['ayar']} (n={secim['stop']['n']}, ort {fx(secim['stop']['ort'])}, "
              f"rastgele {fx(secim['stop']['r_ort'])})")
        isl = sorted(secim["stop"]["islem"], key=lambda x: -x[2])
        print("En iyi 10:")
        for h_, d_, r_ in isl[:10]:
            print(f"  {h_:<7} giris {d_}  {r_:+.1f}%")
        print("En kotu 5:")
        for h_, d_, r_ in isl[-5:]:
            print(f"  {h_:<7} giris {d_}  {r_:+.1f}%")
    else:
        print("Yeterli islem yok")

    # ------------------------------------------------------------ son sinyaller
    print("\n" + "=" * 100)
    print(f"SON 10 GUNDEKI SINYALLER (W>=120, yukari/sakin) - son veri gunu {dates[-1].date()}")
    print("Not: bunlar 'tamam, al' listesi degil; testin ADAY cikip cikmadigina bakmadan kullanma")
    print("=" * 100)
    if aday_son:
        satirlar = sorted(aday_son.items(), key=lambda kv: (-kv[0][1], -kv[1]["K"]))
        for (j, i), a in satirlar[:30]:
            print(f"  {dates[i].date()} {tick[j]:<7} hacim {VK[i, j]:.1f}x  gun {R1[i, j]*100:+.1f}%  "
                  f"bant{a['W']}g {BAND[a['W']][i, j]*100:.0f}%  ({'/'.join(sorted(a['yon']))})")
    else:
        print("  yok")

    # ------------------------------------------------------------ ozet
    print("\n" + "=" * 100)
    print("OZET")
    print("=" * 100)
    print(f"Toplam ayar: {len(kayitlar)}")
    print(f"Tablo 1 ADAY ({len(aday1)}): {', '.join(aday1) if aday1 else 'yok'}")
    print(f"Tablo 2 ADAY ({len(aday2)}): {', '.join(aday2) if aday2 else 'yok'}")
    ikisi = [a for a in aday1 if a in aday2]
    print(f"Ikisinde de ADAY ({len(ikisi)}): {', '.join(ikisi) if ikisi else 'yok'}")
    print("UYARI: 36 ayar denendi; sansla bile birkac ADAY cikabilir. Ayni ailedeki komsu ayarlar")
    print("(W, B, K degisince) tutarli degilse, ya da sadece 'asagi' yonunde cikiyorsa guvenme.")

    if csv_satir:
        pd.DataFrame(csv_satir).to_csv(csv_yol, index=False, encoding="utf-8")
        print(f"\nSinyal listesi yazildi: {csv_yol} ({len(csv_satir)} satir)")
    return kayitlar


def main():
    syms = semboller()
    print(f"{len(syms)} sembol okundu")
    C, V = veri_yukle(syms)
    print(f"{C.shape[1]} hisse yuklendi")
    if C.shape[1] < 50:
        print("Yetersiz veri; durduruldu")
        sys.exit(1)
    calistir(C, V)


if __name__ == "__main__":
    main()
