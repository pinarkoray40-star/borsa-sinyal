"""
kuyruk_teyit.py - "Ertesi gün yukarı kapanırsa al" teyidinin eşik sağlamlığı testi.
Hiçbir dosyayı değiştirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kuyruk_teyit_rapor.txt).

Kural: Büyük Hareket sinyali (gün i). Ertesi gün (i+1) kapanışı, sinyal günü kapanışına göre en az E% ise
o gün kapanıştan al; değilse sinyali atla. Sonrası Kuyruk 2: K=20, işlem hacmi önce, stop %25, 252 gün,
1,5x'te ek alım. E = -3, -2, -1, 0, +1, +2, +3, +5. Ek olarak: 2. gün teyidi (i+2 kapanışı sinyal
kapanışının üstündeyse i+2'de al).

Etki gerçekse sonuç eşikler boyunca DÜZGÜN değişmeli (sadece %0'da iyi olmamalı).
Her eşik için: tek tek (Y1 | Y2) 1,5x oranı ve ortalama; portföy K10/15/20/30 + K20 maliyet %1,5;
aynı sayıda sinyali rastgele eleyen 20 denemeye karşı sınav; yıl yıl. En sonda son sinyallerin
ertesi gün getirisi ve teyit durumu.
"""
import warnings

import numpy as np

import buyuk as BY
import kuyruk_gelistir as KG
import kuyruk_portfoy as KP
import kuyruk_teknik as KT

warnings.filterwarnings("ignore")

LINES = []
AYAR = ((10, 0.8), (15, 0.8), (20, 0.8), (30, 0.8), (20, 1.5))
ANA = (20, 0.8)
ESIKLER = (-3, -2, -1, 0, 1, 2, 3, 5)
ALT = 20
ESIK = 18
SON_GUN = 60
f1 = KT.f1


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def girisler(C, sig, e_pct, gun=1):
    T = C.shape[0]
    ent = []
    for i, j in sig:
        t = i + gun
        ps = C[i, j]
        if t >= T or not np.isfinite(ps) or ps <= 0 or not np.isfinite(C[t, j]):
            continue
        if e_pct is None or (C[t, j] / ps - 1) * 100 >= e_pct:
            ent.append((t, i, j))
    return ent


