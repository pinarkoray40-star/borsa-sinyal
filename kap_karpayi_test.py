"""KAP kar payi duyurusu testi (BIST).

Soru: Sirket nakit kar payi teklifini KAP'ta acikladiginda (ex tarihi o duyuruda zaten yazili)
duyurudan sonra alip ex tarihinden once satmak kazandiriyor mu?
Bu, temettu_takvim.py'deki "tahmin" sorununu cozer: ex tarihi gercek zamanda biliniyor.

Veri: kap_karpayi_olaylar.csv (kap_karpayi_topla.py), fiyat: yfinance 5 yil Close.
Olay: her (hisse, yil) icin ilk nakit kar payi duyurusu (sekil != Odenmeyecek, brut TL > 0,
tek hisse kodlu, duyuruda ex/hak kullanim tarihi var ve duyuru gunundan sonra).
Giris (gercekci, iki secenek):
  E1  duyuru gununu izleyen ilk islem gununun kapanisi
  E0  duyuru 17:30'dan once ve islem gunundeyse ayni gun kapanisi, degilse E1
Cikis:
  EX  ex gunundan bir onceki kapanis (temettu almadan)
  H5 / H10 / H20  girisin 5/10/20 gun sonrasi (en gec ex-1)
Maliyet %0,8. Kiyas: XU100 ve ayni gunlerde tum evren ortalamasi (evren farki).
t_olay: olaylar bagimsiz varsayimi; t_kume: duyuru gunune gore kumelenmis.
Plasebo: ayni hisse, ayni tutma suresi, rastgele giris gunu (100 cekilis).
Temettu tutari: yfinance temettusu (bolunme duzeltmeli) ex +-10 gunde bulunursa o, yoksa KAP brut TL.
Yatirim tavsiyesi degildir.
"""
import re
import sys

import numpy as np
import pandas as pd
import yfinance as yf

CSV = "kap_karpayi_olaylar.csv"
MALIYET = 0.8
HS = [5, 10, 20]
PLASEBO_N = 100
RNG = np.random.default_rng(7)
LEAD_KOVA = [("<=10", 0, 10), ("11-30", 11, 30), ("31-60", 31, 60), ("61+", 61, 10000)]
VERIM_KOVA = [("<2", 0, 2), ("2-4", 2, 4), ("4-8", 4, 8), ("8+", 8, 1000)]


def gunle(idx):
    idx = pd.DatetimeIndex(idx)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    return idx.normalize()


def olaylari_oku():
    d = pd.read_csv(CSV, encoding="utf-8-sig")
    d["y"] = pd.to_datetime(d["yayin"], format="%d.%m.%Y %H:%M:%S", errors="coerce")
    d = d.dropna(subset=["y"])
    c = d[d["sekil"].notna() & (d["sekil"] != "Ödenmeyecek") & (d["brut_tl"] > 0)].copy()
    c = c[~c["kod"].astype(str).str.contains(",")]
    c["ex"] = pd.to_datetime(c["hak_teklif"].fillna(c["hak_kesin"]), errors="coerce")
    c["ex_son"] = pd.to_datetime(c["hak_kesin_son"].fillna(c["hak_teklif_son"]), errors="coerce")
    c = c.dropna(subset=["ex"])
    c["ann"] = c["y"].dt.normalize()
    c = c[c["ex"] > c["ann"]]
    c["sezon"] = c["y"].dt.year
    c = c.sort_values("y")
    f = c.groupby(["kod", "sezon"], as_index=False).first()
    f["lead"] = (f["ex"] - f["ann"]).dt.days
    print("ilk nakit kar payi duyurusu (ex tarihli):", len(f), "hisse:", f["kod"].nunique())
    return f


