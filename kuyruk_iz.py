"""
kuyruk_iz.py - Yukselenleri ayiran iz aramasi, ikinci tur. Hicbir dosyayi degistirmez, siteye dokunmaz;
sadece rapor yazar (Actions logu + kuyruk_iz_rapor.txt).

Neden yeni tur: en cok yukselen listelerinde ayni hisseler tekrar ediyor (HEDEF, KTLEV, ODINE, PEKGY); ayni ralliden
birden cok sinyal cikabildigi icin "yukselen" sayisi sisiyor ve ozelliklerin farki tesaduf olabiliyor.
Bu testte:
  1) Yukselenlerin hisse bazinda kumelenmesi: kac farkli hisse, ilk 5 hissenin payi, bagimsiz bolum (episod) sayisi.
  2) Ozellik tablosu: eski 9 ozellik + 7 yeni (hacim kurumasi 5/60, kirilim gucu, oynaklik sikismasi, 60g aralik,
     sinyal gunu getirisi, 5g getiri, listeleme yasi). Her biri icin giris gunu yuzdeligi ust yari - alt yari farki
     (2x ve 1,5x orani, puan), HISSE BAZLI bootstrap %90 araligi (kumelenmeyi hesaba katar), Y1/Y2.
     BELIRGIN = 2x farkinin araligi 0'i disliyor + Y1 ve Y2 ayni yonde ve ikisi de >= 3 puan.
  3) Hisse gecmisi: ayni hissenin onceki (cikisi bitmis) sinyali 1,5x yapti mi; ilk sinyal / tekrar sinyal.
  4) Listeleme yasi kovalari (veri 5 yil; daha eski hisseler "eski" sayilir).
Havuzlar: BH (sitedeki sartlar) ve G3 (en genis, daha cok ornek). Cok sayida ozellik denendigi icin
BELIRGIN bile olsa tek basina kanit degil, canli karne ile sinanmali.
"""
import warnings

import numpy as np

import buyuk as BY
import kuyruk_gelistir as KG
import kuyruk_gevset as GV
import kuyruk_teknik as KT
import kuyruk_teyit as KY

warnings.filterwarnings("ignore")

LINES = []
f1 = KT.f1
HAVUZ = [("BH (sitedeki sartlar)", dict()), ("G3 (en genis)", dict(q=0.4, n=10, kur=None, yak=0.75))]
BOOT = 400


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def tek3(Cf, ent, sl=0.25, hold=252):
    res = {}
    for t, i, j in ent:
        p0 = Cf[t, j]
        if not np.isfinite(p0) or p0 <= 0:
            continue
        path = Cf[t + 1:t + 1 + hold, j]
        if len(path) == 0:
            continue
        pk = np.maximum.accumulate(np.maximum(path, p0))
        hit = np.flatnonzero(path <= pk * (1 - sl))
        if len(hit):
            k, bitti = int(hit[0]), True
        elif len(path) == hold:
            k, bitti = hold - 1, True
        else:
            k, bitti = len(path) - 1, False
        mx = path[:k + 1].max() / p0 - 1
        res[(i, j)] = dict(t=t, x=t + 1 + k, r15=bool(mx >= 0.5), r2=bool(mx >= 1.0),
                           ret=float((path[k] / p0 - 1) * 100), done=bitti, j=j)
    return res


def fark_ci(sid, y, top, rng):
    """ust - alt ortalama farki (puan) ve hisse bazli bootstrap %90 araligi. None = yeterli ornek yok."""
    top = np.asarray(top, dtype=bool)
    y = np.asarray(y, dtype=float)
    ids, inv = np.unique(sid, return_inverse=True)
    m = len(ids)
    st = np.bincount(inv, weights=y * top, minlength=m)
    nt = np.bincount(inv, weights=top.astype(float), minlength=m)
    sb = np.bincount(inv, weights=y * (~top), minlength=m)
    nb = np.bincount(inv, weights=(~top).astype(float), minlength=m)
    if nt.sum() < 15 or nb.sum() < 15:
        return None
    d0 = (st.sum() / nt.sum() - sb.sum() / nb.sum()) * 100
    ds = []
    for _ in range(BOOT):
        c = rng.multinomial(m, np.ones(m) / m).astype(float)
        a, b = c @ nt, c @ nb
        if a < 10 or b < 10:
            continue
        ds.append((c @ st / a - c @ sb / b) * 100)
    if len(ds) < 50:
        return d0, np.nan, np.nan
    lo, hi = np.percentile(ds, [5, 95])
    return d0, float(lo), float(hi)


