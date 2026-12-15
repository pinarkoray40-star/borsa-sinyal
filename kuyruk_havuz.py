"""
kuyruk_havuz.py - Genis sinyal havuzundan "iyi gidenleri" secme testi (ileri yurumeli / walk-forward).
Hicbir dosyayi degistirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kuyruk_havuz_rapor.txt).

Fikir: sart gevsetince cok sinyal geliyor (G3'te 4655 giris). Sorun, icinden iyileri onceden ayirabilmek.
Kuyruk gevset testindeki secim, tum donemin yarisiyla ogrenip diger yarida sinaniyordu ve havuz kucuktu.
Burada daha temiz sinav:
  Her 126 gunluk test blogu icin SADECE bloktan en az 260 gun once biten girislerle ogren (bakis sizintisi yok),
  blogun girislerini puanla, blogun en iyi %20'sini sec, gercek sonucla (1,5x'e ulasti mi, getiri) kiyasla.
  Puanlar: (1) RIDGE = giris gunu 15'e yakin ozelligin yuzdeligiyle dogrusal model (hedef: 1,5x'e ulasma),
           (2) ONSEL = sabit kural: islem hacmi yuksek + fiyat dusuk + guc 60g yuksek (ogrenme yok;
               not: bu uc ozellik daha once ayni veride bulundu, hafif bakis yanliligi var).
  Kiyas: ayni blokta rastgele %20 (20 cekilis).
Sonra puanlari portfoy onceligi olarak dener (K=20, Kapi D %40, ilk test blogunun basindan itibaren):
  sitedeki islem hacmi onceligi | RIDGE | ONSEL | rastgele oncelik (20 deneme).
SECIM IYI = (OOS) en iyi %20'nin 1,5x orani tumunden en az 5 puan yuksek, ortalama getirisi tumunden yuksek,
bloklarin en az 2/3'unde ayni yon; portfoyde Calmar islem hacmi onceliginden 4/5 ayarda iyi ve
rastgele onceligi 4/5 ayarda en az 18/20 gecmek.
"""
import warnings

import numpy as np

import buyuk as BY
import kuyruk_gelistir as KG
import kuyruk_gevset as GV
import kuyruk_saglamlik as KS
import kuyruk_teknik as KT
import kuyruk_teyit as KY

warnings.filterwarnings("ignore")

LINES = []
AYAR = KS.AYAR
ANA = KS.ANA
ALT = 20
BL = 126
GERI = 260
MINTRAIN = 400
f1 = KT.f1
HAVUZ = [
    ("TEMEL (sitedeki sartlar)", dict()),
    ("G1: %50 + kur 0,85 + yakin %85", dict(q=0.5, kur=0.85, yak=0.85)),
    ("G3: %60 + 10g + kur yok + %75 (en genis)", dict(q=0.4, n=10, kur=None, yak=0.75)),
]


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def egit(X, y, lam=50.0):
    Xc = X - 0.5
    A = Xc.T @ Xc + lam * np.eye(Xc.shape[1])
    return np.linalg.solve(A, Xc.T @ (y - y.mean()))


