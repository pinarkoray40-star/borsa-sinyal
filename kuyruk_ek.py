"""kuyruk_ek.py - Ek alim (1,5x) yapan girisler icinde 2x / 3x'e gidenleri ayiran ozellik arama (kapisiz havuz).
Hicbir dosyayi degistirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kuyruk_ek_rapor.txt).

Havuz: BH (sitedeki sartlar, teyit %0), kapi YOK (Kuyruk 3 gibi). Cikis simulasyonu burada yeniden kuruldu:
izleyen stop %25 (kapanis, zirveye gore), en cok 252 gun. Ek alim = kapanisin giris fiyatinin 1,5 kati olmasi.
Kontrol satiri: 1,5x ve 2x orani, referans (kuyruk_iz) %45 / %27.
Sonuclanmayan (stop yemeyen ve 252 gunu dolmayan) girisler disarida.
Ozellikler: giris gunu ve ek alim gunu yuzdelikleri (tum KG.ozellikler) + yola ozel ozellikler.
Her ozellik icin ust yari - alt yari fark (puan): 2x orani, 3x orani, ek alimdan cikisa getiri.
Hisse bazli bootstrap %90 araligi, iki yari (giris tarihi) tutarliligi, etiket karistirma (300) ile coklu test esigi.
BELIRGIN = aralik 0'i disliyor + iki yari ayni yon. COKLU = |z| etiket karistirma %95 esigini gecti.
Not: cok sayida ozellik denendi, sonuc tek basina kanit degil; hisse listesi bugunun listesi.
"""
import warnings

import numpy as np
import pandas as pd

import buyuk as BY
import kuyruk_gelistir as KG
import kuyruk_gevset as GV
import kuyruk_teyit as KY

warnings.filterwarnings("ignore")

LINES = []
STOP = 0.25
MAXG = 252
EK = 1.5
B = 300
PERM = 300
F_GUC = "güç 60g"


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def pctl(X, t, j):
    if t < 0 or t >= X.shape[0]:
        return np.nan
    row = X[t]
    v = row[j]
    if not np.isfinite(v):
        return np.nan
    ok = np.isfinite(row)
    if ok.sum() < 30:
        return np.nan
    return float((row[ok] < v).mean())


def kayitlari_kur(C, Cf, ent, feats, gen):
    kay = []
    n_ham = len(ent)
    n_acik = 0
    n_bos = 0
    n_coz = 0
    n_15 = 0
    n_2 = 0
    for t0, i, j in ent:
        path = Cf[t0:t0 + MAXG + 1, j]
        if len(path) < 2 or not np.isfinite(path[0]) or path[0] <= 0:
            n_bos += 1
            continue
        p0 = path[0]
        pm = np.maximum.accumulate(path)
        hit = path <= (1 - STOP) * pm
        if hit.any():
            de = int(np.argmax(hit))
        elif len(path) == MAXG + 1:
            de = MAXG
        else:
            n_acik += 1
            continue
        n_coz += 1
        yol = path[:de + 1]
        r15 = bool((yol >= EK * p0).any())
        r2 = bool((yol >= 2 * p0).any())
        r3 = bool((yol >= 3 * p0).any())
        n_15 += r15
        n_2 += r2
        if not r15:
            continue
        d1 = int(np.argmax(yol >= EK * p0))
        t1 = t0 + d1
        pp = path[:d1 + 1]
        p1 = path[d1]
        pe = path[de]
        r = pp[1:] / pp[:-1] - 1
        toplam = p1 / p0 - 1
        k = {
            "j": j, "t0": t0, "i": i, "t1": t1,
            "y2": float(r2), "y3": float(r3),
            "ret": float(np.clip(pe / p1 - 1, -0.9, 3.0)),
            "yol:hiz (gun)": float(d1),
            "yol:zirveden dusus": float(p1 / pm[d1] - 1),
            "yol:oynaklik": float(r.std(ddof=1)) if len(r) > 2 else np.nan,
            "yol:yukselen gun orani": float((r > 0).mean()),
            "yol:tek gun payi": float(r.max() / toplam) if toplam > 0 else np.nan,
            "yol:mom 20g": float(Cf[t1, j] / Cf[t1 - 20, j] - 1) if t1 >= 20 else np.nan,
            "yol:genislik ek alim gunu": float(gen[t1]) if t1 < len(gen) else np.nan,
            "yol:genislik giris": float(gen[t0]),
        }
        for ad, K in feats.items():
            k["ek:" + ad] = pctl(K, t1, j)
            k["giris:" + ad] = pctl(K, i, j)
        kay.append(k)
    out(f"Giris {n_ham} (fiyatsiz {n_bos}), sonuclanan {n_coz}, sonuclanmayan {n_acik}. "
        f"Kontrol: 1,5x %{n_15 / max(n_coz, 1) * 100:.0f} (ref 45), 2x %{n_2 / max(n_coz, 1) * 100:.0f} (ref 27); "
        f"ek alim yapan {len(kay)}.")
    return pd.DataFrame(kay)


