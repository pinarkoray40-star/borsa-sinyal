"""
kuyruk_cikis.py - Cikis kuralinin saglamlik testi. Hicbir dosyayi degistirmez, siteye dokunmaz; sadece rapor yazar
(Actions logu + kuyruk_cikis_rapor.txt).

Soru: sitedeki cikis kurali (en yuksek kapanistan %25 dusus ya da 252. gun) tek bir ayarda mi iyi, yoksa
komsu ayarlarda da (stop %20/%25/%30, sure 126/252/400 gun) ayni sonucu veriyor mu?

Portfoy mantigi kuyruk2.py ile ayni (kuyruk2_block'tan kopyalandi): teyitli BH girisleri (kuyruk_teyit.girisler),
giris = ertesi gun kapanisi, pozisyon = portfoy degeri / K, ayni gun cok sinyal varsa 20 gunluk medyan islem hacmi
(TL) yuksek olan once, 1,5x'te piramit (bir pay daha), izleyen stop + sure siniri, %0,8 maliyet (alis+satis).
Iki blok:
  Kuyruk 3 : kapisiz + guc 60g yuzdeligi >=%70 filtresi (siteye 18 Aralik 2026'da girdi)
  Kuyruk 2 : kapi %40 (genislik 50 gun ortalamasi ustu hisse orani), guc filtresi yok
Pencereler: tum donem ve 25.03.2024 sonrasi. K = 10 / 20 / 30 pozisyon.

KONTROL: kuyruk_guc.py raporunda tum donem Kuyruk 3 (filtre >=%70) K20 yillik ~+167, maks dusus ~-26, Calmar ~6,4;
Kuyruk 2 (temel) K20 ~+152, -23, 6,7 idi. Burada stop %25 / 252 gun satirinin bunlara yakin cikmasi gerekir.
Yakin degilse test yanlis kurulmustur, sonuc kullanilmamali.

SAGLAM = ana ayar (stop %25, 252 gun, K20) komsu 8 ayarin ortanca Calmar'indan kotu degil (komsu ortanca >= %80 ana) ve
hicbir komsu ayar tum K'larda anayi belirgin (%20+) gecmiyor. Aksi halde ana ayar tek bir noktaya uydurulmus olabilir.
Not: sonuc ayni veride denendi, canli karne ile sinanmali; hisse listesi bugunun listesi (hayatta kalma yanliligi).
"""
import warnings

import numpy as np

import buyuk as BY
import kuyruk_gelistir as KG
import kuyruk_gevset as GV
import kuyruk_teyit as KY

warnings.filterwarnings("ignore")

LINES = []
F_GUC = "güç 60g"
OOS_BAS = "2024-03-25"
STOPLAR = [20.0, 25.0, 30.0]
SURELER = [126, 252, 400]
KLAR = [10, 20, 30]
ANA = (25.0, 252)
ANA_K = 20
COST = 0.8
PYR = 1.5


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def f1(x, d=1):
    return "  -" if x is None or not np.isfinite(x) else f"{x:.{d}f}"


def sim(C, Cf, by_day, s, K, sl, hold, cost=COST, pyr=PYR):
    """kuyruk2_block ile ayni portfoy dongusu; by_day = {giris gunu: [(hisse, oncelik anahtari), ...]}"""
    T = C.shape[0]
    half = cost / 200.0
    slr = sl / 100.0
    cash = 1.0
    pos = {}
    eq = np.full(T, np.nan)
    for t in range(s, T):
        for j in list(pos.keys()):
            q = pos[j]
            p = Cf[t, j]
            if np.isfinite(p) and p > q["pk"]:
                q["pk"] = p
            if (np.isfinite(p) and p <= q["pk"] * (1 - slr)) or (t - q["t"] >= hold):
                cash += q["sh"] * p * (1 - half)
                del pos[j]
                continue
            if not q["ek"] and np.isfinite(p) and p >= q["e"] * pyr:
                V = cash + sum(v["sh"] * Cf[t, jj] for jj, v in pos.items())
                size = min(V / K, cash)
                if size > V / K * 0.5:
                    cash -= size
                    q["sh"] += size * (1 - half) / p
                    q["ek"] = True
                else:
                    q["ek"] = True
        lst = by_day.get(t)
        if lst:
            lst = sorted(lst, key=lambda x: -x[1])
            V = cash + sum(v["sh"] * Cf[t, jj] for jj, v in pos.items())
            for j, _ in lst:
                p = C[t, j]
                if j in pos:
                    continue
                if len(pos) >= K or cash <= 1e-9:
                    continue
                if not np.isfinite(p) or p <= 0:
                    continue
                size = min(V / K, cash)
                cash -= size
                pos[j] = {"sh": size * (1 - half) / p, "pk": p, "e": p, "t": t, "ek": False}
        eq[t] = cash + sum(v["sh"] * Cf[t, jj] for jj, v in pos.items())
    return eq[s:]


