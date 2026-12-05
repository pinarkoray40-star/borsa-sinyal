"""
kuyruk_hissede.py - "Hep hissede" Kuyruk 2 testi.
Hiçbir dosyayı değiştirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kuyruk_hissede_rapor.txt).

TEMEL (sitedeki kural): Büyük Hareket, teyit %0, Kapı D (genişlik < %40 -> yeni alım yok), K=20, işlem hacmi
önce, izleyen stop %25, 252 gün, 1,5x'te ek alım, maliyet %0,8. Boş kalan para NAKİTTE (getirisi 0) bekler.

Soru: boştaki parayla hissede kalmanın en iyi yolu ne? Denenenler:
  A   : Kapı yok (tüm teyitli sinyaller alınır)
  B   : Kapı kapalıyken sinyal YARIM pozisyonla alınır
  C1  : PARK dayanıklı: boştaki para, likit hisseler içinde dayanıklılığı (endeks düşerken dayanma, 120g) en
        yüksek 20 hisseye eşit dağılır; 21 günde bir yenilenir. Kuyruk sinyali gelince parktan satılıp alınır,
        Kuyruk işlemi kapanınca para parka döner (her aktarımda maliyet).
  C2  : PARK güçlü: aynı, ama 120 günlük getirisi en yüksek 20 likit hisse
  D   : PARK BIST 100: boştaki para endekste
  E   : YENİDEN GİRİŞ: zirvede en az +%50 kazançta olup izleyen stopla çıkan hisse, sonraki 252 gün içinde eski
        zirvesinin üstünde kapanırsa yeniden alınır (kapıya bakılmaz, yer varsa)
  C1+E, A+C1
Sınavlar:
  C1/C2: aynı kurallarla RASTGELE 20 likit hisselik park sepeti (20 deneme). Seçim gerçekten işe yarıyorsa
         rastgele sepetten iyi olmalı.
  E    : aynı hisselere aynı pencerede RASTGELE bir günde yeniden giriş (20 deneme).
HİSSEDE İYİ = yıllık en az 4/5 ayarda temelden yüksek, K20 maks düşüş temelden en fazla 5 puan kötü, en kötü yıl
pozitif, Y1 ve Y2 yıllığı temelden en fazla 10 puan düşük; rastgele kontrolü olanlarda ayrıca her ayarda
rastgelenin en az 18/20'sini (Calmar) geçmek.
Not: park sepetinin yenileme maliyeti her ayarda %0,8 alınır.
"""
import warnings

import numpy as np

import buyuk as BY
import kuyruk_gelistir as KG
import kuyruk_portfoy as KP
import kuyruk_teknik as KT
import kuyruk_teyit as KY

warnings.filterwarnings("ignore")

LINES = []
AYAR = ((10, 0.8), (15, 0.8), (20, 0.8), (30, 0.8), (20, 1.5))
ANA = (20, 0.8)
ALT = 20
ESIK = 18
GEN_ESIK = 0.40
SL, HOLD, PYR = 0.25, 252, 1.5
PARK_N, PARK_GUN, LIKIT = 20, 21, 0.5
RE_KAZANC, RE_GUN = 0.5, 252
f1 = KT.f1


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def gunluk_getiri(Cf):
    with np.errstate(divide="ignore", invalid="ignore"):
        rr = Cf[1:] / Cf[:-1] - 1
    rr = np.vstack([np.zeros((1, Cf.shape[1])), rr])
    rr[~np.isfinite(rr)] = 0.0
    return rr


def sepet(rr, Cf, puan, likit, start, rng=None, cost=0.8):
    """Park sepetinin günlük getirisi (T,) ve son listesi. puan None ise rastgele seçim."""
    T = Cf.shape[0]
    R = np.zeros(T)
    S, prev = np.array([], dtype=int), set()

    def sec(t):
        idx = np.flatnonzero(likit[t] & np.isfinite(Cf[t]))
        if puan is None:
            return rng.choice(idx, min(PARK_N, len(idx)), replace=False) if len(idx) else np.array([], int)
        sc = puan[t, idx]
        ok = np.isfinite(sc)
        idx, sc = idx[ok], sc[ok]
        return idx[np.argsort(-sc)[:PARK_N]]

    S = sec(start)
    prev = set(S.tolist())
    for t in range(start + 1, T):
        R[t] = rr[t, S].mean() if len(S) else 0.0
        if (t - start) % PARK_GUN == 0:
            S = sec(t)
            new = set(S.tolist())
            deg = len(new - prev) / max(len(new), 1)
            R[t] -= deg * cost / 100.0
            prev = new
    return R, S


