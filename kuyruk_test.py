"""
kuyruk_test.py - "Çok sayıda küçük kayıp, birkaç dev kazanç" (kuyruk) mantığı çalışıyor mu? testi.
Hiçbir dosyayı değiştirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kuyruk_rapor.txt).

Soru: Büyük Hareket sinyali (buyuk.py, hacim kuruyan hareketli hisse 20 günlük zirveyi kırınca) ile girip
izleyen stopla çıkarsak, ortalama işlem getirisi artıyor mu? Ortalamayı birkaç dev kazanç mı çekiyor?
Her işlem eşit büyüklükte sayılır, giriş = sinyal günü kapanışı, çıkış = izleyen stop (girişten sonraki en yüksek
kapanıştan %sl düşüş) ya da azami tutma süresi dolunca. Tek işlemde %0,8 maliyet düşülür.
Kıyas: AYNI günlerde, AYNI sayıda ama likit hisseler arasından RASTGELE seçilen hisse (20 çekiliş) aynı çıkış
kuralıyla. Sinyal gerçekten hisse seçmede işe yarıyor mu, yoksa sadece çıkış kuralı mı kazandırıyor, ayrışır.
Sadece tam süresi (azami tutma günü) geçmiş işlemler sayılır (yarım kalan yok).
Çıktı: işlem sayısı, ortalama / medyan getiri, kazanan %, ortalama kazanç ve kayıp, +%100 ve üstü işlem oranı,
en iyi işlem, kârın yüzde kaçı en iyi %5 işlemden geliyor, rastgele çekilişlerden kaçı sinyali geçiyor,
iki yarı dönem ayrı. En sonda en iyi 15 sinyal işlemi.
"""
import numpy as np
import pandas as pd

import buyuk as BY

LINES = []
PERIOD = "5y"
COST = 0.8
STOPS = (10, 15, 25, 35)
HOLDS = (84, 252)
DRAWS = 20
SEED = 7


def out(s=""):
    print(s)
    LINES.append(s)


def tstat(x):
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    if len(x) < 3 or x.std(ddof=1) == 0:
        return float("nan")
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x))))


def fmt(x, nd=1, sign=True):
    if x is None or not np.isfinite(x):
        return "  -  "
    return f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"


def islem(C, ei, ej, sl, hold):
    """Her girişi izleyen stopla yürütür. Dönüş: (net getiri %, giriş günü, hisse sütunu) dizileri."""
    T = C.shape[0]
    res, ii, jj = [], [], []
    for i, j in zip(ei, ej):
        if i + hold >= T:
            continue
        base = C[i, j]
        if not np.isfinite(base) or base <= 0:
            continue
        path = (C[i + 1:i + 1 + hold, j] / base - 1) * 100
        durum, k, ret, peak = BY.takip(path, sl, hold)
        if ret is None:
            continue
        res.append(ret - COST)
        ii.append(i)
        jj.append(j)
    return np.array(res), np.array(ii), np.array(jj)


def ozet(r):
    n = len(r)
    if n == 0:
        return None
    pos, neg = r[r > 0], r[r <= 0]
    gross = pos.sum()
    k = max(1, int(round(n * 0.05)))
    top = np.sort(r)[::-1][:k].sum()
    return dict(
        n=n, ort=float(r.mean()), med=float(np.median(r)), win=100 * float((r > 0).mean()),
        kaz=float(pos.mean()) if len(pos) else float("nan"),
        kay=float(neg.mean()) if len(neg) else float("nan"),
        x100=100 * float((r >= 100).mean()), en=float(r.max()),
        top5=100 * float(top / gross) if gross > 0 else float("nan"), t=tstat(r))


def satir(ad, o):
    if o is None:
        return f"  {ad:<10} (işlem yok)"
    return (f"  {ad:<10}{o['n']:>6}{fmt(o['ort'])+'':>8}{fmt(o['med']):>8}{fmt(o['win'], 0, False):>6}"
            f"{fmt(o['kaz']):>8}{fmt(o['kay']):>8}{fmt(o['x100'], 1, False):>6}{fmt(o['en'], 0):>7}"
            f"{fmt(o['top5'], 0, False):>6}{fmt(o['t']):>7}")


