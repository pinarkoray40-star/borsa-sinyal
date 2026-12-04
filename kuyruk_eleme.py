"""
kuyruk_eleme.py - Kuyruk 2: "ek alıma ulaşanları" (1,5 kat) girişte ayırma ve zayıf sinyalleri eleme testi.
Hiçbir dosyayı değiştirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kuyruk_eleme_rapor.txt).

Kuyruk 2 kuralı: Büyük Hareket sinyali, ertesi gün kapanış girişi, izleyen stop %25, azami 252 gün,
maliyet %0,8, K=20 pozisyon, aynı gün işlem hacmi yüksek olan önce, 1,5 katta bir pay ek alım.

BÖLÜM 1 - Parmak izi: sinyal günü bilinen her özellik beşe bölünür; hisse 1,5 kata (ek alım) ulaştı mı?
          Y1 ve Y2'de ayrı ayrı. İki yarıda da aynı yönde ve en az 3 puan fark = TUTARLI.
BÖLÜM 2 - Eleme: tutarlı özelliklerde kötü taraftaki %20 / %33 sinyal hiç alınmaz (eşik SADECE Y1'den),
          ayrıca tutarlı özelliklerin birleşik puanı. Önce tek tek (Y2'de elenen vs kalan), sonra portföy:
          20 sıra tohumu x K=10/15/20/30 + K=20 maliyet %1,5. SAĞLAM = her ayarda en az 15/20 tohumda
          Kuyruk 2'yi geçmek VE K=20'de Y2 (eşik görmemiş yarı) medyanında da önde olmak.
BÖLÜM 3 - Son sinyaller (yaklaşık son 6 ay): her birinin puanı ve elenip elenmeyeceği.
Uyarılar: hayatta kalan hisse yanlılığı, kapanış bazlı, çok deneme yapıldığı için sadece SAĞLAM olana güven.
"""
import warnings

import numpy as np
import pandas as pd

import buyuk as BY
import kuyruk_gelistir as KG
import kuyruk_portfoy as KP

warnings.filterwarnings("ignore", category=RuntimeWarning)

LINES = []
SEEDS = list(range(1, 21))
AYAR = ((10, 0.8), (15, 0.8), (20, 0.8), (30, 0.8), (20, 1.5))
ANA = (20, 0.8)
HEDEF = 1.5
ONCELIK = "işlem hacmi (TL)"
MIN_FARK = 3.0
ESIK = 15
SON_GUN = 130


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def f1(x, d=1):
    return "-" if x is None or not np.isfinite(x) else f"{x:+.{d}f}"


def temiz(a):
    a = np.asarray(a, dtype=float)
    return np.where(np.isfinite(a), a, np.nan)


def ek_ozellikler(close, volume):
    """kuyruk_gelistir'deki özelliklere ek, sinyal günü bilinenler (ham değer)."""
    r = close.pct_change(fill_method=None)
    tl = close * volume
    ma20 = close.rolling(20, min_periods=15).mean()
    ma50 = close.rolling(50, min_periods=40).mean()
    gecerli = ma50.notna()
    ust = (close > ma50) & gecerli
    gen = ust.sum(axis=1) / gecerli.sum(axis=1).replace(0, np.nan)
    F = {
        "sinyal günü getirisi": r,
        "5g getiri": close / close.shift(5) - 1,
        "20g ort. uzaklık": close / ma20,
        "sinyal günü hacim / 20g": tl / tl.rolling(20, min_periods=10).mean().shift(1),
    }
    F = {k: temiz(v.to_numpy(dtype=float)) for k, v in F.items()}
    F["piyasa genişliği 50g"] = np.repeat(temiz(gen.to_numpy(dtype=float))[:, None], close.shape[1], axis=1)
    return F


def tek(C, Cf, i, j):
    """Tek sinyal: ('kapandı' | 'açık', 1,5 kata ulaştı mı, getiri %)."""
    t0 = i + KG.DELAY
    T = C.shape[0]
    if t0 >= T or not np.isfinite(C[t0, j]) or C[t0, j] <= 0:
        return None
    p0 = pk = C[t0, j]
    hit = False
    p = p0
    for t in range(t0 + 1, min(T, t0 + KG.HOLD + 1)):
        p = Cf[t, j]
        if not np.isfinite(p):
            continue
        pk = max(pk, p)
        if p >= p0 * HEDEF:
            hit = True
        if p <= pk * (1 - KG.SL / 100.0) or t - t0 >= KG.HOLD:
            return "kapandı", hit, (p / p0 - 1) * 100 - KG.COST
    return "açık", hit, (p / p0 - 1) * 100 - KG.COST


