"""
kuyruk_saglamlik.py - Teyitli Kuyruk 2'yi "daha sağlam" yapma testi: piyasa kapısı + oynaklığa göre pozisyon büyüklüğü.
Hiçbir dosyayı değiştirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kuyruk_saglamlik_rapor.txt).

Temel (sitedeki kural): Büyük Hareket sinyali, ertesi gün kapanışı sinyal kapanışının altında değilse (teyit %0)
o gün kapanıştan giriş, K=20, işlem hacmi yüksek önce, izleyen stop %25, 252 gün, 1,5x'te ek alım, maliyet %0,8.

Denenenler:
  Kapı A : BIST 100 kendi 200 günlük ortalamasının altındaysa YENİ alım yok
  Kapı B : BIST 100 200 günlük ortalamanın altındaysa yeni alım YARIM pozisyon
  Kapı C : BIST 100 50 günlük ortalamanın altındaysa yeni alım yok
  Kapı D : piyasa genişliği (50g ortalamasının üstündeki hisse oranı) %40'ın altındaysa yeni alım yok
  Oynaklık: pozisyon = (portföy / K) x (sinyallerin Y1 medyan oynaklığı / hissenin 60g oynaklığı), 0,5-1,5 arası
  Oynaklık + Kapı A
"Sağlam" ölçüsü: Calmar = yıllık getiri / |maks düşüş| (getiri başına düşüş). Ayrıca kırmızı kapanan işlem oranı
ve en kötü yıl.
Sınav: kapılar AYNI SAYIDA girişi rastgele günlerde eleyen (ya da yarıya indiren) 20 denemeye, oynaklık ise
aynı ağırlıkları rastgele dağıtan 20 denemeye karşı. DAHA SAĞLAM = K=20'de maks düşüş en az 3 puan iyi,
Calmar en az 4/5 ayarda temelden iyi, Calmar'da rastgele denemelerin en az 18/20'sini geçmek, Y1 ve Y2
yıllığı temelden en fazla 15 puan düşük.
"""
import warnings

import numpy as np
import pandas as pd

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
f1 = KT.f1


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def sim(C, Cf, byday, start, K, cost, sl=0.25, hold=252, pyr=1.5):
    """byday: t -> [(j, w)] öncelik sırasıyla. Pozisyon = portföy / K x w."""
    T = C.shape[0]
    half = cost / 200.0
    cash, pos, pnl = 1.0, {}, []
    eq = np.full(T, np.nan)
    for t in range(start, T):
        for j in list(pos.keys()):
            q = pos[j]
            p = Cf[t, j]
            if np.isfinite(p) and p > q["pk"]:
                q["pk"] = p
            if (np.isfinite(p) and p <= q["pk"] * (1 - sl)) or (t - q["t"] >= hold):
                pr = q["sh"] * p * (1 - half)
                cash += pr
                pnl.append(pr / q["inv"] - 1)
                del pos[j]
                continue
            if not q["ek"] and np.isfinite(p) and p >= q["e"] * pyr:
                V = cash + sum(v["sh"] * Cf[t, jj] for jj, v in pos.items())
                size = min(V / K * q["w"], cash)
                if size > V / K * q["w"] * 0.5:
                    cash -= size
                    q["sh"] += size * (1 - half) / p
                    q["inv"] += size
                q["ek"] = True
        lst = byday.get(t)
        if lst:
            V = cash + sum(v["sh"] * Cf[t, j] for j, v in pos.items())
            for j, w in lst:
                if j in pos or len(pos) >= K or cash <= 1e-9 or w <= 0:
                    continue
                p = C[t, j]
                if not np.isfinite(p) or p <= 0:
                    continue
                size = min(V / K * w, cash)
                cash -= size
                pos[j] = {"sh": size * (1 - half) / p, "pk": p, "e": p, "t": t, "ek": False, "inv": size, "w": w}
        eq[t] = cash + sum(v["sh"] * Cf[t, j] for j, v in pos.items())
    return eq, np.array(pnl)


def build(ent, W, key):
    """ent: [(t, i, j)], W: dict (i, j) -> ağırlık."""
    d = {}
    for t, i, j in ent:
        d.setdefault(t, []).append((j, i))
    for t in d:
        d[t].sort(key=lambda x: -key[x[1], x[0]] if np.isfinite(key[x[1], x[0]]) else 9.0)
        d[t] = [(j, W.get((i, j), 1.0)) for j, i in d[t]]
    return d