def cagr(e, d):
    yrs = (d[-1] - d[0]).days / 365.25
    if yrs < 0.2 or e[0] <= 0:
        return np.nan
    return ((e[-1] / e[0]) ** (1 / yrs) - 1) * 100


def metrik(e, d):
    e = np.asarray(e, dtype=float)
    c = cagr(e, d)
    dd = float((e / np.maximum.accumulate(e) - 1).min() * 100)
    calmar = c / abs(dd) if np.isfinite(c) and dd < -0.01 else np.nan
    mid = len(e) // 2
    y1 = cagr(e[:mid + 1], d[:mid + 1])
    y2 = cagr(e[mid:], d[mid:])
    yearly = {}
    prev = e[0]
    yrs_arr = np.asarray(d.year)
    for y in sorted(set(yrs_arr)):
        k = np.flatnonzero(yrs_arr == y)[-1]
        yearly[int(y)] = (e[k] / prev - 1) * 100
        prev = e[k]
    return {"cagr": c, "dd": dd, "calmar": calmar, "y1": y1, "y2": y2, "yearly": yearly}


def run(close, volume):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    T, N = C.shape
    dates = close.index
    ob = GV.Onbellek(close, volume)
    feats = {ad: K for ad, K in KG.ozellikler(close, volume).items() if hasattr(K, "shape") and K.shape == (T, N)}
    m0 = ob.maske(**GV.TEMEL_P)
    ei, ej = BY.sinyaller(m0, BY.PARAM["cooldown"])
    sig0 = sorted(zip((int(i) for i in ei), (int(j) for j in ej)))
    s_oos = int(dates.searchsorted(np.datetime64(OOS_BAS)))

    med = (close * volume).rolling(20, min_periods=10).median().to_numpy()
    ma50c = close.rolling(50, min_periods=40).mean()
    gen = (((close > ma50c) & ma50c.notna()).sum(axis=1) / ma50c.notna().sum(axis=1).replace(0, np.nan)).to_numpy()
    kap40 = np.isfinite(gen) & (gen < 0.40)
    kapisiz = np.zeros(T, dtype=bool)

    ent = KY.girisler(C, sig0, 0)
    P = GV.yuzdelik({F_GUC: feats[F_GUC]}, ent)[F_GUC]
    pr = {(i, j): P.get((i, j), np.nan) for t, i, j in ent}
    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse. BH teyitli giris {len(ent)}. "
        f"Bugunku genislik %{gen[-1] * 100:.0f}.")
    out(f"Izgara: stop {', '.join(f'%{x:.0f}' for x in STOPLAR)} x sure {', '.join(str(x) for x in SURELER)} gun x K {', '.join(str(x) for x in KLAR)}.")

    def gunluk(kap, mod):
        by_day = {}
        for t, i, j in ent:
            if kap[t]:
                continue
            p = pr[(i, j)]
            if mod == "f70" and np.isfinite(p) and p < 0.7:
                continue
            key = float(med[i, j]) if np.isfinite(med[i, j]) else -1.0
            by_day.setdefault(t, []).append((j, key))
        return by_day

    BLOKLAR = [("KUYRUK 3 (kapisiz + guc 60g >=%70)", kapisiz, "f70"),
               ("KUYRUK 2 (kapi %40, guc filtresi yok)", kap40, "temel")]
    ozet = []
    for bad, kap, mod in BLOKLAR:
        by_day = gunluk(kap, mod)
        if not by_day:
            continue
        s_tum = min(by_day)
        for wad, s in (("TUM DONEM", s_tum), ("SON DONEM (25.03.2024-)", max(s_oos, 0))):
            ds = dates[s:]
            out()
            out(f"=== {bad} | {wad} ({ds[0]:%d.%m.%Y} - {ds[-1]:%d.%m.%Y}) ===")
            out("  stop / sure | Calmar K10 K20 K30 | K20: yillik maksDus  Y1  Y2")
            R = {}
            for sl in STOPLAR:
                for hold in SURELER:
                    for K in KLAR:
                        e = sim(C, Cf, by_day, s, K, sl, hold)
                        R[(sl, hold, K)] = metrik(e, ds)
                    r10, r20, r30 = (R[(sl, hold, k)] for k in KLAR)
                    isaret = "  <- site" if (sl, hold) == ANA else ""
                    out(f"  %{sl:.0f} / {hold:>3}g | {f1(r10['calmar'])} {f1(r20['calmar'])} {f1(r30['calmar'])}"
                        f" | {f1(r20['cagr'], 0)} {f1(r20['dd'], 0)} {f1(r20['y1'], 0)} {f1(r20['y2'], 0)}{isaret}")
            base = R[(ANA[0], ANA[1], ANA_K)]["calmar"]
            komsu = [R[(sl, hold, ANA_K)]["calmar"] for sl in STOPLAR for hold in SURELER if (sl, hold) != ANA]
            komsu = [x for x in komsu if np.isfinite(x)]
            med_k = float(np.median(komsu)) if komsu else np.nan
            alt = []
            for sl in STOPLAR:
                for hold in SURELER:
                    if (sl, hold) == ANA:
                        continue
                    say = sum(1 for K in KLAR
                              if np.isfinite(R[(sl, hold, K)]["calmar"]) and np.isfinite(R[(ANA[0], ANA[1], K)]["calmar"])
                              and R[(sl, hold, K)]["calmar"] >= 1.2 * R[(ANA[0], ANA[1], K)]["calmar"])
                    if say >= 2:
                        alt.append(f"%{sl:.0f}/{hold}g")
            saglam = np.isfinite(base) and np.isfinite(med_k) and med_k >= 0.8 * base and not alt
            out(f"  Ana ayar Calmar {f1(base)}, komsu ortanca {f1(med_k)}, en kotu komsu {f1(min(komsu) if komsu else np.nan)}; "
                f"anayi 2/3 K'da %20+ gecen: {', '.join(alt) if alt else 'yok'}  -> {'SAGLAM' if saglam else 'DIKKAT'}")
            ozet.append((bad, wad, saglam, alt))
            if wad == "TUM DONEM":
                ys = sorted(R[(ANA[0], ANA[1], ANA_K)]["yearly"])
                out("  Ana ayar yil yil % (K20): " + " ".join(f"{y}: {f1(R[(ANA[0], ANA[1], ANA_K)]['yearly'][y], 0)}" for y in ys))

    out()
    out("=== OZET ===")
    for bad, wad, saglam, alt in ozet:
        out(f"  {bad} | {wad}: {'SAGLAM' if saglam else 'DIKKAT'}" + (f" (alternatif: {', '.join(alt)})" if alt else ""))
    out()
    out("Kural: dortu de SAGLAM ise cikis kurali %25 / 252 gun kalir. DIKKAT varsa siteye dokunmayiz, alternatifi "
        "once ayri sekmede canli izleriz. Sonuc ayni veride denendi, canli karne ile sinanmali.")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(close, volume)
    with open("kuyruk_cikis_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