def esik_maske(vals, y1sig, yon, q):
    """Kötü taraftaki q payını ele; eşik sadece Y1 sinyallerinden. Değeri olmayan sinyal kalır."""
    ok = np.isfinite(vals)
    v1 = vals[y1sig & ok]
    if len(v1) < 50:
        return np.ones(len(vals), bool)
    if yon > 0:
        drop = ok & (vals < np.quantile(v1, q))
    else:
        drop = ok & (vals > np.quantile(v1, 1 - q))
    return ~drop


def yon_pct(vals, y1sig, yon):
    """Y1 dağılımına göre yüzdelik; 1 = iyi taraf."""
    v1 = np.sort(vals[y1sig & np.isfinite(vals)])
    if len(v1) == 0:
        return np.full(len(vals), np.nan)
    p = np.searchsorted(v1, np.nan_to_num(vals, nan=0.0), side="right") / len(v1)
    p = np.where(np.isfinite(vals), p, np.nan)
    return p if yon > 0 else 1 - p


def portfoy(C, Cf, sl, T, start, key, k, seed, cost):
    KG.K, KG.SEED, KG.COST = k, seed, cost
    eq, ntr, nek = KG.simulate(C, Cf, KG.build(sl, T, key, 1), start, "sabit", True)
    KG.COST = 0.8
    return eq[start:] / eq[start], ntr, nek