def sim(C, Cf, ent, kapali, start, K, cost, kapi="tam", park=None, re=None, rng=None):
    """ent: t -> [(j, i)] tüm teyitli girişler (öncelik sırasıyla).
    kapi: tam / yok / yarim. park: boştaki paranın günlük getirisi ya da None (nakit).
    re: None / "kirilim" / "rastgele" (yeniden giriş)."""
    T = C.shape[0]
    half = cost / 200.0
    pk_mal = (1 - half) if park is not None else 1.0
    cash, pos, pnl = 1.0, {}, []
    bekle = {}
    nre = 0
    eq = np.full(T, np.nan)
    pay = np.full(T, np.nan)

    def deger():
        return cash + sum(v["sh"] * Cf[t, j] for j, v in pos.items())

    for t in range(start, T):
        if park is not None and t > start:
            cash *= 1 + park[t]
        for j in list(pos.keys()):
            q = pos[j]
            p = Cf[t, j]
            if np.isfinite(p) and p > q["pk"]:
                q["pk"] = p
            stop = np.isfinite(p) and p <= q["pk"] * (1 - SL)
            if stop or (t - q["t"] >= HOLD):
                pr = q["sh"] * p * (1 - half) * pk_mal
                cash += pr
                pnl.append(pr / q["inv"] - 1)
                if stop and re and q["pk"] >= q["e"] * (1 + RE_KAZANC):
                    tet = t + int(rng.integers(1, RE_GUN + 1)) if re == "rastgele" else None
                    bekle[j] = (t, q["pk"], tet)
                del pos[j]
                continue
            if not q["ek"] and np.isfinite(p) and p >= q["e"] * PYR:
                V = deger()
                size = min(V / K, cash)
                if size > V / K * 0.5:
                    cash -= size
                    q["sh"] += size * (1 - half) * pk_mal / p
                    q["inv"] += size
                q["ek"] = True
        lst = []
        kap = bool(kapali[t])
        for j, i in ent.get(t, []):
            if kap and kapi == "tam":
                continue
            lst.append((j, 0.5 if (kap and kapi == "yarim") else 1.0, False))
        for j in list(bekle.keys()):
            ts, pk, tet = bekle[j]
            if t - ts > RE_GUN:
                del bekle[j]
                continue
            p = C[t, j]
            if j in pos or not np.isfinite(p):
                continue
            if (tet is None and p > pk) or (tet is not None and t >= tet):
                lst.append((j, 1.0, True))
        if lst:
            V = deger()
            for j, w, isre in lst:
                if j in pos or len(pos) >= K or cash <= 1e-9:
                    continue
                p = C[t, j]
                if not np.isfinite(p) or p <= 0:
                    continue
                size = min(V / K * w, cash)
                cash -= size
                pos[j] = {"sh": size * (1 - half) * pk_mal / p, "pk": p, "e": p, "t": t, "ek": False, "inv": size}
                if isre:
                    nre += 1
                    bekle.pop(j, None)
        V = deger()
        eq[t] = V
        pay[t] = (V - cash) / V if V > 0 else np.nan
    return eq, np.array(pnl), pay, nre, bekle


