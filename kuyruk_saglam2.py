"""
kuyruk_saglam2.py - Kuyruk iyileştirmelerinin SAĞLAMLIK testi (kuyruk_gelistir.py'yi içe aktarır, o da repoda olmalı).
Hiçbir dosyayı değiştirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kuyruk_saglam2_rapor.txt).

Soru: "düşük fiyat önceliği + piramit" (ve diğer adaylar) şans eseri mi iyi çıktı?
Aynı gün gelen sinyallerin sırası rastgele (öncelikte eşitlik ve geri kalan sıra da rastgele). Bu sıra 20 farklı
tohumla değiştirilir ve K=10/15/20/30 pozisyon için her varyant yeniden yürütülür. Ayrıca K=20'de maliyet %1,5.
Her varyant için: yıllık % medyanı (en düşük..en yüksek), maks düşüş medyanı, 2022 hariç medyanı, Y1 ve Y2 medyanı,
ve aynı tohumda düz Kuyruk'u geçtiği tohum sayısı.
Kural: Büyük Hareket sinyali, ertesi gün kapanış girişi, izleyen stop %25, azami 252 gün, maliyet %0,8,
piramit = fiyat girişin 1,5 katına ilk çıkınca bir pay daha (toplam değer / K, nakit varsa).
Karar ölçütü: bir varyant K'ların hepsinde tohumların en az 15/20'sinde düz Kuyruk'u geçerse SAĞLAM sayılır.
"""
import numpy as np

import buyuk as BY
import kuyruk_gelistir as KG
import kuyruk_portfoy as KP

LINES = []
PERIOD = "5y"
SEEDS = 20
KS = (10, 15, 20, 30)
ESIK = 15

# (ad, özellik adı veya None, yön, piramit)
VARYANT = [
    ("Düz Kuyruk", None, 1, False),
    ("Piramit", None, 1, True),
    ("Fiyat düşük önce", "fiyat seviyesi", -1, False),
    ("Fiyat düşük + piramit", "fiyat seviyesi", -1, True),
    ("Dayanıklılık yüksek + piramit", "dayanıklılık 120g", 1, True),
    ("İşlem hacmi yüksek + piramit", "işlem hacmi (TL)", 1, True),
    ("Güç 120g yüksek + piramit", "güç 120g", 1, True),
]


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def build(sig, T, seed, key=None, yon=1):
    rng = np.random.default_rng(seed)
    d = {}
    for i, j in sig:
        t = i + KG.DELAY
        if t < T:
            d.setdefault(t, []).append((j, i))
    for t in d:
        lst = [d[t][k] for k in rng.permutation(len(d[t]))]
        if key is not None:
            lst.sort(key=lambda x: -(yon * key[x[1], x[0]]) if np.isfinite(key[x[1], x[0]]) else 9.0)
        d[t] = [j for j, _ in lst]
    return d


def olc(eq, start, ds, mid):
    e = eq[start:] / eq[start]
    m = KP.metrics(e, ds)
    return dict(c=m["cagr"], dd=m["dd"], ex=m["ex22"],
                y1=KG.cagr(e[:mid + 1], ds[:mid + 1]), y2=KG.cagr(e[mid:], ds[mid:]))


def run(close, volume):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    T, N = C.shape
    dates = close.index
    mask = BY.ozellikler(close, volume)
    ei, ej = BY.sinyaller(mask, BY.PARAM["cooldown"])
    sig = sorted(zip((int(i) for i in ei), (int(j) for j in ej)))
    F = KG.ozellikler(close, volume)
    start = sig[0][0] + KG.DELAY
    ds = dates[start:]
    mid = len(ds) // 2
    out(f"Veri: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse, Büyük Hareket sinyali {len(sig)}.")
    out(f"Başlangıç {ds[0]:%d.%m.%Y}, Y1/Y2 sınırı {ds[mid]:%d.%m.%Y}. {SEEDS} farklı sıra tohumu. "
        f"İzleyen stop %25, 252 gün, ertesi gün kapanış girişi.")

    ayarlar = [(K, 0.8) for K in KS] + [(20, 1.5)]
    gecen_ozet = {v[0]: [] for v in VARYANT[1:]}
    for K, cost in ayarlar:
        KG.K = K
        KG.COST = cost
        sonuc = {}
        for ad, fz, yon, pr in VARYANT:
            if fz is not None and fz not in F:
                continue
            key = F[fz] if fz else None
            lst = []
            for s in range(SEEDS):
                eq, _, _ = KG.simulate(C, Cf, build(sig, T, 100 + s, key, yon), start, "sabit", pr)
                lst.append(olc(eq, start, ds, mid))
            sonuc[ad] = lst
        out()
        out(f"=== K={K} pozisyon, maliyet %{cost} ===")
        out(f"  {'':<30}{'yıllık% medyan':>15}{'(en düşük..en yüksek)':>23}{'maksDüş':>9}{'22hariç':>9}"
            f"{'Y1':>7}{'Y2':>7}{'düzü geçen':>12}")
        baz = sonuc["Düz Kuyruk"]
        for ad, lst in sonuc.items():
            c = np.array([x["c"] for x in lst])
            med = lambda k: float(np.median([x[k] for x in lst]))
            if ad == "Düz Kuyruk":
                g = "-"
            else:
                n = sum(1 for a, b in zip(lst, baz) if a["c"] > b["c"])
                g = f"{n}/{SEEDS}"
                gecen_ozet[ad].append((K, cost, n))
            out(f"  {ad:<30}{np.median(c):>+15.1f}{f'({c.min():+.0f}..{c.max():+.0f})':>23}{med('dd'):>+9.1f}"
                f"{med('ex'):>+9.1f}{med('y1'):>+7.0f}{med('y2'):>+7.0f}{g:>12}")

    out()
    out(f"=== ÖZET: düz Kuyruk'u geçen tohum sayısı (SAĞLAM = her ayarda en az {ESIK}/{SEEDS}) ===")
    bas = "".join(f"{f'K{K}' + ('' if c == 0.8 else ' %1,5'):>11}" for K, c in ayarlar)
    out(f"  {'':<30}{bas}   karar")
    for ad, lst in gecen_ozet.items():
        if not lst:
            continue
        s = "".join(f"{n:>11}" for _, _, n in lst)
        karar = "SAĞLAM" if all(n >= ESIK for _, _, n in lst) else "-"
        out(f"  {ad:<30}{s}   {karar}")


def main():
    import signals as S
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, PERIOD)
    run(close, volume)
    with open("kuyruk_saglam2_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