def run(close, volume):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    T, N = C.shape
    dates = close.index
    ob = GV.Onbellek(close, volume)
    feats_all = KG.ozellikler(close, volume)
    feats = {ad: K for ad, K in feats_all.items() if hasattr(K, "shape") and K.shape == (T, N)}
    key_hacim = feats["işlem hacmi (TL)"]
    m0 = ob.maske(**GV.TEMEL_P)
    ei, ej = BY.sinyaller(m0, BY.PARAM["cooldown"])
    sig0 = sorted(zip((int(i) for i in ei), (int(j) for j in ej)))
    start0 = sig0[0][0] + KG.DELAY

    ma50c = close.rolling(50, min_periods=40).mean()
    gen = (((close > ma50c) & ma50c.notna()).sum(axis=1) / ma50c.notna().sum(axis=1).replace(0, np.nan)).to_numpy()
    kapali = np.isfinite(gen) & (gen < 0.40)

    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse. Test blogu {BL} gun, ogrenme verisi bloktan "
        f"en az {GERI} gun once biten girisler (en az {MINTRAIN}).")

    for hv, p in HAVUZ:
        pp = dict(GV.TEMEL_P)
        pp.update(p)
        msk = ob.maske(**pp)
        a, b = BY.sinyaller(msk, BY.PARAM["cooldown"])
        sg = sorted(zip((int(i) for i in a), (int(j) for j in b)))
        ent = KY.girisler(C, sg, 0)
        res = GV.tek(Cf, ent)
        P = GV.yuzdelik(feats, ent)
        FN = [f for f in feats if f in P]
        keys = [(i, j) for t, i, j in ent if all((i, j) in P[f] for f in FN)]
        tmap = {(i, j): t for t, i, j in ent}
        X = np.array([[P[f][k] for f in FN] for k in keys])
        Tt = np.array([tmap[k] for k in keys])
        done = np.array([(k in res and res[k][3]) for k in keys])
        reach = np.array([float(res[k][1]) if k in res else 0.0 for k in keys])
        ret = np.array([res[k][2] if k in res else 0.0 for k in keys])
        out()
        out(f"################ Havuz: {hv}  (sinyal {len(sg)}, teyitli giris {len(ent)}, puanlanabilir {len(keys)}, "
            f"sonuclanan {int(done.sum())})")

        def onsel(Xs):
            try:
                ih, ifi, ig = FN.index("işlem hacmi (TL)"), FN.index("fiyat seviyesi"), FN.index("güç 60g")
            except ValueError:
                return np.zeros(len(Xs))
            return (Xs[:, ih] - Xs[:, ifi] + Xs[:, ig]) / 3.0

        sc_r = np.full(len(keys), np.nan)
        sc_o = np.full(len(keys), np.nan)
        blocks = []
        b0 = start0 + GERI
        first = None
        while b0 < T - 20:
            tr = done & (Tt <= b0 - GERI)
            if tr.sum() >= MINTRAIN:
                te = (Tt >= b0) & (Tt < b0 + BL)
                if te.any():
                    w = egit(X[tr], reach[tr])
                    sc_r[te] = (X[te] - 0.5) @ w
                    sc_o[te] = onsel(X[te])
                    blocks.append((b0, te & done))
                    if first is None:
                        first = b0
            b0 += BL
        if not blocks:
            out("  yeterli ogrenme verisi yok, atlandi")
            continue
        out(f"  Ilk test blogu {dates[blocks[0][0]]:%d.%m.%Y}, {len(blocks)} blok.")

        ozet = {}
        for ad, sc in (("RIDGE", sc_r), ("ONSEL", sc_o)):
            out()
            out(f"  --- {ad}: blok bazinda OOS (1,5x'e ulasan % / ort getiri %) ---")
            out(f"  {'blok baslangici':<16}{'n':>5}  {'tumu':>12}  {'en iyi %20':>14}  {'rastgele %20':>14}")
            tops, alls, rests = [], [], []
            iyi_o = iyi_r = nb = 0
            for bb, te in blocks:
                idx = np.flatnonzero(te)
                if len(idx) < 20:
                    continue
                k = max(5, int(0.2 * len(idx)))
                ordr = idx[np.argsort(-sc[idx])]
                top, rest = ordr[:k], ordr[k:]
                rng = np.random.default_rng(int(bb))
                rr = [(reach[rng.choice(idx, k, replace=False)].mean() * 100,
                       ret[rng.choice(idx, k, replace=False)].mean()) for _ in range(ALT)]
                rra, rro = np.mean([x[0] for x in rr]), np.mean([x[1] for x in rr])
                out(f"  {dates[bb]:%d.%m.%Y}      {len(idx):>5}  {reach[idx].mean() * 100:>5.0f}/{ret[idx].mean():>+5.0f}"
                    f"  {reach[top].mean() * 100:>7.0f}/{ret[top].mean():>+5.0f}  {rra:>7.0f}/{rro:>+5.0f}")
                tops.append(top)
                rests.append(rest)
                alls.append(idx)
                nb += 1
                iyi_o += ret[top].mean() > ret[idx].mean()
                iyi_r += reach[top].mean() > reach[idx].mean()
            if not tops:
                continue
            ti, ri, ai = np.concatenate(tops), np.concatenate(rests), np.concatenate(alls)
            fr = reach[ti].mean() * 100 - reach[ai].mean() * 100
            fo = ret[ti].mean() - ret[ai].mean()
            out(f"  TOPLAM OOS: tumu n {len(ai)} 1,5x %{reach[ai].mean() * 100:.0f} ort {ret[ai].mean():+.0f} "
                f"med {np.median(ret[ai]):+.0f} | en iyi %20 n {len(ti)} 1,5x %{reach[ti].mean() * 100:.0f} "
                f"ort {ret[ti].mean():+.0f} med {np.median(ret[ti]):+.0f} | kalan n {len(ri)} 1,5x "
                f"%{reach[ri].mean() * 100:.0f} ort {ret[ri].mean():+.0f}")
            ok = fr >= 5 and fo > 0 and iyi_o >= 2 * nb / 3 and iyi_r >= 2 * nb / 3
            out(f"  fark (en iyi %20 - tumu): 1,5x {fr:+.1f} puan, ort getiri {fo:+.1f}; ayni yonde blok "
                f"{iyi_o}/{nb} (getiri), {iyi_r}/{nb} (1,5x oran)  " + ("SECIM IYI (OOS)" if ok else "-"))
            ozet[ad] = ok

        # portfoy onceligi (OOS donemi)
        s0 = first
        ds_o = dates[s0:]
        mid_o = len(ds_o) // 2
        W = {(i, j): (0.0 if kapali[t] else 1.0) for t, i, j in ent}
        kr = np.full((T, N), np.nan)
        ko = np.full((T, N), np.nan)
        for x, (i, j) in enumerate(keys):
            if np.isfinite(sc_r[x]):
                kr[i, j] = sc_r[x]
                ko[i, j] = sc_o[x]
        out()
        out(f"  --- Portfoy onceligi, OOS donemi ({ds_o[0]:%d.%m.%Y} - {ds_o[-1]:%d.%m.%Y}), Kapi D %40 ---")
        out(GV.BASLIK)
        Mh = GV.degerlendir(C, Cf, ent, W, key_hacim, s0, ds_o, mid_o)
        out(GV.satir("oncelik: islem hacmi (sitedeki)", Mh) + "  (kiyas)")
        Mr = GV.degerlendir(C, Cf, ent, W, kr, s0, ds_o, mid_o)
        Mo = GV.degerlendir(C, Cf, ent, W, ko, s0, ds_o, mid_o)
        Rr = {a: [] for a in AYAR}
        for s in range(ALT):
            kk = np.random.default_rng(1200 + s).random((T, N))
            for a in AYAR:
                Rr[a].append(KS.olc(C, Cf, ent, W, kk, s0, ds_o, mid_o, a[0], a[1]))
        for ad, M in (("oncelik: RIDGE puani (ileri yurumeli)", Mr), ("oncelik: ONSEL kural", Mo)):
            say = [int((M[a]["calmar"] > np.array([x["calmar"] for x in Rr[a]])).sum()) for a in AYAR]
            gec = sum(M[a]["calmar"] > Mh[a]["calmar"] for a in AYAR)
            ok = gec >= 4 and sum(x >= 18 for x in say) >= 4
            out(GV.satir(ad, M) + ("  ONCELIK IYI" if ok else "  -"))
            out(f"  {'':<36}islem hacminden iyi Calmar {gec}/5; rastgele onceligi gecti "
                + " ".join(f"{x}/{ALT}" for x in say))
        out(GV.ort_satir("oncelik: rastgele (20 ort)", Rr))

    out()
    out("Not: hisse listesi bugunun listesi (hayatta kalma yanliligi); ONSEL kurali ayni veride bulundu (hafif bakis "
        "yanliligi); RIDGE tamamen ileri yurumeli. Sonuclar tek basina kanit degil, canli karne ile sinanmali.")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(close, volume)
    with open("kuyruk_havuz_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