def indir(semboller):
    fiyat = {}
    for i in range(0, len(semboller), 40):
        grup = semboller[i:i + 40]
        try:
            df = yf.download([s + ".IS" for s in grup], period="5y", interval="1d",
                             auto_adjust=False, progress=False, group_by="ticker", threads=True)
        except Exception as e:
            print("indirme hatasi", i, e)
            continue
        for s in grup:
            try:
                c = df[s + ".IS"]["Close"].dropna()
                if len(c) > 100:
                    c.index = gunle(c.index)
                    fiyat[s] = c[~c.index.duplicated()]
            except Exception:
                pass
        print("fiyat indirildi", min(i + 40, len(semboller)), "/", len(semboller))
    return fiyat


def yf_temettu(semboller):
    out = {}
    for n, s in enumerate(semboller):
        try:
            d = yf.Ticker(s + ".IS").dividends
        except Exception:
            continue
        if d is None or len(d) == 0:
            continue
        d.index = gunle(d.index)
        out[s] = d[d > 0]
        if (n + 1) % 100 == 0:
            print("temettu cekildi", n + 1, "/", len(semboller))
    return out


def satir(ad, net, fxu, fev, kume, y1, y2):
    net, fxu, fev = (np.array(v, dtype=float) for v in (net, fxu, fev))
    if len(net) < 10:
        return f"{ad:14s} n={len(net)} (az)"
    se = fev.std(ddof=1)
    t = fev.mean() / (se / np.sqrt(len(fev))) if se > 0 else 0
    df = pd.DataFrame({"k": kume, "f": fev}).groupby("k")["f"].mean()
    tk = np.nan
    if len(df) > 5 and df.std(ddof=1) > 0:
        tk = df.mean() / (df.std(ddof=1) / np.sqrt(len(df)))
    return (f"{ad:14s} n={len(net):4d} net ort {net.mean():+5.1f} med {np.median(net):+5.1f} "
            f"kaz %{100 * (net > 0).mean():2.0f} | XU100 fark {fxu.mean():+5.1f} "
            f"| evren fark {fev.mean():+5.1f} med {np.median(fev):+5.1f} t={t:4.1f} "
            f"t_kume={tk:4.1f}({len(df)}) | Y1 {np.mean(y1) if len(y1) else float('nan'):+5.1f} "
            f"Y2 {np.mean(y2) if len(y2) else float('nan'):+5.1f}")


