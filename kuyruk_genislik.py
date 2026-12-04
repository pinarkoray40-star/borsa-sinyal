"""
kuyruk_genislik.py - Kapı D (piyasa genişliği) eşik sağlamlığı testi.
Hiçbir dosyayı değiştirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kuyruk_genislik_rapor.txt).

Temel: teyitli Kuyruk 2 (sitedeki kural). Kapı D: hisselerin 50 günlük ortalamasının üstünde olanların oranı
eşiğin altındaysa YENİ alım yok (eldekiler, stop ve ek alım aynen devam).
Eşikler: %30, %35, %40, %45, %50. Ek: "genişlik eşik altında VE 10 gün öncekinden düşük" (düşerken kapat,
toparlanırken aç) varyantı %40'ta.

Etki gerçekse sonuç eşikler boyunca DÜZGÜN olmalı (sadece %40'ta iyi olmamalı).
Her eşik için aynı sınav (kuyruk_saglamlik.py): aynı sayıda girişi rastgele eleyen 20 denemeye karşı Calmar;
DAHA SAĞLAM = K20'de maks düşüş en az 3 puan iyi, Calmar en az 4/5 ayarda temelden iyi, her ayarda
rastgeleyi en az 18/20 geçmek, Y1 ve Y2 temelden en fazla 15 puan düşük.
Sonunda: kapının kapalı kaldığı dönemler ve son 30 günün genişliği.
"""
import warnings

import numpy as np

import buyuk as BY
import kuyruk_gelistir as KG
import kuyruk_saglamlik as KS
import kuyruk_teknik as KT
import kuyruk_teyit as KY

warnings.filterwarnings("ignore")

LINES = []
AYAR = KS.AYAR
ANA = KS.ANA
ALT = 20
ESIK = 18
ESIKLER = (0.30, 0.35, 0.40, 0.45, 0.50)
f1 = KT.f1


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def donemler(kapali, dates, start):
    """Kapının kapalı olduğu kesintisiz dönemler (en az 5 gün)."""
    res = []
    t = start
    T = len(kapali)
    while t < T:
        if kapali[t]:
            s = t
            while t < T and kapali[t]:
                t += 1
            if t - s >= 5:
                res.append((dates[s], dates[t - 1], t - s))
        else:
            t += 1
    return res