def olc(C, Cf, ent, W, key, start, ds, mid, k, c):
    eq, pnl = sim(C, Cf, build(ent, W, key), start, k, c)
    e = eq[start:] / eq[start]
    m = KP.metrics(e, ds)
    m["calmar"] = m["cagr"] / abs(m["dd"]) if m["dd"] < 0 else np.nan
    m["y1"] = KG.cagr(e[:mid + 1], ds[:mid + 1])
    m["y2"] = KG.cagr(e[mid:], ds[mid:])
    m["kirmizi"] = float((pnl < 0).mean() * 100) if len(pnl) else np.nan
    m["enkotu"] = min(m["yearly"].values()) if m["yearly"] else np.nan
    return m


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
    sinir = start + mid

    # piyasa durumu
    idx = KT.endeks(close)
    ma50c = close.rolling(50, min_periods=40).mean()
    gen = (((close > ma50c) & ma50c.notna()).sum(axis=1) / ma50c.notna().sum(axis=1).replace(0, np.nan)).to_numpy()
    if idx is not None:
        xi = idx.to_numpy(dtype=float)
        m200 = idx.rolling(200, min_periods=150).mean().to_numpy()
        m50 = idx.rolling(50, min_periods=40).mean().to_numpy()
        alt200 = np.isfinite(m200) & (xi < m200)
        alt50 = np.isfinite(m50) & (xi < m50)
    else:
        alt200 = alt50 = None
    zayif_gen = np.isfinite(gen) & (gen < 0.40)

    # oynaklık ağırlığı (eşik Y1 sinyallerinden)
    vol = close.pct_change(fill_method=None).rolling(60, min_periods=40).std().to_numpy()
    sv = np.array([vol[i, j] for i, j in sig])
    y1 = np.array([i < sinir for i, _ in sig])
    medv = np.nanmedian(sv[y1 & np.isfinite(sv)])
    WV = {}
    for (i, j), v in zip(sig, sv):
        WV[(i, j)] = float(np.clip(medv / v, 0.5, 1.5)) if np.isfinite(v) and v > 0 else 1.0

    tabani = KY.girisler(C, sig, 0)
    teyitsiz = KY.girisler(C, sig, None)

    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse, Büyük Hareket sinyali {len(sig)}, "
        f"teyitli giriş {len(tabani)}.")
    out(f"Yarılar: Y1 {ds[0]:%d.%m.%Y} - {ds[mid]:%d.%m.%Y}, Y2 {ds[mid]:%d.%m.%Y} - {ds[-1]:%d.%m.%Y}.")
    if idx is None:
        out("UYARI: BIST 100 alınamadı, A/B/C kapıları atlandı.")
    else:
        g = start
        out(f"Test süresince BIST 100 200g ortalamanın altında: günlerin %{alt200[g:].mean() * 100:.0f}'i; "
            f"50g altında %{alt50[g:].mean() * 100:.0f}; genişlik <%40: %{zayif_gen[g:].mean() * 100:.0f}.")

    def kapili(ent, kapi, carpan):
        W = {}
        for t, i, j in ent:
            W[(i, j)] = carpan if kapi[t] else 1.0
        return W

    var = [("Kuyruk 2 teyitsiz (eski)", teyitsiz, {}, None),
           ("Kuyruk 2 teyitli (şimdiki) = TEMEL", tabani, {}, None)]
    if alt200 is not None:
        var.append(("Kapı A: X100<MA200 alım yok", tabani, kapili(tabani, alt200, 0.0), "kapi0"))
        var.append(("Kapı B: X100<MA200 yarım", tabani, kapili(tabani, alt200, 0.5), "kapi5"))
        var.append(("Kapı C: X100<MA50 alım yok", tabani, kapili(tabani, alt50, 0.0), "kapi0"))
    var.append(("Kapı D: genişlik<%40 alım yok", tabani, kapili(tabani, zayif_gen, 0.0), "kapi0"))
    var.append(("Oynaklığa göre büyüklük", tabani, {(i, j): WV[(i, j)] for _, i, j in tabani}, "vol"))
    if alt200 is not None:
        wa = kapili(tabani, alt200, 0.0)
        var.append(("Oynaklık + Kapı A", tabani,
                    {(i, j): WV[(i, j)] * wa[(i, j)] for _, i, j in tabani}, "vol+kapi"))

    out()
    out("=== Portföy: K=20 satırı detaylı; K10..K20%1,5 sütunları yıllık % ===")
    out(f"  {'':<36}{'K10':>6}{'K15':>6}{'K20':>6}{'K30':>6}{'K20%1,5':>8}{'maksDüş':>8}{'Calmar':>7}"
        f"{'Y1':>6}{'Y2':>6}{'kırmızı%':>9}{'enKötüYıl':>10}  karar")
    temel = None
    yillar = []
    for ad, ent, W, tur in var:
        M = {a: olc(C, Cf, ent, W, key, start, ds, mid, *a) for a in AYAR}
        m = M[ANA]
        yillar.append((ad, m["yearly"]))
        satir = (f"  {ad:<36}" + "".join(f"{f1(M[a]['cagr'], 0):>6}" for a in AYAR[:4])
                 + f"{f1(M[AYAR[4]]['cagr'], 0):>8}{f1(m['dd'], 0):>8}{m['calmar']:>7.2f}{f1(m['y1'], 0):>6}"
                 f"{f1(m['y2'], 0):>6}{m['kirmizi']:>9.1f}{f1(m['enkotu'], 0):>10}")
        if tur is None:
            if "TEMEL" in ad:
                temel = M
            out(satir + ("  (kıyas)" if "TEMEL" in ad else "  (bilgi)"))
            continue
        # rastgele kontrol
        if tur == "vol+kapi":
            n_etki = sum(1 for t, i, j in ent if alt200[t])
        else:
            n_etki = sum(1 for _, i, j in ent if W.get((i, j), 1.0) != 1.0)
        if n_etki == 0:
            out(satir + "  -")
            out(f"  {'':<36}bu dönemde hiç etkilenen giriş yok")
            continue
        R = {a: [] for a in AYAR}
        for s in range(ALT):
            rng = np.random.default_rng(200 + s)
            if tur == "vol":
                vals = [W[(i, j)] for _, i, j in ent]
                rng.shuffle(vals)
                W2 = {(i, j): v for (_, i, j), v in zip(ent, vals)}
            elif tur == "vol+kapi":
                vals = [WV[(i, j)] for _, i, j in ent]
                rng.shuffle(vals)
                sec = set(rng.choice(len(ent), n_etki, replace=False).tolist())
                W2 = {(i, j): (0.0 if x in sec else v) for x, ((_, i, j), v) in enumerate(zip(ent, vals))}
            else:
                cv = 0.0 if tur == "kapi0" else 0.5
                sec = set(rng.choice(len(ent), n_etki, replace=False).tolist())
                W2 = {(i, j): (cv if x in sec else 1.0) for x, (_, i, j) in enumerate(ent)}
            for a in AYAR:
                R[a].append(olc(C, Cf, ent, W2, key, start, ds, mid, *a)["calmar"])
        say = [int((M[a]["calmar"] > np.array(R[a])).sum()) for a in AYAR]
        gec = sum(M[a]["calmar"] > temel[a]["calmar"] for a in AYAR)
        t0 = temel[ANA]
        ok = (m["dd"] >= t0["dd"] + 3 and gec >= 4 and all(x >= ESIK for x in say)
              and m["y1"] >= t0["y1"] - 15 and m["y2"] >= t0["y2"] - 15)
        out(satir + ("  DAHA SAĞLAM" if ok else "  -"))
        out(f"  {'':<36}etkilenen giriş {n_etki}; Calmar'da rastgeleyi geçtiği: "
            + " ".join(f"{x}/{ALT}" for x in say) + f"; temelden iyi Calmar {gec}/5 ayar")

    out()
    out("=== Yıl yıl % (K=20) ===")
    ys = sorted({y for _, d in yillar for y in d})
    out(f"  {'':<36}" + "".join(f"{y:>7}" for y in ys))
    for ad, d in yillar:
        out(f"  {ad:<36}" + "".join(f"{f1(d.get(y, np.nan), 0):>7}" for y in ys))

    out()
    out("=== Bugünkü piyasa durumu (son kapanış) ===")
    if idx is not None:
        out(f"  BIST 100 {xi[-1]:.0f}, 200g ort {m200[-1]:.0f} ({'ALTINDA' if alt200[-1] else 'üstünde'}), "
            f"50g ort {m50[-1]:.0f} ({'ALTINDA' if alt50[-1] else 'üstünde'})")
    out(f"  Genişlik: hisselerin %{gen[-1] * 100:.0f}'i 50g ortalamasının üstünde "
        f"({'ZAYIF' if zayif_gen[-1] else 'normal'})")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(close, volume)
    with open("kuyruk_saglamlik_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
