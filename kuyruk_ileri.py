"""
kuyruk_ileri.py - Kapı D'li Kuyruk 2'yi bir adım ileri taşıma testi.
Hiçbir dosyayı değiştirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kuyruk_ileri_rapor.txt).

TEMEL (sitedeki kural): Büyük Hareket, teyit %0, Kapı D (genişlik < %40 -> yeni alım yok), K=20, işlem hacmi
önce, izleyen stop %25, 252 gün, 1,5x'te ek alım, maliyet %0,8.

Kapı D sadece YENİ alımı durduruyor; eldekiler kötü piyasada aynen taşınıyor ve kapı açılınca kaçan sinyaller
bir daha alınmıyor. Denenenler:
  S15 : kapı kapalıyken eldekilerin izleyen stopu %25 yerine %15
  S20 : kapı kapalıyken izleyen stop %20
  ZS  : kapı kapalıyken zarardaki pozisyon (fiyat < giriş) kapanıştan satılır
  G10 : kapı AÇILDIĞI gün son 10 günün teyitli sinyallerinden alınmamış ve fiyatı hâlâ sinyal kapanışının
        üstünde olanlar alınır (işlem hacmi sırasıyla, yer varsa)
  G20 : aynı, son 20 gün
  S20 + G20

Sınav: yeni kural, genişlik kapısının (kapalı/açık gün dizisi) ZAMANDA RASTGELE KAYDIRILMIŞ hâliyle 20 kez
çalıştırılır (alım kapısı gerçek kalır, sadece yeni kuralın tetiklendiği günler rastgele olur). Kural gerçekten
piyasa durumundan faydalanıyorsa gerçek kapıyla kaydırılmışlardan iyi olmalı.
İLERİ = Calmar en az 4/5 ayarda temelden iyi, her ayarda kaydırılmışların en az 18/20'sini geçmek,
K20 maks düşüş temelden en fazla 1 puan kötü, Y1 ve Y2 yıllığı temelden en fazla 15 puan düşük.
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
f1 = KT.f1


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def sim(C, Cf, byday, pool, start, K, cost, kural=None, mod=None, prm=None, sl=0.25, hold=252, pyr=1.5):
    """byday: t -> [(j, i)] (kapıdan geçen teyitli girişler, öncelik sırasıyla).
    pool: t -> [(j, i)] tüm teyitli girişler (G kuralı için). kural: bool dizi (kuralın tetiklendiği günler)."""
    T = C.shape[0]
    half = cost / 200.0
    cash, pos, pnl = 1.0, {}, []
    alinan = set()
    eq = np.full(T, np.nan)
    for t in range(start, T):
        aktif = kural is not None and kural[t]
        sl_t = prm if (aktif and mod == "S") else sl
        for j in list(pos.keys()):
            q = pos[j]
            p = Cf[t, j]
            if np.isfinite(p) and p > q["pk"]:
                q["pk"] = p
            cik = (np.isfinite(p) and p <= q["pk"] * (1 - sl_t)) or (t - q["t"] >= hold)
            if not cik and aktif and mod == "Z" and np.isfinite(p) and p < q["e"]:
                cik = True
            if cik:
                pr = q["sh"] * p * (1 - half)
                cash += pr
                pnl.append(pr / q["inv"] - 1)
                del pos[j]
                continue
            if not q["ek"] and np.isfinite(p) and p >= q["e"] * pyr:
                V = cash + sum(v["sh"] * Cf[t, jj] for jj, v in pos.items())
                size = min(V / K, cash)
                if size > V / K * 0.5:
                    cash -= size
                    q["sh"] += size * (1 - half) / p
                    q["inv"] += size
                q["ek"] = True
        lst = list(byday.get(t, []))
        if mod == "G" and kural is not None and t > start and kural[t - 1] and not kural[t]:
            ek = []
            for tt in range(max(start, t - prm), t):
                for j, i in pool.get(tt, []):
                    if (i, j) in alinan or not np.isfinite(C[t, j]) or C[t, j] < C[i, j]:
                        continue
                    ek.append((j, i))
            lst = lst + ek
        if lst:
            V = cash + sum(v["sh"] * Cf[t, j] for j, v in pos.items())
            for j, i in lst:
                if j in pos or len(pos) >= K or cash <= 1e-9:
                    continue
                p = C[t, j]
                if not np.isfinite(p) or p <= 0:
                    continue
                size = min(V / K, cash)
                cash -= size
                alinan.add((i, j))
                pos[j] = {"sh": size * (1 - half) / p, "pk": p, "e": p, "t": t, "ek": False, "inv": size}
        eq[t] = cash + sum(v["sh"] * Cf[t, j] for j, v in pos.items())
    return eq, np.array(pnl)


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
    kapali = np.isfinite(gen) & (gen < GEN_ESIK)

    tabani = KY.girisler(C, sig, 0)

    def kv(i, j):
        v = key[i, j]
        return -v if np.isfinite(v) else 9e99

    pool, byday = {}, {}
    for t, i, j in tabani:
        pool.setdefault(t, []).append((j, i))
        if not kapali[t]:
            byday.setdefault(t, []).append((j, i))
    for d in (pool, byday):
        for t in d:
            d[t].sort(key=lambda x: kv(x[1], x[0]))

    def olc(k, c, kural=None, mod=None, prm=None):
        eq, pnl = sim(C, Cf, byday, pool, start, k, c, kural, mod, prm)
        e = eq[start:] / eq[start]
        m = KP.metrics(e, ds)
        m["calmar"] = m["cagr"] / abs(m["dd"]) if m["dd"] < 0 else np.nan
        m["y1"] = KG.cagr(e[:mid + 1], ds[:mid + 1])
        m["y2"] = KG.cagr(e[mid:], ds[mid:])
        m["kirmizi"] = float((pnl < 0).mean() * 100) if len(pnl) else np.nan
        m["enkotu"] = min(m["yearly"].values()) if m["yearly"] else np.nan
        m["n"] = len(pnl)
        return m

    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse, Büyük Hareket sinyali {len(sig)}, "
        f"teyitli giriş {len(tabani)}, kapıdan geçen {sum(len(v) for v in byday.values())}.")
    out(f"Yarılar: Y1 {ds[0]:%d.%m.%Y} - {ds[mid]:%d.%m.%Y}, Y2 {ds[mid]:%d.%m.%Y} - {ds[-1]:%d.%m.%Y}.")
    acilis = int(sum(1 for t in range(start + 1, T) if kapali[t - 1] and not kapali[t]))
    out(f"Kapı kapalı gün oranı %{kapali[start:].mean() * 100:.0f}; kapının açıldığı gün sayısı {acilis}.")

    var = [("TEMEL (teyit + Kapı D)", None, None, None),
           ("S15: kapalıyken stop %15", "S", 0.15, None),
           ("S20: kapalıyken stop %20", "S", 0.20, None),
           ("ZS: kapalıyken zarardakini sat", "Z", None, None),
           ("G10: açılınca son 10g sinyal al", "G", 10, None),
           ("G20: açılınca son 20g sinyal al", "G", 20, None),
           ("S20 + G20", "SG", (0.20, 20), None)]

    def calis(k, c, mod, prm, kural):
        if mod == "SG":
            # iki kural birlikte: stop sıkılaştırma + açılışta geri alım
            return olc_sg(k, c, prm, kural)
        return olc(k, c, kural, mod, prm)

    def olc_sg(k, c, prm, kural):
        s_sl, g_n = prm
        eq, pnl = sim_sg(C, Cf, byday, pool, start, k, c, kural, s_sl, g_n)
        e = eq[start:] / eq[start]
        m = KP.metrics(e, ds)
        m["calmar"] = m["cagr"] / abs(m["dd"]) if m["dd"] < 0 else np.nan
        m["y1"] = KG.cagr(e[:mid + 1], ds[:mid + 1])
        m["y2"] = KG.cagr(e[mid:], ds[mid:])
        m["kirmizi"] = float((pnl < 0).mean() * 100) if len(pnl) else np.nan
        m["enkotu"] = min(m["yearly"].values()) if m["yearly"] else np.nan
        m["n"] = len(pnl)
        return m

    out()
    out("=== Portföy: K=20 satırı detaylı; K10..K20%1,5 sütunları yıllık % ===")
    out(f"  {'':<34}{'K10':>6}{'K15':>6}{'K20':>6}{'K30':>6}{'K20%1,5':>8}{'maksDüş':>8}{'Calmar':>7}"
        f"{'Y1':>6}{'Y2':>6}{'kırmızı%':>9}{'enKötüYıl':>10}{'işlem':>6}  karar")
    temel = None
    yillar = []
    rng0 = np.random.default_rng(300)
    kaydir = [int(x) for x in rng0.integers(60, T - 60, ALT)]
    for ad, mod, prm, _ in var:
        M = {a: calis(*a, mod, prm, kapali if mod else None) for a in AYAR}
        m = M[ANA]
        yillar.append((ad, m["yearly"]))
        satir = (f"  {ad:<34}" + "".join(f"{f1(M[a]['cagr'], 0):>6}" for a in AYAR[:4])
                 + f"{f1(M[AYAR[4]]['cagr'], 0):>8}{f1(m['dd'], 0):>8}{m['calmar']:>7.2f}{f1(m['y1'], 0):>6}"
                 f"{f1(m['y2'], 0):>6}{m['kirmizi']:>9.1f}{f1(m['enkotu'], 0):>10}{m['n']:>6}")
        if mod is None:
            temel = M
            out(satir + "  (kıyas)")
            continue
        R = {a: [] for a in AYAR}
        for s in kaydir:
            kk = np.roll(kapali, s)
            for a in AYAR:
                R[a].append(calis(*a, mod, prm, kk)["calmar"])
        say = [int((M[a]["calmar"] > np.array(R[a])).sum()) for a in AYAR]
        gec = sum(M[a]["calmar"] > temel[a]["calmar"] for a in AYAR)
        t0 = temel[ANA]
        ok = (gec >= 4 and all(x >= ESIK for x in say) and m["dd"] >= t0["dd"] - 1
              and m["y1"] >= t0["y1"] - 15 and m["y2"] >= t0["y2"] - 15)
        out(satir + ("  İLERİ" if ok else "  -"))
        out(f"  {'':<34}Calmar'da kaydırılmış kapıyı geçtiği: " + " ".join(f"{x}/{ALT}" for x in say)
            + f"; temelden iyi Calmar {gec}/5 ayar")

    out()
    out("=== Yıl yıl % (K=20) ===")
    ys = sorted({y for _, d in yillar for y in d})
    out(f"  {'':<34}" + "".join(f"{y:>7}" for y in ys))
    for ad, d in yillar:
        out(f"  {ad:<34}" + "".join(f"{f1(d.get(y, np.nan), 0):>7}" for y in ys))

    out()
    out(f"Bugün genişlik %{gen[-1] * 100:.0f} -> kapı {'KAPALI' if kapali[-1] else 'açık'}.")
    son = [t for t in range(start + 1, T) if kapali[t - 1] and not kapali[t]][-5:]
    out("Son kapı açılış günleri: " + (", ".join(f"{dates[t]:%d.%m.%Y}" for t in son) if son else "-"))


def sim_sg(C, Cf, byday, pool, start, K, cost, kural, s_sl, g_n, sl=0.25, hold=252, pyr=1.5):
    """S20 + G20 birlikte: kural günlerinde stop s_sl, kural bittiği gün son g_n günün sinyallerini al."""
    T = C.shape[0]
    half = cost / 200.0
    cash, pos, pnl = 1.0, {}, []
    alinan = set()
    eq = np.full(T, np.nan)
    for t in range(start, T):
        sl_t = s_sl if kural[t] else sl
        for j in list(pos.keys()):
            q = pos[j]
            p = Cf[t, j]
            if np.isfinite(p) and p > q["pk"]:
                q["pk"] = p
            if (np.isfinite(p) and p <= q["pk"] * (1 - sl_t)) or (t - q["t"] >= hold):
                pr = q["sh"] * p * (1 - half)
                cash += pr
                pnl.append(pr / q["inv"] - 1)
                del pos[j]
                continue
            if not q["ek"] and np.isfinite(p) and p >= q["e"] * pyr:
                V = cash + sum(v["sh"] * Cf[t, jj] for jj, v in pos.items())
                size = min(V / K, cash)
                if size > V / K * 0.5:
                    cash -= size
                    q["sh"] += size * (1 - half) / p
                    q["inv"] += size
                q["ek"] = True
        lst = list(byday.get(t, []))
        if t > start and kural[t - 1] and not kural[t]:
            ek = []
            for tt in range(max(start, t - g_n), t):
                for j, i in pool.get(tt, []):
                    if (i, j) in alinan or not np.isfinite(C[t, j]) or C[t, j] < C[i, j]:
                        continue
                    ek.append((j, i))
            lst = lst + ek
        if lst:
            V = cash + sum(v["sh"] * Cf[t, j] for j, v in pos.items())
            for j, i in lst:
                if j in pos or len(pos) >= K or cash <= 1e-9:
                    continue
                p = C[t, j]
                if not np.isfinite(p) or p <= 0:
                    continue
                size = min(V / K, cash)
                cash -= size
                alinan.add((i, j))
                pos[j] = {"sh": size * (1 - half) / p, "pk": p, "e": p, "t": t, "ek": False, "inv": size}
        eq[t] = cash + sum(v["sh"] * Cf[t, j] for j, v in pos.items())
    return eq, np.array(pnl)


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(close, volume)
    with open("kuyruk_ileri_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