BASLIK = (f"  {'':<10}{'işlem':>6}{'ort%':>8}{'med%':>8}{'kaz%':>6}{'ortKz':>8}{'ortKy':>8}"
          f"{'>=100':>6}{'en iyi':>7}{'top5':>6}{'t':>7}")


def run(close, volume):
    C = close.to_numpy(dtype=float)
    L = BY.likit_maske(close, volume)
    mask = BY.ozellikler(close, volume)
    ei, ej = BY.sinyaller(mask, BY.PARAM["cooldown"])
    ei, ej = np.array(ei), np.array(ej)
    T, N = C.shape
    out(f"Veri: {close.index[0]:%d.%m.%Y} - {close.index[-1]:%d.%m.%Y}, {N} hisse, {T} gün. "
        f"Büyük Hareket sinyali: {len(ei)} (tam süresi geçenler aşağıda).")
    out(f"Maliyet {COST} puan/işlem. ort%/med% = işlem başına net getiri. kaz% = kazanan işlem oranı. "
        f"ortKz/ortKy = kazananların/kaybedenlerin ortalaması. >=100 = +%100 ve üstü işlem oranı. "
        f"top5 = brüt kârın yüzde kaçı en iyi %5 işlemden. Rastgele = aynı günler, likit hisselerden rastgele, "
        f"{DRAWS} çekiliş birleşik.")
    rng = np.random.default_rng(SEED)
    # rastgele adaylar: her gün likit ve fiyatı olan hisseler
    cand = {}
    for i in np.unique(ei):
        c = np.flatnonzero(L[i] & np.isfinite(C[i]) & (C[i] > 0))
        if len(c):
            cand[int(i)] = c
    best_example = None
    for hold in HOLDS:
        for sl in STOPS:
            r, ii, jj = islem(C, ei, ej, sl, hold)
            if len(r) == 0:
                continue
            draws, means = [], []
            for _ in range(DRAWS):
                rj = np.array([rng.choice(cand[int(i)]) if int(i) in cand else j for i, j in zip(ei, ej)])
                rr, _, _ = islem(C, ei, rj, sl, hold)
                if len(rr):
                    draws.append(rr)
                    means.append(rr.mean())
            rand = np.concatenate(draws) if draws else np.array([])
            geçen = sum(1 for m in means if m >= r.mean())
            out()
            out(f"=== İzleyen stop %{sl}, azami tutma {hold} gün ===")
            out(BASLIK)
            out(satir("Sinyal", ozet(r)))
            orand = ozet(rand)
            if orand is not None:
                orand["t"] = float("nan")
            out(satir("Rastgele", orand))
            if means:
                out(f"  Sinyali geçen rastgele çekiliş: {geçen}/{len(means)} "
                    f"(rastgele ortalama aralığı {fmt(min(means))} .. {fmt(max(means))})")
            mid = np.median(ii)
            for ad, sel in (("1. yarı", ii <= mid), ("2. yarı", ii > mid)):
                o = ozet(r[sel])
                out(f"  {ad}: " + ("işlem yok" if o is None else
                                   f"işlem {o['n']}, ort {fmt(o['ort'])}, med {fmt(o['med'])}, kazanan %{o['win']:.0f}, "
                                   f"top5 payı %{fmt(o['top5'], 0, False)}"))
            if sl == 25 and hold == max(HOLDS):
                best_example = (r, ii, jj)
    if best_example is not None:
        r, ii, jj = best_example
        out()
        out(f"=== En iyi 15 sinyal işlemi (izleyen stop %25, {max(HOLDS)} gün) ===")
        for k in np.argsort(-r)[:15]:
            out(f"  {close.columns[jj[k]]:<10}{close.index[ii[k]]:%d.%m.%Y}  {fmt(r[k], 0)}%")
        out(f"  Tüm {len(r)} işlemin toplamı: {fmt(r.sum(), 0)} puan; en iyi 15 işlemin toplamı: "
            f"{fmt(np.sort(r)[::-1][:15].sum(), 0)} puan.")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({PERIOD})...")
    close, volume = S.fetch_all(symbols, PERIOD)
    run(close, volume)
    with open("kuyruk_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
