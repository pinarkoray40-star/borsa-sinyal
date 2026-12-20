"""kap_ozel_test.py - KAP 'Ozel Durum Aciklamasi (Genel)' bildirimlerinin baslik turune gore olay testi.
Hicbir dosyayi degistirmez, siteye dokunmaz; sadece rapor yazar (Actions logu + kap_ozel_test_rapor.txt).

Girdi: kap_ozel_olaylar.csv (baslik = liste ozeti, genelde bildirim basligi). BIAS "2 kat net aktif deger"
(etiket bias2x) kayitlari dislanir. Tur, baslikta anahtar kelimeyle (sirali kurallar, ilk eslesen) belirlenir.

Giris: bildirimden sonraki ilk seans kapanisi (gunici bildirimde 17:30'dan once yayinlananlar ayni gun kapanis,
sonrakiler ve tatil bildirimleri ilk acik gun kapanisi). E2 = bir gun sonraki kapanis (daha temkinli).
Getiri: giristen H=1/5/20/60 gun sonrasi, ayni gunlerin likit evren ortalamasina gore fark (puan).
Likit evren: 20 gun medyan TL hacmi en dusuk %30 haric. Ayni hisse + ayni tur 14 gun icinde tekrar ederse ilki alinir.
t_hisse = hisse bazli kumelenme duzeltmeli t. Plasebo: ayni hisseler, rastgele gunler (200 cekilis).
Not: cok sayida tur bakiliyor; |t| < 2,6 olanlar coklu test gurultusu olabilir. Hisse listesi bugunun listesi
(hayatta kalma yanliligi); gunici bildirimde ayni gun kapanisa girmek hafif iyimser. Yatirim tavsiyesi degildir.
"""
import warnings
from collections import Counter

import numpy as np
import pandas as pd

import kuyruk_gelistir as KG
import signals as S

warnings.filterwarnings("ignore")

LINES = []
MALIYET = 0.8
H = (1, 5, 20, 60)
ADV_ESIK = 0.30
PLASEBO = 200
MIN_N_AYRINTI = 30
T_AYRINTI = 2.0
AYRINTI_MAX = 6

TR = str.maketrans({"İ": "i", "I": "i", "ı": "i", "Ş": "s", "ş": "s", "Ğ": "g", "ğ": "g",
                    "Ü": "u", "ü": "u", "Ö": "o", "ö": "o", "Ç": "c", "ç": "c"})

# sirali kurallar: ilk eslesen tur secilir
KURALLAR = [
    ("RUTIN", ["sorumluluk sigorta", "politika"]),
    ("FIN_SONUC", ["finansal sonuc", "finansal tablo", "sonuclara ait", "faaliyet sonuc", "bilanco",
                   "finansal ve operasyonel", "mali tablo"]),
    ("YENI_IS", ["is iliskisi"]),
    ("KAR_PAYI", ["kar payi", "temettu", "kar dagitim"]),
    ("GERI_ALIM", ["geri alim"]),
    ("DAVA_TEDBIR", ["dava", "kayyim", "tedbir", "sorusturma", "iflas", "konkordato", "icra", "idari para", "tahkim"]),
    ("ALACAK_PORTFOY", ["tahsili gecikmis", "alacak portfoy"]),
    ("PAY_DEVIR_ALIM", ["pay devir", "pay alim", "pay satis", "pay alis", "pay satin", "hisse devir",
                        "devralma", "birlesme", "bolunme"]),
    ("SERMAYE", ["sermaye artir", "bedelsiz", "bedelli", "sermaye azalt", "kayitli sermaye"]),
    ("KREDI_BORC", ["kredi", "eurobond", "tahvil", "borclanma", "bono", "sukuk", "sendikasyon", "finansman"]),
    ("YONETIM", ["yonetim kurulu", "ust duzey", "genel mudur", "atama", "istifa", "gorevden", "gorev"]),
    ("RUTIN", ["sigorta", "komite", "danisma", "yatirimci iliskileri", "genel kurul", "esas sozlesme", "adres",
               "unvan", "calisan", "karbon", "surdurulebilirlik", "kurumsal yonetim", "bagis", "yardim",
               "derecelendirme", "degerleme", "ticaret sicil", "imza yetki", "bilgilendirme"]),
    ("ORTAKLIK", ["bagli ortaklik", "istirak", "ortakligimiz", "sube", "kurulus"]),
    ("SIPARIS_SOZLESME", ["siparis", "sozlesme", "anlasma", "ihale", "ihracat", "tedarik", "teklif",
                          "protokol", "mutabakat"]),
    ("RUHSAT_YATIRIM", ["ruhsat", "tesis", "yatirim", "kapasite", "fabrika", "proje", "uretim", "arsa",
                        "gayrimenkul", "tasinmaz", "turizm", "sezon", "ticari faaliyet"]),
]