def run(close, volume):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    T, N = C.shape
    dates = close.index
    kod = [c.replace(".IS", "") for c in close.columns]
    mask = BY.ozellikler(close, volume)
    ei, ej = BY.sinyaller(mask, BY.PARAM["cooldown"])
    sig = sorted(zip((int(i) for i in ei), (int(j) for j in ej)))
    F = KG.ozellikler(close, volume)
    key = F["işlem hacmi (TL)"]
    likit = np.nan_to_num(key, nan=0.0) >= LIKIT
    start = sig[0][0] + KG.DELAY
    ds = dates[start:]
    mid = len(ds) // 2

    ma50c = close.rolling(50, min_periods=40).mean()
    gen = (((close > ma50c) & ma50c.notna()).sum(axis=1)
           / ma50c.notna().sum(axis=1).replace(0, np.nan)).to_numpy()
    kapali = np.isfinite(gen) & (gen < GEN_ESIK)

    tabani = KY.girisler(C, sig, 0)

    def kv(i, j):
        v = key[i, j]
        return -v if np.isfinite(v) else 9e99

    ent = {}
    for t, i, j in tabani:
        ent.setdefault(t, []).append((j, i))
    for t in ent:
        ent[t].sort(key=lambda x: kv(x[1], x[0]))

    rr = gunluk_getiri(Cf)
    parks, son_liste = {}, {}
    if "dayanıklılık 120g" in F:
        parks["dayanikli"], son_liste["dayanikli"] = sepet(rr, Cf, F["dayanıklılık 120g"], likit, start)
    else:
        out("UYARI: dayanıklılık hesaplanamadı, C1 atlanıyor.")
    parks["guclu"], son_liste["guclu"] = sepet(rr, Cf, F["güç 120g"], likit, start)
    idx = KT.endeks(close)
    bist = None
    if idx is not None:
        bist = np.array(idx.pct_change().to_numpy(dtype=float), dtype=float, copy=True)
        bist[~np.isfinite(bist)] = 0.0
        parks["bist"] = bist
    else:
        out("UYARI: BIST 100 alınamadı, D atlanıyor.")
    rng0 = np.random.default_rng(500)
    rpark = [sepet(rr, Cf, None, likit, start, rng=np.random.default_rng(1000 + s))[0] for s in range(ALT)]

    def olc(k, c, **kw):
        eq, pnl, pay, nre, bekle = sim(C, Cf, ent, kapali, start, k, c, **kw)
        e = eq[start:] / eq[start]
        m = KP.metrics(e, ds)
        m["calmar"] = m["cagr"] / abs(m["dd"]) if m["dd"] < 0 else np.nan
        m["y1"] = KG.cagr(e[:mid + 1], ds[:mid + 1])
        m["y2"] = KG.cagr(e[mid:], ds[mid:])
        m["enkotu"] = min(m["yearly"].values()) if m["yearly"] else np.nan
        m["n"] = len(pnl)
        m["pay"] = float(np.nanmean(pay[start:]) * 100)
        m["nre"] = nre
        m["bekle"] = bekle
        return m

    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse, Büyük Hareket sinyali {len(sig)}, "
        f"teyitli giriş {len(tabani)}.")
    out(f"Yarılar: Y1 {ds[0]:%d.%m.%Y} - {ds[mid]:%d.%m.%Y}, Y2 {ds[mid]:%d.%m.%Y} - {ds[-1]:%d.%m.%Y}.")
    out(f"Kapı kapalı gün oranı %{kapali[start:].mean() * 100:.0f}.")
    if idx is not None:
        ix = idx.to_numpy(dtype=float)[start:]
        mi = KP.metrics(ix / ix[0], ds)
        out(f"BIST 100 tek başına: yıllık {f1(mi['cagr'], 0)}, maks düşüş {f1(mi['dd'], 0)}.")
    for ad, kk in (("dayanikli", "C1 park dayanıklı"), ("guclu", "C2 park güçlü")):
        if ad in parks:
            e = np.cumprod(1 + parks[ad][start:])
            mi = KP.metrics(e, ds)
            out(f"{kk} sepeti tek başına (hep yatırımda): yıllık {f1(mi['cagr'], 0)}, maks düşüş {f1(mi['dd'], 0)}.")
    e = np.mean([np.cumprod(1 + r[start:]) for r in rpark], axis=0)
    mi = KP.metrics(e, ds)
    out(f"Rastgele 20 likit hisse sepeti tek başına (ort): yıllık {f1(mi['cagr'], 0)}, maks düşüş {f1(mi['dd'], 0)}.")

    var = [("TEMEL (teyit + Kapı D, nakit)", {}, None),
           ("A: kapı yok", {"kapi": "yok"}, None),
           ("B: kapı kapalıyken yarım", {"kapi": "yarim"}, None)]
    if "dayanikli" in parks:
        var.append(("C1: park dayanıklı 20", {"park": parks["dayanikli"]}, "park"))
    var.append(("C2: park güçlü 20", {"park": parks["guclu"]}, "park"))
    if bist is not None:
        var.append(("D: park BIST 100", {"park": bist}, None))
    var.append(("E: yeniden giriş", {"re": "kirilim"}, "re"))
    if "dayanikli" in parks:
        var.append(("C1 + E", {"park": parks["dayanikli"], "re": "kirilim"}, None))
        var.append(("A + C1", {"kapi": "yok", "park": parks["dayanikli"]}, None))

    out()
    out("=== Portföy: K=20 satırı detaylı; K10..K20%1,5 sütunları yıllık % ===")
    out(f"  {'':<32}{'K10':>6}{'K15':>6}{'K20':>6}{'K30':>6}{'K20%1,5':>8}{'maksDüş':>8}{'Calmar':>7}"
        f"{'Y1':>6}{'Y2':>6}{'enKötüYıl':>10}{'işlem':>6}{'kuyrukPayı%':>12}  karar")
    temel = None
    yillar = []
    bekleyen = None
    for ad, kw, ctrl in var:
        M = {a: olc(*a, **kw) for a in AYAR}
        m = M[ANA]
        yillar.append((ad, m["yearly"]))
        satir = (f"  {ad:<32}" + "".join(f"{f1(M[a]['cagr'], 0):>6}" for a in AYAR[:4])
                 + f"{f1(M[AYAR[4]]['cagr'], 0):>8}{f1(m['dd'], 0):>8}{m['calmar']:>7.2f}{f1(m['y1'], 0):>6}"
                 f"{f1(m['y2'], 0):>6}{f1(m['enkotu'], 0):>10}{m['n']:>6}{m['pay']:>12.0f}")
        if temel is None:
            temel = M
            out(satir + "  (kıyas)")
            continue
        if kw.get("re") == "kirilim" and "park" not in kw:
            bekleyen = m["bekle"]
        t0 = temel[ANA]
        gec = sum(M[a]["cagr"] > temel[a]["cagr"] for a in AYAR)
        ok = (gec >= 4 and m["dd"] >= t0["dd"] - 5 and m["enkotu"] > 0
              and m["y1"] >= t0["y1"] - 10 and m["y2"] >= t0["y2"] - 10)
        ek = ""
        if ctrl:
            R = {a: [] for a in AYAR}
            for s in range(ALT):
                for a in AYAR:
                    if ctrl == "park":
                        R[a].append(olc(*a, **{**kw, "park": rpark[s]})["calmar"])
                    else:
                        R[a].append(olc(*a, **{**kw, "re": "rastgele",
                                               "rng": np.random.default_rng(2000 + s)})["calmar"])
            say = [int((M[a]["calmar"] > np.array(R[a])).sum()) for a in AYAR]
            ok = ok and all(x >= ESIK for x in say)
            ne = "rastgele park sepetini" if ctrl == "park" else "rastgele günde yeniden girişi"
            ek = f"Calmar'da {ne} geçtiği: " + " ".join(f"{x}/{ALT}" for x in say) + "; "
        out(satir + ("  HİSSEDE İYİ" if ok else "  -"))
        reb = f"yeniden giriş {m['nre']}; " if kw.get("re") else ""
        out(f"  {'':<32}{ek}{reb}yıllığı temelden yüksek {gec}/5 ayar")

    out()
    out("=== Yıl yıl % (K=20) ===")
    ys = sorted({y for _, d in yillar for y in d})
    out(f"  {'':<32}" + "".join(f"{y:>7}" for y in ys))
    for ad, d in yillar:
        out(f"  {ad:<32}" + "".join(f"{f1(d.get(y, np.nan), 0):>7}" for y in ys))

    out()
    out(f"=== Bugün ({dates[-1]:%d.%m.%Y}) ===")
    out(f"Genişlik %{gen[-1] * 100:.0f} -> Kapı D {'KAPALI' if kapali[-1] else 'açık'}.")
    for ad, kk in (("dayanikli", "C1 park dayanıklı"), ("guclu", "C2 park güçlü")):
        if ad in son_liste:
            out(f"{kk} son liste (son yenileme sepetinden): " + ", ".join(kod[j] for j in son_liste[ad]))
    if bekleyen:
        out("E: yeniden giriş bekleyenler (eski zirvesini geçerse alınır):")
        for j, (ts, pk, _) in sorted(bekleyen.items(), key=lambda x: -x[1][0]):
            out(f"  {kod[j]:<8} çıkış {dates[ts]:%d.%m.%Y}, eski zirve {pk:.2f}, son kapanış {Cf[-1, j]:.2f}")
    else:
        out("E: şu an yeniden giriş bekleyen hisse yok.")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(close, volume)
    with open("kuyruk_hissede_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