def run(close, volume):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    T, N = C.shape
    dates = close.index
    names = [str(c).replace(".IS", "") for c in close.columns]
    mask = BY.ozellikler(close, volume)
    ei, ej = BY.sinyaller(mask, BY.PARAM["cooldown"])
    sig = sorted(zip((int(i) for i in ei), (int(j) for j in ej)))
    F = KG.ozellikler(close, volume)
    F.update(ek_ozellikler(close, volume))

    start = sig[0][0] + KG.DELAY
    ds = dates[start:]
    mid = len(ds) // 2
    sinir = start + mid
    SI = np.array([i for i, _ in sig])
    SJ = np.array([j for _, j in sig])
    y1sig = SI < sinir
    VAL = {nm: A[SI, SJ] for nm, A in F.items()}

    sonuc = [tek(C, Cf, i, j) for i, j in sig]
    kapali = np.array([s is not None and s[0] == "kapandı" for s in sonuc])
    HIT = np.array([bool(s[1]) if s else False for s in sonuc])
    RET = np.array([s[2] if s else np.nan for s in sonuc])

    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse, Büyük Hareket sinyali {len(sig)}.")
    out(f"Kural (Kuyruk 2): ertesi gün kapanış girişi, stop %{KG.SL}, azami {KG.HOLD} gün, maliyet %0,8, "
        f"K=20, {ONCELIK} yüksek önce, 1,5 katta ek alım.")
    out(f"Yarılar: Y1 {ds[0]:%d.%m.%Y} - {ds[mid]:%d.%m.%Y}, Y2 {ds[mid]:%d.%m.%Y} - {ds[-1]:%d.%m.%Y}. "
        f"Eleme eşikleri SADECE Y1'den; Y2 temiz sınav.")

    # ---------------- BÖLÜM 1 ----------------
    out()
    out("=== BÖLÜM 1: Ek alıma (1,5 kat) ulaşanların parmak izi (tek tek sinyal) ===")
    k1, k2 = kapali & y1sig, kapali & ~y1sig
    out(f"  Sonuçlanan sinyal {kapali.sum()} (Y1 {k1.sum()}, Y2 {k2.sum()}). 1,5 kata ulaşan: "
        f"tümü %{HIT[kapali].mean() * 100:.1f}, Y1 %{HIT[k1].mean() * 100:.1f}, Y2 %{HIT[k2].mean() * 100:.1f}.")
    out(f"  Ulaşanların ort getirisi {f1(np.nanmean(RET[kapali & HIT]))}, ulaşamayanların "
        f"{f1(np.nanmean(RET[kapali & ~HIT]))} (ulaşamayan = kırmızı/ufak kapananlar).")
    out("  Beşli dilim (Q1 en düşük ... Q5 en yüksek): 1,5 kata ulaşma oranı % (Y1 | Y2), Q1 ve Q5 ort getiri.")
    secim = {}
    for nm in F:
        v = VAL[nm]
        ok = kapali & np.isfinite(v)
        if ok.sum() < 200:
            out(f"  {nm:<26} az veri ({ok.sum()})")
            continue
        q = np.full(len(v), -1)
        rk = pd.Series(v[ok]).rank(pct=True, method="first").to_numpy()
        q[ok] = np.minimum((rk * 5).astype(int), 4)

        def oran(m):
            return [HIT[m & (q == k)].mean() * 100 if (m & (q == k)).sum() >= 10 else np.nan for k in range(5)]
        a1, a2 = oran(y1sig), oran(~y1sig)
        ort = [np.nanmean(RET[q == k]) if (q == k).sum() else np.nan for k in range(5)]
        d1, d2 = a1[4] - a1[0], a2[4] - a2[0]
        tutar = (np.isfinite(d1) and np.isfinite(d2) and np.sign(d1) == np.sign(d2)
                 and min(abs(d1), abs(d2)) >= MIN_FARK)
        yon = 1 if d1 > 0 else -1
        secim[nm] = (yon, d1, d2, tutar, min(abs(d1), abs(d2)) if tutar else 0.0)
        s1 = " ".join(f"{x:4.0f}" for x in a1)
        s2 = " ".join(f"{x:4.0f}" for x in a2)
        etiket = f"TUTARLI ({'yüksek' if yon > 0 else 'düşük'} iyi)" if tutar else "-"
        out(f"  {nm:<26} Y1 [{s1}] | Y2 [{s2}]  Q1 ort {f1(ort[0], 0)} Q5 ort {f1(ort[4], 0)}  {etiket}")

    tut = sorted([(nm, s) for nm, s in secim.items() if s[3]], key=lambda x: -x[1][4])
    if not tut:
        out()
        out("  Hiç TUTARLI özellik yok: girişte ek alıma ulaşacakları ayıran güvenilir bir işaret bulunamadı.")
        return
    out(f"  Tutarlı özellikler (güçlüden zayıfa): " + ", ".join(nm for nm, _ in tut))

    # ---------------- BÖLÜM 2 ----------------
    puan_ozellik = [nm for nm, _ in tut[:4]]
    P = pd.DataFrame({nm: yon_pct(VAL[nm], y1sig, secim[nm][0]) for nm in puan_ozellik}).mean(axis=1).to_numpy()

    def puan_maske(q):
        ok = np.isfinite(P)
        th = np.quantile(P[y1sig & ok], q)
        return ~(ok & (P < th))

    varyant = [("Kuyruk 2 (şimdiki)", np.ones(len(sig), bool))]
    for nm, s in tut[:5]:
        varyant.append((f"{nm[:22]} kötü %20 ele", esik_maske(VAL[nm], y1sig, s[0], 0.20)))
    for nm, s in tut[:2]:
        varyant.append((f"{nm[:22]} kötü %33 ele", esik_maske(VAL[nm], y1sig, s[0], 0.33)))
    if len(puan_ozellik) >= 2:
        varyant.append(("birleşik puan kötü %20 ele", puan_maske(0.20)))
        varyant.append(("birleşik puan kötü %33 ele", puan_maske(0.33)))
    out()
    out(f"  Birleşik puan = şu özelliklerin Y1'e göre yüzdelik ortalaması: {', '.join(puan_ozellik)}")

    out()
    out("=== BÖLÜM 2a: Eleme tek tek (sadece Y2 = eşiğin görmediği yarı, sonuçlanan sinyaller) ===")
    out(f"  {'':<36}{'kalan n':>8}{'1,5x%':>7}{'ort':>7}{'medyan':>8}{'elenen n':>9}{'1,5x%':>7}{'ort':>7}{'medyan':>8}")
    for ad, keep in varyant:
        a, b = k2 & keep, k2 & ~keep
        def bil(m, w):
            if m.sum() == 0:
                return f"{0:>{w}}{'-':>7}{'-':>7}{'-':>8}"
            return (f"{m.sum():>{w}}{HIT[m].mean() * 100:>7.1f}{f1(np.nanmean(RET[m]), 0):>7}"
                    f"{f1(np.nanmedian(RET[m]), 0):>8}")
        out(f"  {ad:<36}{bil(a, 8)}{bil(b, 9)}")

    out()
    out("=== BÖLÜM 2b: Portföy (Kuyruk 2 kuralı), 20 sıra tohumu ===")
    out("  Sütunlar K10..K20%1,5: Kuyruk 2'yi geçen tohum sayısı (/20). Diğerleri K=20 maliyet %0,8 medyanları.")
    out(f"  {'':<36}{'sinyal':>7}{'K10':>5}{'K15':>5}{'K20':>5}{'K30':>5}{'K20%1,5':>8}"
        f"{'yıllık':>8}{'maksDüş':>8}{'22hariç':>8}{'Y1':>7}{'Y2':>7}{'ekAlım':>7}  karar")
    key = F[ONCELIK]
    temel = None
    for ad, keep in varyant:
        sl = [sig[x] for x in np.flatnonzero(keep)]
        res = {a: [] for a in AYAR}
        ek = []
        for (k, c) in AYAR:
            for s in SEEDS:
                e, ntr, nek = portfoy(C, Cf, sl, T, start, key, k, s, c)
                m = KP.metrics(e, ds)
                res[(k, c)].append(m["cagr"])
                if (k, c) == ANA:
                    ek.append((m["cagr"], m["dd"], m["ex22"], KG.cagr(e[:mid + 1], ds[:mid + 1]),
                               KG.cagr(e[mid:], ds[mid:]), nek))
        res = {a: np.array(v) for a, v in res.items()}
        ek = np.array(ek)
        med = np.nanmedian(ek, axis=0)
        if temel is None:
            temel = (res, med)
            yen = "".join(f"{'-':>5}" for _ in AYAR[:4]) + f"{'-':>8}"
            karar = "(kıyas)"
        else:
            say = [int((res[a] > temel[0][a]).sum()) for a in AYAR]
            yen = "".join(f"{x:>5}" for x in say[:4]) + f"{say[4]:>8}"
            ok_tohum = all(x >= ESIK for x in say)
            ok_y2 = med[4] > temel[1][4]
            karar = "SAĞLAM" if ok_tohum and ok_y2 else ("Y2'de zayıf" if ok_tohum else "-")
        out(f"  {ad:<36}{len(sl):>7}{yen}{f1(med[0]):>8}{f1(med[1]):>8}{f1(med[2]):>8}"
            f"{f1(med[3], 0):>7}{f1(med[4], 0):>7}{med[5]:>7.0f}  {karar}")
        out(f"  {'':<36}medyan yıllık: " + "  ".join(
            f"K{k}{'%1,5' if c > 1 else ''} {f1(np.nanmedian(res[(k, c)]), 0)}" for k, c in AYAR))

    # ---------------- BÖLÜM 3 ----------------
    out()
    out(f"=== BÖLÜM 3: Son sinyaller (son {SON_GUN} işlem günü): puanlar (0-100, 100 = iyi taraf) ===")
    son = np.flatnonzero(SI >= T - SON_GUN)
    m20, m33 = (puan_maske(0.20), puan_maske(0.33)) if len(puan_ozellik) >= 2 else (None, None)
    bas = "".join(f"{nm[:12]:>14}" for nm in puan_ozellik)
    out(f"  {'hisse':<8}{'sinyal':>11}{'durum':>9}{'getiri':>8}{'1,5x':>6}{bas}{'puan':>7}  eleme")
    PCT = {nm: yon_pct(VAL[nm], y1sig, secim[nm][0]) * 100 for nm in puan_ozellik}
    for x in son:
        s = sonuc[x]
        durum = s[0] if s else "-"
        ret = f1(s[2], 1) if s else "-"
        hit = ("evet" if s[1] else "hayır") if s else "-"
        deg = "".join(f"{PCT[nm][x]:>14.0f}" if np.isfinite(PCT[nm][x]) else f"{'-':>14}" for nm in puan_ozellik)
        pu = f"{P[x] * 100:>7.0f}" if np.isfinite(P[x]) else f"{'-':>7}"
        el = ""
        if m20 is not None:
            el = "%20'de elenir" if not m20[x] else ("%33'te elenir" if not m33[x] else "alınır")
        out(f"  {names[SJ[x]]:<8}{dates[SI[x]]:%d.%m.%Y}{durum:>9}{ret:>8}{hit:>6}{deg}{pu}  {el}")
    out("  Not: 'sinyal' tarihi sinyal günüdür, giriş ertesi gün kapanışı. Sitedeki giriş tarihi bir gün sonradır.")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(close, volume)
    with open("kuyruk_eleme_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