def out(s=""):
    print(s, flush=True)
    LINES.append(s)


def nm(s):
    return str(s).translate(TR).lower()


def tur_bul(baslik):
    n = nm(baslik)
    for tur, anahtarlar in KURALLAR:
        for a in anahtarlar:
            if a in n:
                return tur
    return "DIGER"


def olaylari_oku():
    df = pd.read_csv("kap_ozel_olaylar.csv", dtype=str).fillna("")
    t = pd.to_datetime(df["yayin"], format="%d.%m.%Y %H:%M:%S", errors="coerce")
    eksik = t.isna()
    if eksik.any():
        t[eksik] = pd.to_datetime(df.loc[eksik, "yayin"], format="%d.%m.%Y %H:%M", errors="coerce")
    df["t"] = t
    df = df[df["t"].notna()].copy()
    n_hepsi = len(df)
    df = df[df["etiket"] != "bias2x"].copy()
    n_bias_haric = len(df)
    kod = df["kodlar"].str.replace(" ", "").str.upper()
    ilg = df["ilgili"].str.replace(" ", "").str.upper()
    df["kod"] = np.where(kod != "", kod, ilg)
    df = df[(df["kod"] != "") & (df["kod"].str.count(",") == 0)].copy()
    df["tur"] = df["baslik"].map(tur_bul)
    out(f"KAP ozel durum: kayit {n_hepsi}, BIAS 2 kat haric {n_bias_haric}, tek kodlu {len(df)}")
    return df


def tekillestir(ev, gun=14):
    ev = ev.sort_values("t")
    keep, son = [], {}
    for k, g, t in zip(ev["kod"], ev["tur"], ev["t"]):
        key = (k, g)
        if key in son and (t - son[key]).days < gun:
            keep.append(False)
            continue
        son[key] = t
        keep.append(True)
    return ev[np.array(keep)]


def ileri(C, h):
    F = np.full(C.shape, np.nan)
    with np.errstate(all="ignore"):
        F[:-h] = C[h:] / C[:-h] - 1
    return np.clip(F, -0.9, 3.0)


def evren_ort(F, lik):
    ok = lik & np.isfinite(F)
    s = np.where(ok, F, 0.0).sum(axis=1)
    n = ok.sum(axis=1)
    return np.where(n >= 30, s / np.maximum(n, 1), np.nan)