def yari_fark(y, top, mask):
    a, b = y[mask & top], y[mask & ~top]
    if len(a) < 10 or len(b) < 10:
        return np.nan
    return (a.mean() - b.mean()) * 100


def run(close, volume):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    T, N = C.shape
    dates = close.index
    cols = [str(c).replace(".IS", "") for c in close.columns]
    ob = GV.Onbellek(close, volume)
    feats = {ad: K for ad, K in KG.ozellikler(close, volume).items() if hasattr(K, "shape") and K.shape == (T, N)}

    r = close.pct_change(fill_method=None)
    first = close.notna().to_numpy().argmax(axis=0)
    yeni = {
        "hacim kurumasi (5/60)": (volume.rolling(5).mean() / volume.rolling(60).mean().replace(0, np.nan)).to_numpy(float),
        "kirilim gucu": (close / close.shift(1).rolling(20).max() - 1).to_numpy(float),
        "oynaklik sikismasi (20/120)": (r.rolling(20).std() / r.rolling(120).std()).to_numpy(float),
        "60g aralik genisligi": (close.rolling(60).max() / close.rolling(60).min() - 1).to_numpy(float),
        "sinyal gunu getirisi": r.to_numpy(float),
        "5g getiri": (close / close.shift(5) - 1).to_numpy(float),
        "listeleme yasi (gun)": np.arange(T)[:, None] - first[None, :].astype(float),
    }
    allf = dict(feats)
    allf.update(yeni)
    age = yeni["listeleme yasi (gun)"]

    m0 = ob.maske(**GV.TEMEL_P)
    ei, ej = BY.sinyaller(m0, BY.PARAM["cooldown"])
    sig0 = sorted(zip((int(i) for i in ei), (int(j) for j in ej)))
    start0 = sig0[0][0] + KG.DELAY
    sinir = start0 + len(dates[start0:]) // 2
    rng = np.random.default_rng(11)

    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse. Y1/Y2 siniri {dates[sinir]:%d.%m.%Y}. "
        f"Bootstrap {BOOT} cekilis (hisse bazli).")

    for hv, p in HAVUZ:
        pp = dict(GV.TEMEL_P)
        pp.update(p)
        msk = ob.maske(**pp)
        a, b = BY.sinyaller(msk, BY.PARAM["cooldown"])
        sg = sorted(zip((int(i) for i in a), (int(j) for j in b)))
        ent = KY.girisler(C, sg, 0)
        res = tek3(Cf, ent)
        P = GV.yuzdelik(allf, ent)
        dk = [k for k, v in res.items() if v["done"]]
        sid = np.array([res[k]["j"] for k in dk])
        tt = np.array([res[k]["t"] for k in dk])
        y15 = np.array([float(res[k]["r15"]) for k in dk])
        y2 = np.array([float(res[k]["r2"]) for k in dk])
        ret = np.array([res[k]["ret"] for k in dk])
        h1 = tt < sinir
        out()
        out(f"################ Havuz: {hv}  (sonuclanan {len(dk)}, 1,5x %{y15.mean() * 100:.0f}, 2x %{y2.mean() * 100:.0f}, "
            f"ort {ret.mean():+.0f}, med {np.median(ret):+.0f})")

        # 1) kumelenme
        k2 = np.flatnonzero(y2 > 0)
        if len(k2):
            sc = {}
            for x in k2:
                sc[sid[x]] = sc.get(sid[x], 0) + 1
            top = sorted(sc.items(), key=lambda kv: -kv[1])
            ep = 0
            for j in sc:
                ts = sorted(tt[x] for x in k2 if sid[x] == j)
                ep += 1 + sum(1 for u, v in zip(ts, ts[1:]) if v - u > 40)
            out(f"  (1) 2x yapan {len(k2)} giris, {len(sc)} farkli hisse, yaklasik {ep} bagimsiz bolum (ayni hissede 40 gunden yakin "
                f"girisler tek bolum); ilk 5 hissenin payi %{sum(c for _, c in top[:5]) / len(k2) * 100:.0f}")
            out("      en cok 2x veren hisseler: " + ", ".join(f"{cols[j]} {c}" for j, c in top[:8]))

        # 2) ozellik tablosu
        out("  (2) Ozellik yuzdeligi ust yari - alt yari: 2x orani farki (puan) [hisse bazli %90 aralik] Y1/Y2 | 1,5x farki [aralik]")
        satirlar = []
        for ad, pr in P.items():
            ix = np.array([x for x, k in enumerate(dk) if k in pr])
            if len(ix) < 60:
                continue
            f = np.array([pr[dk[x]] for x in ix])
            top = f >= 0.5
            c2 = fark_ci(sid[ix], y2[ix], top, rng)
            c15 = fark_ci(sid[ix], y15[ix], top, rng)
            if c2 is None or c15 is None:
                continue
            m_ = np.zeros(len(ix), dtype=bool)
            d1 = yari_fark(y2[ix], top, h1[ix])
            d2 = yari_fark(y2[ix], top, ~h1[ix])
            satirlar.append((ad, c2, c15, d1, d2))
        satirlar.sort(key=lambda s: -abs(s[1][0]))
        for ad, c2, c15, d1, d2 in satirlar:
            ok = ((c2[1] > 0 or c2[2] < 0) and np.isfinite(d1) and np.isfinite(d2)
                  and np.sign(d1) == np.sign(d2) == np.sign(c2[0]) and min(abs(d1), abs(d2)) >= 3)
            out(f"      {ad:<28} 2x {c2[0]:>+5.1f} [{c2[1]:>+5.1f},{c2[2]:>+5.1f}] Y1 {f1(d1, 0):>4} Y2 {f1(d2, 0):>4} | "
                f"1,5x {c15[0]:>+5.1f} [{c15[1]:>+5.1f},{c15[2]:>+5.1f}]  {'BELIRGIN' if ok else ''}")

        # 3) hisse gecmisi
        by_stock = {}
        for k, v in res.items():
            by_stock.setdefault(v["j"], []).append(v)
        nprev = np.zeros(len(dk), dtype=int)
        pw = np.full(len(dk), -1)
        for x, k in enumerate(dk):
            v = res[k]
            gec = [u for u in by_stock[v["j"]] if u["done"] and u["x"] < v["t"]]
            nprev[x] = len(gec)
            if gec:
                pw[x] = int(max(gec, key=lambda u: u["x"])["r15"])
        out("  (3) Hisse gecmisi (ayni hissenin onceki, cikisi bitmis sinyali): n, 1,5x %, 2x %, ort, med")
        for ad, mk in (("ilk sinyal (oncesi yok)", pw < 0), ("onceki 1,5x yapti", pw == 1), ("onceki yapmadi", pw == 0)):
            if mk.sum() < 10:
                out(f"      {ad:<26}: n {int(mk.sum())}")
                continue
            out(f"      {ad:<26}: n {int(mk.sum()):>4}  1,5x %{y15[mk].mean() * 100:>3.0f}  2x %{y2[mk].mean() * 100:>3.0f}  "
                f"ort {ret[mk].mean():>+5.0f}  med {np.median(ret[mk]):>+4.0f}")
        hv_mask = pw >= 0
        if hv_mask.sum() >= 40:
            c = fark_ci(sid[hv_mask], y2[hv_mask], pw[hv_mask] == 1, rng)
            if c:
                out(f"      onceki yapti - yapmadi (2x orani farki): {c[0]:+.1f} puan [hisse bazli %90 aralik {c[1]:+.1f}, {c[2]:+.1f}]")

        # 4) listeleme yasi
        ag = np.array([age[res[k]["t"] - 1, res[k]["j"]] if res[k]["t"] >= 1 else np.nan for k in dk])
        out("  (4) Listeleme yasi (veri basindan beri gun; 5 yildan eski hisseler >=1250): n, 1,5x %, 2x %, ort, med")
        for ad, lo, hi in (("<250 gun", 0, 250), ("250-500", 250, 500), ("500-1000", 500, 1000), (">=1000 / eski", 1000, 1e9)):
            mk = (ag >= lo) & (ag < hi)
            if mk.sum() < 10:
                out(f"      {ad:<16}: n {int(mk.sum())}")
                continue
            out(f"      {ad:<16}: n {int(mk.sum()):>4}  1,5x %{y15[mk].mean() * 100:>3.0f}  2x %{y2[mk].mean() * 100:>3.0f}  "
                f"ort {ret[mk].mean():>+5.0f}  med {np.median(ret[mk]):>+4.0f}")

    out()
    out("Not: hisse listesi bugunun listesi (hayatta kalma yanliligi); cok sayida ozellik denendi, BELIRGIN bile olsa "
        "tek basina kanit degil; ayni rallinin birden cok sinyali nedeniyle bagimsiz ornek sayisi azdir.")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(close, volume)
    with open("kuyruk_iz_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
