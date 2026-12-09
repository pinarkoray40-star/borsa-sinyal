"""
kap_yeni_is_test.py - Sinyalden önce "yeni iş ilişkisi / ihale" haberi olan hisse daha sık +%100 yapıyor mu?
Siteye dokunmaz, sadece rapor yazar. kap_yeni_is.csv repoda olmalı.
Sinyaller: teyitli Büyük Hareket (Kuyruk 2'nin girişi, kapı açık + kapalı hepsi). Sonuç: %25 izleyen stop, 252 gün.
VAR = sinyal gününden önceki N takvim günü içinde (sinyal günü dahil) haber var. Giriş ertesi gün, yani haber biliniyor.
GEÇTİ (önceden yazılan şart) = 2 kat oranı VAR grubunda, Y1 ve Y2'de ayrı ayrı YOK grubundan en az 3 puan yüksek
ve etiketleri aynı yarı içinde 5000 kez karıştırınca bu fark şansla %5'ten az çıkıyor.
"""
import warnings

import numpy as np
import pandas as pd

import buyuk as BY
import kuyruk_gelistir as KG
import kuyruk_teyit as KY

warnings.filterwarnings("ignore")
LINES = []
PENCERE = (20, 60, 120)
KONULAR = (("hepsi", ""), ("yeni iş", "Yeni"), ("ihale", "hale"))


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def satir(ad, x):
    if not len(x):
        out(f"  {ad:<26} işlem yok")
        return
    out(f"  {ad:<26}n={len(x):<4} 2kat %{(x >= 100).mean() * 100:4.1f}  ort {x.mean():+6.1f}  "
        f"medyan {np.median(x):+6.1f}  kazanan %{(x > 0).mean() * 100:3.0f}")


def sans(iki, var, yari, tekrar=5000):
    """Etiketler yarı içinde karıştırılınca 2 kat farkı gerçek farka ulaşıyor mu? Oran döner."""
    def fark(v):
        return iki[v].mean() - iki[~v].mean()
    gercek = fark(var)
    rng = np.random.default_rng(1)
    say = 0
    for _ in range(tekrar):
        v = var.copy()
        for h in (0, 1):
            k = np.flatnonzero(yari == h)
            v[k] = var[rng.permutation(k)]
        say += fark(v) >= gercek - 1e-12
    return say / tekrar


def run(close, volume, haber):
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    dates = pd.to_datetime(close.index).tz_localize(None).normalize()
    kod = [c.replace(".IS", "") for c in close.columns]
    ei, ej = BY.sinyaller(BY.ozellikler(close, volume), BY.PARAM["cooldown"])
    sig = sorted(zip((int(i) for i in ei), (int(j) for j in ej)))
    haber = haber.assign(gun=pd.to_datetime(haber.yayin, format="%d.%m.%Y %H:%M:%S").dt.normalize())

    rows = []
    for t, i, j in KY.girisler(C, sig, 0):
        r = KG.tek_sonuc(C, Cf, i, j)
        if r is not None:
            rows.append((i, j, r))
    I = np.array([x[0] for x in rows])
    R = np.array([x[2] for x in rows])
    sinir = (sig[0][0] + len(dates)) // 2
    yari = (I >= sinir).astype(int)
    iki = (R >= 100).astype(float)

    out(f"Haber: {len(haber)} ({haber.gun.min():%d.%m.%Y} - {haber.gun.max():%d.%m.%Y}), {haber.kod.nunique()} hisse.")
    out(f"Sonuçlanmış teyitli sinyal: {len(rows)}. Y1/Y2 sınırı {dates[sinir]:%d.%m.%Y}.")
    satir("TÜM sinyaller", R)
    satir("Y1 tümü", R[yari == 0])
    satir("Y2 tümü", R[yari == 1])
    haberci = set(haber.kod)
    hic = np.array([kod[j] not in haberci for _, j, _ in rows])

    gecen = []
    for konu_ad, anahtar in KONULAR:
        h = haber[haber.konu.str.contains(anahtar, regex=False)]
        gunler = {k: np.sort(g.gun.to_numpy()) for k, g in h.groupby("kod")}
        for n in PENCERE:
            var, adet = [], []
            for i, j, _ in rows:
                g = gunler.get(kod[j])
                d = dates[i].to_datetime64()
                c = 0 if g is None else int(((g <= d) & (g > d - np.timedelta64(n, "D"))).sum())
                var.append(c > 0)
                adet.append(c)
            var, adet = np.array(var), np.array(adet)
            out()
            out(f"=== {konu_ad}, son {n} gün ===")
            satir("VAR", R[var])
            satir("YOK", R[~var])
            satir("3 ve fazla haber", R[adet >= 3])
            ok = True
            for y in (0, 1):
                a, b = R[var & (yari == y)], R[~var & (yari == y)]
                satir(f"Y{y + 1} VAR", a)
                satir(f"Y{y + 1} YOK", b)
                ok = ok and len(a) >= 20 and len(b) >= 20 and (a >= 100).mean() - (b >= 100).mean() >= 0.03
            if var.any() and (~var).any():
                p = sans(iki, var, yari)
                ok = ok and p <= 0.05
                out(f"  2 kat farkının şansla çıkma oranı: %{p * 100:.1f}  ->  {'GEÇTİ' if ok else '-'}")
                if ok:
                    gecen.append(f"{konu_ad} {n}g")

    out()
    out("=== Karşılaştırma için ===")
    satir("hiç haber vermeyen hisse", R[hic])
    satir("haber veren hisseler", R[~hic])
    out()
    out("SONUÇ: " + (f"geçen: {', '.join(gecen)}" if gecen else "hiçbiri geçmedi."))
    out("9 deneme yapıldı: tek bir satırın geçmesi şans olabilir, komşu pencerelerin de iyi olması gerekir.")


def main():
    import signals as S
    haber = pd.read_csv("kap_yeni_is.csv", encoding="utf-8-sig")
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    ist = pd.Timestamp.now(tz="Europe/Istanbul")
    if pd.Timestamp(close.index[-1]).date() == ist.date() and (ist.hour, ist.minute) < (18, 40):
        close, volume = close.iloc[:-1], volume.iloc[:-1]
    run(close, volume, haber)
    with open("kap_yeni_is_test_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