def run(ev, close, volume):
    close = close.copy()
    volume = volume.copy()
    ad = [str(c).upper().replace(".IS", "") for c in close.columns]
    close.columns = ad
    volume.columns = ad
    dates = pd.DatetimeIndex(close.index)
    if dates.tz is not None:
        dates = dates.tz_localize(None)
    dv = dates.values.astype("datetime64[ns]")
    C = close.to_numpy(dtype=float)
    T, N = C.shape
    tlv = (close * volume).rolling(20, min_periods=15).median().to_numpy(dtype=float)
    with np.errstate(all="ignore"):
        thr = np.nanquantile(tlv, ADV_ESIK, axis=1)
    lik = np.isfinite(tlv) & (tlv >= thr[:, None])
    kol = {}
    for i, c in enumerate(ad):
        kol.setdefault(c, i)

    EX = {}
    for h in H:
        F = ileri(C, h)
        U = evren_ort(F, lik)
        EX[h] = np.where(lik, (F - U[:, None]) * 100, np.nan)
    F0 = np.full(C.shape, np.nan)
    with np.errstate(all="ignore"):
        F0[1:] = np.clip(C[1:] / C[:-1] - 1, -0.9, 3.0)
    U0 = evren_ort(F0, lik)
    TEPKI = np.where(lik, (F0 - U0[:, None]) * 100, np.nan)

    n_ham = len(ev)
    ham_tur = Counter(ev["tur"])
    ev = ev[ev["kod"].isin(kol)].copy()
    n_kod = len(ev)
    ev = tekillestir(ev)
    n_tek = len(ev)
    ev["j"] = ev["kod"].map(kol)
    gun = ev["t"].dt.normalize().to_numpy().astype("datetime64[ns]")
    pos = dv.searchsorted(gun, side="left")
    isg = (pos < T) & (dv[np.minimum(pos, T - 1)] == gun)
    dk = (ev["t"].dt.hour * 60 + ev["t"].dt.minute).to_numpy()
    gunici = isg & (dk < 17 * 60 + 30)
    e = np.where(isg & ~gunici, pos + 1, pos)
    ev["e"] = e
    ev["gunici"] = gunici
    ev = ev[ev["e"] < T - 1].copy()
    ok = np.isfinite(C[ev["e"].to_numpy(), ev["j"].to_numpy()]) & lik[ev["e"].to_numpy(), ev["j"].to_numpy()]
    ev = ev[ok].copy()
    ev["yil"] = ev["t"].dt.year

    out(f"Fiyat verisi: {dates[0]:%d.%m.%Y} - {dates[-1]:%d.%m.%Y}, {N} hisse. Bildirim: tek kodlu {n_ham}, "
        f"fiyati olan {n_kod}, tekillestirilmis {n_tek}, likit ve giris fiyatli {len(ev)}.")
    out("Tur dagilimi (tek kodlu ham / likit giris fiyatli olay):")
    for tur, v in ham_tur.most_common():
        out(f"  {tur:<18} {v:>6} / {int((ev['tur'] == tur).sum()):>6}")

    diger = ev[ev["tur"] == "DIGER"]["baslik"].map(lambda s: s.strip()[:90])
    out()
    out("DIGER turunde en sik 25 baslik (kural iyilestirmek icin):")
    for b, v in Counter(diger).most_common(25):
        out(f"  {v:>4} x {b}")

    def tcl(x, g):
        n = len(x)
        m = x.mean()
        sg = pd.Series(x - m).groupby(g).sum()
        se = np.sqrt((sg ** 2).sum()) / n
        return m / se if se > 0 else np.nan

    def deger(d, h, ofs=0):
        e_ = d["e"].to_numpy() + ofs
        j_ = d["j"].to_numpy()
        iyi = e_ < T
        x = np.full(len(d), np.nan)
        x[iyi] = EX[h][e_[iyi], j_[iyi]]
        return x, e_, j_

    def tablo(baslik, d, ofs=0):
        out()
        out(f"{baslik} (n={len(d)})")
        if len(d) < 8:
            out("  n<8, atlandi")
            return
        for h in H:
            x, e_, j_ = deger(d, h, ofs)
            ok_ = np.isfinite(x)
            if ok_.sum() < 8:
                continue
            xx, ee, jj = x[ok_], e_[ok_], j_[ok_]
            out(f"  H{h:<3} n{len(xx):<5} ort {xx.mean():+6.2f}  med {np.median(xx):+6.2f}  poz %{(xx > 0).mean() * 100:3.0f}"
                f"  t_hisse {tcl(xx, jj):+5.1f}  t_gun {tcl(xx, ee):+5.1f}")
        x20, _, _ = deger(d, 20, ofs)
        if np.isfinite(x20).sum() >= 8:
            out(f"  H20 maliyet sonrasi (%{MALIYET}): {np.nanmean(x20) - MALIYET:+.2f}")

    def ayrintilar(d, ofs=0):
        d = d.sort_values("t")
        yar = d["t"].median()
        for h in (5, 20):
            x, _, _ = deger(d, h, ofs)
            parca = []
            for y in sorted(d["yil"].unique()):
                m = (d["yil"].to_numpy() == y) & np.isfinite(x)
                parca.append(f"{y}: n{m.sum()} {np.nanmean(x[m]):+.1f}" if m.sum() >= 5 else f"{y}: n{m.sum()} -")
            y1 = (d["t"].to_numpy() <= yar.to_datetime64()) & np.isfinite(x)
            y2 = (d["t"].to_numpy() > yar.to_datetime64()) & np.isfinite(x)
            out(f"  yil yil H{h}: " + " | ".join(parca))
            out(f"  yarilar H{h}: Y1 n{y1.sum()} {np.nanmean(x[y1]):+.2f} | Y2 n{y2.sum()} {np.nanmean(x[y2]):+.2f}")

    def tepki(d, ofs=0):
        e_ = d["e"].to_numpy() + ofs
        j_ = d["j"].to_numpy()
        iyi = e_ < T
        v = TEPKI[e_[iyi], j_[iyi]]
        v = v[np.isfinite(v)]
        if len(v):
            out(f"  giris gunune kadar gelen tepki (evren farki): ort {v.mean():+.2f} med {np.median(v):+.2f}")

    def plasebo(d, h):
        x, _, j_ = deger(d, h)
        ok_ = np.isfinite(x)
        if ok_.sum() < 8:
            return
        gercek = x[ok_].mean()
        rng = np.random.default_rng(7 + h)
        cache = {}
        ort = np.zeros(PLASEBO)
        n = 0
        for j in j_[ok_]:
            if j not in cache:
                col = EX[h][:, j]
                cache[j] = col[np.isfinite(col)]
            v = cache[j]
            if len(v) == 0:
                continue
            ort += v[(rng.random(PLASEBO) * len(v)).astype(int)]
            n += 1
        ort /= max(n, 1)
        out(f"  plasebo H{h}: gercek {gercek:+.2f} vs plasebo ort {ort.mean():+.2f}, plaseboda >= gercek %{(ort >= gercek).mean() * 100:.0f}")

    # ---- tur ozeti
    out()
    out("TUR OZETI (E1, evren farki puan; t = hisse bazli kumelenme duzeltmeli)")
    out(f"{'tur':<18}{'n':>6} |{'H1':>7}{'H5':>7}{'H20':>7}{'H60':>7} |{'med20':>7} | {'t5':>5}{'t20':>6}{'t60':>6}")
    ozet = []
    for tur in sorted(ev["tur"].unique(), key=lambda a: -(ev["tur"] == a).sum()):
        d = ev[ev["tur"] == tur]
        ort, tt = {}, {}
        for h in H:
            x, _, j_ = deger(d, h)
            ok_ = np.isfinite(x)
            if ok_.sum() >= 8:
                ort[h] = x[ok_].mean()
                tt[h] = tcl(x[ok_], j_[ok_])
            else:
                ort[h] = np.nan
                tt[h] = np.nan
        x20, _, _ = deger(d, 20)
        med20 = np.nanmedian(x20) if np.isfinite(x20).sum() >= 8 else np.nan
        out(f"{tur:<18}{len(d):>6} |{ort[1]:+7.2f}{ort[5]:+7.2f}{ort[20]:+7.2f}{ort[60]:+7.2f} |{med20:+7.2f} | "
            f"{tt[5]:+5.1f}{tt[20]:+6.1f}{tt[60]:+6.1f}")
        mt = np.nanmax(np.abs([tt[5], tt[20], tt[60]])) if np.isfinite([tt[5], tt[20], tt[60]]).any() else 0
        ozet.append((tur, len(d), mt))
    out("Not: tur sayisi ~15, |t| < 2,6 olanlar coklu test gurultusu olabilir.")

    # ---- ayrinti: n>=30 ve max |t| >= 2
    secilen = [a for a in sorted(ozet, key=lambda z: -z[2]) if a[1] >= MIN_N_AYRINTI and a[2] >= T_AYRINTI][:AYRINTI_MAX]
    out()
    if not secilen:
        out(f"AYRINTI: n>={MIN_N_AYRINTI} ve |t|>={T_AYRINTI} olan tur yok.")
    for tur, n, mt in secilen:
        d = ev[ev["tur"] == tur]
        tablo(f"{tur} - tumu (E1)", d)
        tepki(d)
        ayrintilar(d)
        plasebo(d, 5)
        plasebo(d, 20)
        plasebo(d, 60)
        tablo(f"{tur} - gunici (17:30 oncesi)", d[d["gunici"]])
        tablo(f"{tur} - aksam / gece / tatil", d[~d["gunici"]])
        tablo(f"{tur} - E2 (bir gun sonra giris)", d, ofs=1)

    out()
    out("Not: hisse listesi bugunun listesi (hayatta kalma yanliligi); baslikla tur ayirimi kaba (anahtar kelime); "
        "gunici bildirimde ayni gun kapanisa girmek hafif iyimser (E2 daha temkinli); cok sayida kesit bakildi, "
        "tek basina kanit degil.")


def main():
    ev = olaylari_oku()
    symbols = S.read_symbols("bist_symbols.txt")
    print(f"{len(symbols)} sembol indiriliyor ({KG.PERIOD})...", flush=True)
    close, volume = S.fetch_all(symbols, KG.PERIOD)
    run(ev, close, volume)
    with open("kap_ozel_test_rapor.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))


if __name__ == "__main__":
    main()