def run(close, volume):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    T, N = C.shape
    dates = close.index
    mask = BY.ozellikler(close, volume)
    ei, ej = BY.sinyaller(mask, BY.PARAM["cooldown"])
    sig = sorted(zip((int(i) for i in ei), (int(j) for j in ej)))
    key = KG.ozellikler(close, volume)["işlem hacmi (TL)"]
    start = sig[0][0] + KG.DELAY
    ds = dates[start:]
    mid = len(ds) // 2

    ma50c = close.rolling(50, min_periods=40).mean()
    gen = (((close > ma50c) & ma50c.notna()).sum(axis=1)
           / ma50c.notna().sum(axis=1).replace(0, np.nan)).to_numpy()
    gen10 = np.full(T, np.nan)
    gen10[10:] = gen[:-10]

    tabani = KY.girisler(C, sig, 0)
    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse, Büyük Hareket sinyali {len(sig)}, "
        f"teyitli giriş {len(tabani)}.")
    out(f"Yarılar: Y1 {ds[0]:%d.%m.%Y} - {ds[mid]:%d.%m.%Y}, Y2 {ds[mid]:%d.%m.%Y} - {ds[-1]:%d.%m.%Y}.")

    var = [("TEMEL (teyitli, kapısız)", None)]
    for e in ESIKLER:
        var.append((f"genişlik < %{e * 100:.0f} alım yok", np.isfinite(gen) & (gen < e)))
    var.append(("genişlik < %40 VE düşüyor (10g)",
                np.isfinite(gen) & (gen < 0.40) & np.isfinite(gen10) & (gen < gen10)))

    out()
    out("Kapının kapalı olduğu gün oranı (test süresi): "
        + ", ".join(f"{ad.split(' alım')[0]} %{k[start:].mean() * 100:.0f}" for ad, k in var[1:]))

    out()
    out("=== Portföy: K=20 satırı detaylı; K10..K20%1,5 sütunları yıllık % ===")
    out(f"  {'':<34}{'K10':>6}{'K15':>6}{'K20':>6}{'K30':>6}{'K20%1,5':>8}{'maksDüş':>8}{'Calmar':>7}"
        f"{'Y1':>6}{'Y2':>6}{'kırmızı%':>9}{'enKötüYıl':>10}  karar")
    temel = None
    yillar = []
    ozet = []
    for ad, kapi in var:
        W = {} if kapi is None else {(i, j): (0.0 if kapi[t] else 1.0) for t, i, j in tabani}
        M = {a: KS.olc(C, Cf, tabani, W, key, start, ds, mid, *a) for a in AYAR}
        m = M[ANA]
        yillar.append((ad, m["yearly"]))
        satir = (f"  {ad:<34}" + "".join(f"{f1(M[a]['cagr'], 0):>6}" for a in AYAR[:4])
                 + f"{f1(M[AYAR[4]]['cagr'], 0):>8}{f1(m['dd'], 0):>8}{m['calmar']:>7.2f}{f1(m['y1'], 0):>6}"
                 f"{f1(m['y2'], 0):>6}{m['kirmizi']:>9.1f}{f1(m['enkotu'], 0):>10}")
        if kapi is None:
            temel = M
            out(satir + "  (kıyas)")
            continue
        n_etki = sum(1 for t, i, j in tabani if kapi[t])
        if n_etki == 0:
            out(satir + "  -")
            out(f"  {'':<34}bu dönemde hiç etkilenen giriş yok")
            continue
        R = {a: [] for a in AYAR}
        for s in range(ALT):
            rng = np.random.default_rng(200 + s)
            sec = set(rng.choice(len(tabani), n_etki, replace=False).tolist())
            W2 = {(i, j): (0.0 if x in sec else 1.0) for x, (_, i, j) in enumerate(tabani)}
            for a in AYAR:
                R[a].append(KS.olc(C, Cf, tabani, W2, key, start, ds, mid, *a)["calmar"])
        say = [int((M[a]["calmar"] > np.array(R[a])).sum()) for a in AYAR]
        gec = sum(M[a]["calmar"] > temel[a]["calmar"] for a in AYAR)
        t0 = temel[ANA]
        ok = (m["dd"] >= t0["dd"] + 3 and gec >= 4 and all(x >= ESIK for x in say)
              and m["y1"] >= t0["y1"] - 15 and m["y2"] >= t0["y2"] - 15)
        if ad.startswith("genişlik <"):
            ozet.append((ad, ok, gec, m["calmar"] > t0["calmar"]))
        out(satir + ("  DAHA SAĞLAM" if ok else "  -"))
        out(f"  {'':<34}etkilenen giriş {n_etki}; Calmar'da rastgeleyi geçtiği: "
            + " ".join(f"{x}/{ALT}" for x in say) + f"; temelden iyi Calmar {gec}/5 ayar")

    out()
    n_ok = sum(o[1] for o in ozet)
    n_iyi = sum(o[3] for o in ozet)
    out(f"ÖZET: {len(ozet)} eşikten {n_ok} tanesi DAHA SAĞLAM, {n_iyi} tanesinde K20 Calmar temelden iyi.")
    if n_iyi >= 4 and n_ok >= 3:
        out("  -> Eşikler boyunca DÜZGÜN: Kapı D siteye eklenebilir.")
    elif n_iyi >= 4:
        out("  -> Yön tutarlı ama sınavı geçen eşik az: dikkatli, orta eşik seçilmeli.")
    else:
        out("  -> DÜZGÜN DEĞİL: %40 sonucu şans olabilir, siteye eklemeyelim.")

    out()
    out("=== Yıl yıl % (K=20) ===")
    ys = sorted({y for _, d in yillar for y in d})
    out(f"  {'':<34}" + "".join(f"{y:>7}" for y in ys))
    for ad, d in yillar:
        out(f"  {ad:<34}" + "".join(f"{f1(d.get(y, np.nan), 0):>7}" for y in ys))

    out()
    out("=== Kapının (%40) kapalı kaldığı dönemler (en az 5 gün) ===")
    k40 = np.isfinite(gen) & (gen < 0.40)
    for a, b, n in donemler(k40, dates, start):
        out(f"  {a:%d.%m.%Y} - {b:%d.%m.%Y}  {n:>4} gün")

    out()
    out("=== Son 30 işlem günü genişlik ===")
    for t in range(max(0, T - 30), T):
        g = gen[t]
        durum = "KAPALI" if np.isfinite(g) and g < 0.40 else "açık"
        out(f"  {dates[t]:%d.%m.%Y}  %{g * 100:>4.0f}  {durum}")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(close, volume)
    with open("kuyruk_genislik_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