def run(close, volume):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    T, N = C.shape
    dates = close.index
    names = [str(c).replace(".IS", "") for c in close.columns]
    mask = BY.ozellikler(close, volume)
    ei, ej = BY.sinyaller(mask, BY.PARAM["cooldown"])
    sig = sorted(zip((int(i) for i in ei), (int(j) for j in ej)))
    key = KG.ozellikler(close, volume)["işlem hacmi (TL)"]
    start = sig[0][0] + KG.DELAY
    ds = dates[start:]
    mid = len(ds) // 2
    sinir = start + mid

    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse, Büyük Hareket sinyali {len(sig)}.")
    out(f"Yarılar: Y1 {ds[0]:%d.%m.%Y} - {ds[mid]:%d.%m.%Y}, Y2 {ds[mid]:%d.%m.%Y} - {ds[-1]:%d.%m.%Y}.")

    var = [("Kuyruk 2 (teyitsiz)", girisler(C, sig, None))]
    for e in ESIKLER:
        var.append((f"ertesi gün >= {e:+d}%", girisler(C, sig, e)))
    var.append(("2. gün kapanış >= sinyal kapanışı", girisler(C, sig, 0, gun=2)))
    base_ent = var[0][1]

    # ---------------- BÖLÜM 1 ----------------
    out()
    out("=== BÖLÜM 1: Tek tek (sonuçlanan işlemler) ===")
    out(f"  {'':<36}{'giriş':>6}{'Y1 1,5x%':>9}{'Y1 ort':>8}{'Y2 1,5x%':>9}{'Y2 ort':>8}{'Y2 med':>8}{'Y2 kaz%':>8}")
    for ad, ent in var:
        rs = [(i, KT.tek_t0(C, Cf, t, j)) for t, i, j in ent]
        rs = [(i, s) for i, s in rs if s is not None and s[0] == "kapandı"]
        y1 = [s for i, s in rs if i < sinir]
        y2 = [s for i, s in rs if i >= sinir]

        def bil(lst):
            if not lst:
                return np.nan, np.nan, np.nan, np.nan
            h = np.mean([s[1] for s in lst]) * 100
            r = np.array([s[2] for s in lst])
            return h, np.mean(r), np.median(r), np.mean(r > 0) * 100
        a, b = bil(y1), bil(y2)
        out(f"  {ad:<36}{len(ent):>6}{a[0]:>9.1f}{f1(a[1], 0):>8}{b[0]:>9.1f}{f1(b[1], 0):>8}{f1(b[2], 0):>8}"
            f"{b[3]:>8.1f}")

    # ---------------- BÖLÜM 2 ----------------
    out()
    out("=== BÖLÜM 2: Portföy (K=20, işlem hacmi önce, 1,5x'te ek alım) ===")
    out(f"  2. satır: aynı sayıda sinyali RASTGELE eleyen {ALT} denemeden kaçını geçtiği (her ayar + K20 Y2).")
    out(f"  SAĞLAM = her ayarda ve Y2'de en az {ESIK}/{ALT} VE en az 4/5 ayarda Kuyruk 2'yi geçmek.")
    out(f"  {'':<36}{'giriş':>6}{'K10':>6}{'K15':>6}{'K20':>6}{'K30':>6}{'K20%1,5':>8}"
        f"{'maksDüş':>8}{'22hariç':>8}{'Y1':>6}{'Y2':>6}  karar")
    temel = None
    yillar = []
    for ad, ent in var:
        bd = KT.build_ent(ent, key)
        cg = {}
        for (k, c) in AYAR:
            e, _, _ = KT.port(C, Cf, bd, start, k, c)
            m = KP.metrics(e, ds)
            cg[(k, c)] = m["cagr"]
            if (k, c) == ANA:
                mm = m
                y1 = KG.cagr(e[:mid + 1], ds[:mid + 1])
                y2 = KG.cagr(e[mid:], ds[mid:])
        yillar.append((ad, mm["yearly"]))
        if temel is None:
            temel = cg
            say = None
            karar = "(kıyas)"
        else:
            n = min(len(ent), len(base_ent))
            RM = {a: [] for a in AYAR}
            RY2 = []
            for s in range(ALT):
                sec = np.random.default_rng(100 + s).choice(len(base_ent), n, replace=False)
                bd2 = KT.build_ent([base_ent[x] for x in sorted(sec)], key)
                for (k, c) in AYAR:
                    e, _, _ = KT.port(C, Cf, bd2, start, k, c)
                    RM[(k, c)].append(KP.metrics(e, ds)["cagr"])
                    if (k, c) == ANA:
                        RY2.append(KG.cagr(e[mid:], ds[mid:]))
            say = [int((cg[a] > np.array(RM[a])).sum()) for a in AYAR]
            say_y2 = int((y2 > np.array(RY2)).sum())
            gecK2 = sum(cg[a] > temel[a] for a in AYAR)
            karar = "SAĞLAM" if all(x >= ESIK for x in say) and say_y2 >= ESIK and gecK2 >= 4 else "-"
        out(f"  {ad:<36}{len(ent):>6}" + "".join(f"{f1(cg[a], 0):>6}" for a in AYAR[:4])
            + f"{f1(cg[AYAR[4]], 0):>8}{f1(mm['dd'], 0):>8}{f1(mm['ex22'], 0):>8}{f1(y1, 0):>6}{f1(y2, 0):>6}"
            f"  {karar}")
        if say is not None:
            out(f"  {'':<36}rastgele elemeyi geçtiği: " + " ".join(f"{x}/{ALT}" for x in say)
                + f"  Y2 {say_y2}/{ALT}   Kuyruk 2'yi geçtiği ayar {gecK2}/5")

    out()
    out("=== Yıl yıl % (K=20) ===")
    ys = sorted({y for _, d in yillar for y in d})
    out(f"  {'':<36}" + "".join(f"{y:>7}" for y in ys))
    for ad, d in yillar:
        out(f"  {ad:<36}" + "".join(f"{f1(d.get(y, np.nan), 0):>7}" for y in ys))

    # ---------------- BÖLÜM 3 ----------------
    out()
    out(f"=== BÖLÜM 3: Son sinyaller (son {SON_GUN} işlem günü): ertesi gün getirisi ve teyit ===")
    out(f"  {'hisse':<8}{'sinyal':>11}{'sinyal kap.':>12}{'ertesi kap.':>12}{'ertesi %':>9}{'şimdi %':>9}  teyit (>=%0)")
    son_ent = set((i, j) for _, i, j in var[0][1])
    for i, j in sig:
        if i < T - SON_GUN:
            continue
        ps = C[i, j]
        if i + 1 < T and np.isfinite(C[i + 1, j]):
            pn = C[i + 1, j]
            ne = (pn / ps - 1) * 100
            simdi = (Cf[-1, j] / pn - 1) * 100
            ty = "AL" if ne >= 0 else "atla"
            out(f"  {names[j]:<8}{dates[i]:%d.%m.%Y}{ps:>12.2f}{pn:>12.2f}{f1(ne):>9}{f1(simdi):>9}  {ty}")
        else:
            out(f"  {names[j]:<8}{dates[i]:%d.%m.%Y}{ps:>12.2f}{'-':>12}{'-':>9}{'-':>9}  yarın kapanışa bak")
    out("  'şimdi %' = ertesi gün kapanışından bugüne getiri (girilmiş olsaydı).")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(close, volume)
    with open("kuyruk_teyit_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