def main():
    f = olaylari_oku()
    semboller = sorted(set(f["kod"]))
    fiyat = indir(semboller)
    # evren icin XU100 ve tum kolonlar: sadece olay hisseleri evren olur (iyi bir yaklasim)
    xu = yf.download("XU100.IS", period="5y", interval="1d", auto_adjust=False, progress=False)["Close"]
    if isinstance(xu, pd.DataFrame):
        xu = xu.iloc[:, 0]
    xu = xu.dropna()
    xu.index = gunle(xu.index)

    tum = pd.DataFrame(fiyat).sort_index()
    gunler = tum.index
    V = tum.values
    xuv = xu.reindex(gunler).ffill().values
    kol = {s: i for i, s in enumerate(tum.columns)}
    print("hisse", len(fiyat), "gun", len(gunler), gunler[0].date(), "-", gunler[-1].date())

    yfd = yf_temettu(list(fiyat))
    ev = []
    esles = 0
    for _, r in f.iterrows():
        s = r["kod"]
        if s not in kol:
            continue
        j = kol[s]
        ex = r["ex"]
        if ex > gunler[-1] or r["ann"] < gunler[0]:
            continue
        i_ex = int(gunler.searchsorted(ex, side="left"))
        cikis = i_ex - 1
        # giris E1
        i_e1 = int(gunler.searchsorted(r["ann"], side="right"))
        # giris E0
        i_e0 = i_e1
        k = int(gunler.searchsorted(r["ann"], side="left"))
        if k < len(gunler) and gunler[k] == r["ann"] and (r["y"].hour + r["y"].minute / 60) < 17.5:
            i_e0 = k
        if cikis - i_e1 < 2 or i_e1 >= len(gunler) - 1:
            continue
        p0 = V[i_e1, j]
        if not np.isfinite(p0) or p0 <= 0 or not np.isfinite(V[cikis, j]):
            continue
        a, ok = float(r["brut_tl"]), False
        d = yfd.get(s)
        if d is not None:
            yakin = d[(d.index >= ex - pd.Timedelta(days=10)) & (d.index <= ex + pd.Timedelta(days=10))]
            for t, v in yakin.items():
                if 0.02 <= v / a <= 1.5:
                    a, ok = float(v), True
                    break
        if ok:
            esles += 1
        verim = a / p0 * 100
        if verim > 40:
            continue
        ev.append(dict(s=s, j=j, e1=i_e1, e0=i_e0, x=cikis, ann=r["ann"], lead=int(r["lead"]),
                       verim=verim, ok=ok, sezon=int(r["sezon"]), ex=ex,
                       ex_ayni=bool(pd.notna(r["ex_son"]) and abs((r["ex_son"] - ex).days) <= 3),
                       ozet=str(r["ozetbilgi"])[:60]))
    print("islenen olay:", len(ev), " yfinance ile tutari dogrulanan:", esles)
    if len(ev) < 50:
        print("olay az, bitti")
        return
    ev.sort(key=lambda o: o["ann"])
    orta = ev[len(ev) // 2]["ann"]
    print("yari siniri:", orta.date())
    print("ex tarihi sonradan degismeyen (+-3 gun) oran: %%%.0f" % (100 * np.mean([o["ex_ayni"] for o in ev])))

    onbellek = {}

    def evren(e, x):
        key = (e, x)
        if key not in onbellek:
            oran = V[x] / V[e] - 1
            oran = oran[np.isfinite(oran)]
            onbellek[key] = oran.mean() * 100 if len(oran) else np.nan
        return onbellek[key]

    def getiri(o, e, x):
        p0, p1 = V[e, o["j"]], V[x, o["j"]]
        if not (np.isfinite(p0) and np.isfinite(p1)) or p0 <= 0 or x <= e:
            return None
        net = (p1 / p0 - 1) * 100 - MALIYET
        fxu = net - ((xuv[x] / xuv[e] - 1) * 100)
        fev = net - evren(e, x)
        if not (np.isfinite(fxu) and np.isfinite(fev)):
            return None
        return net, fxu, fev

    def strateji(secim, mod):
        net, fxu, fev, kume, y1, y2 = [], [], [], [], [], []
        for o in secim:
            e = o["e0"] if mod.startswith("0") else o["e1"]
            if mod.endswith("EX"):
                x = o["x"]
            else:
                x = min(e + int(mod.split("H")[1]), o["x"])
            g = getiri(o, e, x)
            if g is None:
                continue
            net.append(g[0]); fxu.append(g[1]); fev.append(g[2]); kume.append(o["ann"])
            (y1 if o["ann"] <= orta else y2).append(g[2])
        return net, fxu, fev, kume, y1, y2

    def yaz(ad, secim, mod):
        print(satir(ad, *strateji(secim, mod)))

    print("\n=== 1) Tum olaylar ===")
    for mod, ad in [("1EX", "E1 ex-1"), ("0EX", "E0 ex-1"), ("1H5", "E1 H5"), ("1H10", "E1 H10"),
                    ("1H20", "E1 H20"), ("0H5", "E0 H5")]:
        yaz(ad, ev, mod)

    print("\n=== 2) Ex'e kalan sure (E1, ex-1 cikis) ===")
    for ad, a, b in LEAD_KOVA:
        yaz("lead " + ad, [o for o in ev if a <= o["lead"] <= b], "1EX")

    print("\n=== 3) Verim (yfinance ile dogrulananlar), E1 ex-1 ===")
    ok = [o for o in ev if o["ok"]]
    print("dogrulanan n:", len(ok))
    for ad, a, b in VERIM_KOVA:
        yaz("verim " + ad, [o for o in ok if a <= o["verim"] < b], "1EX")
    for esik in [3, 4, 5, 6]:
        yaz(f"verim>={esik}", [o for o in ok if o["verim"] >= esik], "1EX")
    print("-- verim>=4 ve ex'e >=20 gun")
    yaz("v4 lead20+", [o for o in ok if o["verim"] >= 4 and o["lead"] >= 20], "1EX")
    yaz("v4 lead20+ H10", [o for o in ok if o["verim"] >= 4 and o["lead"] >= 20], "1H10")
    yaz("v4 lead20+ H20", [o for o in ok if o["verim"] >= 4 and o["lead"] >= 20], "1H20")

    print("\n=== 4) Yil yil (E1 ex-1), tum ve verim>=4 ===")
    for y in sorted(set(o["sezon"] for o in ev)):
        yaz(f"{y} tum", [o for o in ev if o["sezon"] == y], "1EX")
        yaz(f"{y} v>=4", [o for o in ok if o["sezon"] == y and o["verim"] >= 4], "1EX")

    print("\n=== 5) Ex tarihi duyurudan sonra degismeyenler vs degisenler (E1 ex-1) ===")
    yaz("ex ayni", [o for o in ev if o["ex_ayni"]], "1EX")
    yaz("ex degisti", [o for o in ev if not o["ex_ayni"]], "1EX")

    print("\n=== 6) En iyi 5 cikarilinca (E1 ex-1, tum ve verim>=4) ===")
    for ad, sec in [("tum", ev), ("verim>=4", [o for o in ok if o["verim"] >= 4])]:
        net, fxu, fev, kume, y1, y2 = strateji(sec, "1EX")
        if len(fev) > 20:
            idx = np.argsort(fev)[:-5]
            print(satir(ad + " -top5", [net[i] for i in idx], [fxu[i] for i in idx],
                        [fev[i] for i in idx], [kume[i] for i in idx], [], []))

    print("\n=== 7) Plasebo (ayni hisse ve sure, rastgele gun), E1 ex-1 ===")
    for ad, sec in [("tum", ev), ("verim>=4", [o for o in ok if o["verim"] >= 4])]:
        gercek = strateji(sec, "1EX")[2]
        if len(gercek) < 10:
            continue
        gm = float(np.mean(gercek))
        ort = []
        for _ in range(PLASEBO_N):
            tt = []
            for o in sec:
                sure = o["x"] - o["e1"]
                ust = len(gunler) - 1 - sure
                if ust <= 61:
                    continue
                e = int(RNG.integers(61, ust))
                g = getiri(o, e, e + sure)
                if g is not None:
                    tt.append(g[2])
            if tt:
                ort.append(np.mean(tt))
        ort = np.array(ort)
        print(f"{ad:10s} gercek {gm:+5.1f} plasebo ort {ort.mean():+5.1f} "
              f"(gerceği gecen %{100 * (ort >= gm).mean():.0f} plaseboda >= gercek)")

    print("\n=== 8) En iyi / en kotu 8 olay (E1 ex-1, evren farki) ===")
    liste = []
    for o in ev:
        g = getiri(o, o["e1"], o["x"])
        if g:
            liste.append((g[2], o))
    liste.sort(key=lambda z: z[0])
    for g, o in liste[:8] + liste[-8:]:
        print(f"{o['s']:6s} ann {o['ann'].date()} ex {o['ex'].date()} lead {o['lead']:3d} verim {o['verim']:5.1f} "
              f"evren fark {g:+6.1f}")

    sat = []
    for o in ev:
        g = getiri(o, o["e1"], o["x"])
        sat.append(dict(hisse=o["s"], ann=o["ann"].date(), ex=o["ex"].date(), lead=o["lead"],
                        verim=round(o["verim"], 2), dogrulandi=o["ok"], ex_ayni=o["ex_ayni"],
                        net=None if g is None else round(g[0], 2),
                        evren_fark=None if g is None else round(g[2], 2)))
    pd.DataFrame(sat).to_csv("kap_karpayi_sonuc.csv", index=False, encoding="utf-8-sig")
    print("\nkap_karpayi_sonuc.csv yazildi:", len(sat), "satir")


if __name__ == "__main__":
    sys.exit(main())