def bin_stat(HI, LO, y):
    nh = np.maximum(HI.sum(0), 1).astype(float)
    nl = np.maximum(LO.sum(0), 1).astype(float)
    ph = (y[:, None] * HI).sum(0) / nh
    pl = (y[:, None] * LO).sum(0) / nl
    se = np.sqrt(ph * (1 - ph) / nh + pl * (1 - pl) / nl)
    with np.errstate(all="ignore"):
        z = np.where(se > 0, (ph - pl) / se, np.nan)
    return ph, pl, z


def cont_stat(HI, LO, r):
    nh = np.maximum(HI.sum(0), 1).astype(float)
    nl = np.maximum(LO.sum(0), 1).astype(float)
    mh = (r[:, None] * HI).sum(0) / nh
    ml = (r[:, None] * LO).sum(0) / nl
    vh = (((r[:, None] - mh[None, :]) ** 2) * HI).sum(0) / np.maximum(nh - 1, 1)
    vl = (((r[:, None] - ml[None, :]) ** 2) * LO).sum(0) / np.maximum(nl - 1, 1)
    se = np.sqrt(vh / nh + vl / nl)
    with np.errstate(all="ignore"):
        t = np.where(se > 0, (mh - ml) / se, np.nan)
    return mh, ml, t


def analiz(baslik, D, fcols):
    out()
    out(f"=== {baslik}: ek alim yapan {len(D)} giris ===")
    if len(D) < 60:
        out("  n<60, atlandi")
        return
    X = D[fcols].to_numpy(float)
    ok = np.isfinite(X)
    F = len(fcols)
    med = np.full(F, np.nan)
    for f in range(F):
        if ok[:, f].sum() >= 40:
            med[f] = np.median(X[ok[:, f], f])
    HI = ok & (X > med[None, :])
    LO = ok & (X <= med[None, :])
    gecerli = (HI.sum(0) >= 15) & (LO.sum(0) >= 15)
    y2 = D["y2"].to_numpy(float)
    y3 = D["y3"].to_numpy(float)
    rt = D["ret"].to_numpy(float)
    out(f"  taban: 2x %{y2.mean() * 100:.0f}, 3x %{y3.mean() * 100:.0f}, ek alimdan cikisa ort getiri %{rt.mean() * 100:+.0f} "
        f"med %{np.median(rt) * 100:+.0f}; gecerli ozellik {int(gecerli.sum())}/{F}")

    tick = D["j"].to_numpy()
    uniq = np.unique(tick)
    gi = {u: np.flatnonzero(tick == u) for u in uniq}
    t0 = D["t0"].to_numpy()
    yari = t0 <= np.median(t0)
    rng = np.random.default_rng(11)

    sonuc = [("2x'e ulasma orani (giristen)", y2, "bin"), ("3x'e ulasma orani (giristen)", y3, "bin"),
             ("ek alimdan cikisa getiri", rt, "cont")]
    for ad, v, tur in sonuc:
        if tur == "bin":
            ph, pl, z = bin_stat(HI, LO, v)
            fark = ph - pl
            fn = lambda h, l, x: (lambda a, b, c: a - b)(*bin_stat(h, l, x))  # noqa: E731
        else:
            ph, pl, z = cont_stat(HI, LO, v)
            fark = ph - pl
            fn = lambda h, l, x: (lambda a, b, c: a - b)(*cont_stat(h, l, x))  # noqa: E731
        zz = np.where(gecerli, np.abs(z), np.nan)
        nulls = []
        for _ in range(PERM):
            vp = rng.permutation(v)
            if tur == "bin":
                zp = bin_stat(HI, LO, vp)[2]
            else:
                zp = cont_stat(HI, LO, vp)[2]
            nulls.append(np.nanmax(np.where(gecerli, np.abs(zp), np.nan)))
        esik = float(np.percentile(nulls, 95))
        bs = np.zeros((B, F))
        for b in range(B):
            sel = rng.choice(uniq, len(uniq), replace=True)
            idx = np.concatenate([gi[u] for u in sel])
            bs[b] = fn(HI[idx], LO[idx], v[idx])
        lo = np.nanpercentile(bs, 5, axis=0)
        hi = np.nanpercentile(bs, 95, axis=0)
        f1 = fn(HI[yari], LO[yari], v[yari])
        f2 = fn(HI[~yari], LO[~yari], v[~yari])
        out()
        out(f"-- {ad}: fark = ust yari - alt yari (puan); etiket karistirma %95 esigi |z| {esik:.1f}")
        skor = np.where(gecerli, np.abs(np.nan_to_num(z)), -1)
        for f in np.argsort(-skor)[:10]:
            if skor[f] < 0:
                continue
            carp = 100.0
            d, l_, h_ = fark[f] * carp, lo[f] * carp, hi[f] * carp
            tutarli = (np.sign(f1[f]) == np.sign(f2[f]) == np.sign(fark[f])) and fark[f] != 0
            belirgin = (l_ > 0 or h_ < 0) and tutarli
            bayrak = ("BELIRGIN " if belirgin else "") + ("COKLU" if abs(z[f]) >= esik else "")
            if tur == "bin":
                gor = f"ust %{ph[f] * 100:3.0f} alt %{pl[f] * 100:3.0f}"
            else:
                gor = f"ust {ph[f] * 100:+4.0f}% alt {pl[f] * 100:+4.0f}%"
            out(f"  {fcols[f]:<36} {gor} fark {d:+6.1f} [{l_:+6.1f},{h_:+6.1f}] z {z[f]:+4.1f} "
                f"Y1 {f1[f] * carp:+5.1f} Y2 {f2[f] * carp:+5.1f} {bayrak}")


def run(close, volume):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    T, N = C.shape
    dates = close.index
    ob = GV.Onbellek(close, volume)
    feats = {}
    for ad, K in KG.ozellikler(close, volume).items():
        if hasattr(K, "shape") and K.shape == (T, N):
            K = np.asarray(K, dtype=float)
            feats[ad] = np.where(np.isfinite(K), K, np.nan)
    m0 = ob.maske(**GV.TEMEL_P)
    ei, ej = BY.sinyaller(m0, BY.PARAM["cooldown"])
    sig0 = sorted(zip((int(i) for i in ei), (int(j) for j in ej)))
    ent = KY.girisler(C, sig0, 0)
    ma50c = close.rolling(50, min_periods=40).mean()
    gen = (((close > ma50c) & ma50c.notna()).sum(axis=1) / ma50c.notna().sum(axis=1).replace(0, np.nan)).to_numpy()
    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse, {len(feats)} ozellik.")

    D = kayitlari_kur(C, Cf, ent, feats, gen)
    if len(D) == 0:
        out("ek alim yapan giris yok")
        return
    fcols = [c for c in D.columns if c.startswith(("ek:", "giris:", "yol:"))]
    analiz("KAPISIZ havuz (tum BH girisleri)", D, fcols)
    gk = "giris:" + F_GUC
    if gk in D.columns:
        D2 = D[D[gk] >= 0.70].reset_index(drop=True)
        analiz("KUYRUK 3 havuzu (giris gunu guc 60g >= %70)", D2, fcols)
    out()
    out("Not: hisse listesi bugunun listesi (hayatta kalma yanliligi); cok sayida ozellik denendi, tek basina kanit degil; "
        "COKLU isareti etiket karistirma ile coklu test duzeltmesidir.")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(close, volume)
    with open("kuyruk_ek_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
