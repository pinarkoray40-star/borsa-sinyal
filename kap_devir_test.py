"""KAP pay alim teklifi olay testi (BIST).

Soru: Hedef sirkette pay alim teklifi duyuruldugunda (SPK basvurusu, SPK onayi, teklif tarihleri)
duyurudan sonra almak kazandiriyor mu? Muafiyet ve bitis (sonlandirma/vazgecme) haberleri nasil?

Veri: kap_devir_olaylar.csv (kap_devir_topla.py), fiyat: yfinance 5 yil Close.
Kayit asamalari (ozet/baslik metninden): muafiyet, bitis, onay, teklif (tarihleri/talep/bilgi formu), duyuru.
Sadece tek hisse kodlu kayitlar (hedef sirket); "Pay Alim Teklifi Bilgi Formu" konulu kayitlar
teklif veren kodu tasidigi icin cikarilir.
Ayni hissede 180 gunden kisa aralikli kayitlar tek teklif sayilir; her asamanin ilk kaydi bir olaydir.
Giris: duyuru gununu izleyen ilk islem gununun kapanisi (E1); E0: duyuru 17:30'dan once ve islem gunundeyse
ayni gun kapanisi. Cikis: giristen 1/5/20/60 islem gunu sonra. Maliyet %0,8 (duyarlilik %1,5).
Kiyas: XU100 ve evren (bist_symbols.txt + olay hisseleri) ortalamasi (evren farki).
Ayrica: duyuru gunu tepkisi (alinamayan kisim) ve duyuru oncesi 20 gun getirisi (sizinti kontrolu).
Plasebo: ayni hisse, ayni sure, rastgele giris gunu (100 cekilis).
Yatirim tavsiyesi degildir.
"""
import os
import re
import sys

import numpy as np
import pandas as pd
import yfinance as yf

CSV = "kap_devir_olaylar.csv"
MALIYET = 0.8
MALIYET_YUKSEK = 1.5
HS = [1, 5, 20, 60]
PLASEBO_N = 100
ARA_GUN = 180
RNG = np.random.default_rng(11)
GRUPLAR = ["ilk", "onay", "teklif", "muafiyet", "bitis"]


def fold(x):
    return str(x).translate(str.maketrans("İıŞşĞğÜüÖöÇç", "IiSsGgUuOoCc")).lower()


def gunle(idx):
    idx = pd.DatetimeIndex(idx)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    return idx.normalize()


def tur(m):
    if "muafiyet" in m:
        return "muafiyet"
    if any(k in m for k in ("sonlandir", "vazgec", "iptal", "sona er", "gerceklesmemesi")):
        return "bitis"
    if "onay" in m:
        return "onay"
    if any(k in m for k in ("tarihleri", "talep formu", "bilgi formu")):
        return "teklif"
    return "duyuru"


def olaylari_oku():
    d = pd.read_csv(CSV, encoding="utf-8-sig", dtype=str).fillna("")
    d["y"] = pd.to_datetime(d["yayin"], format="%d.%m.%Y %H:%M:%S", errors="coerce")
    d = d.dropna(subset=["y"])
    d["kod1"] = d["kod"].str.replace(" ", "")
    d = d[(d["kod1"] != "") & ~d["kod1"].str.contains(",")]
    d = d[d["konu"].apply(fold) != "pay alim teklifi bilgi formu"].copy()
    d["tur"] = (d["ozet"] + " " + d["ad"] + " " + d["konu"]).apply(fold).apply(tur)
    d = d.sort_values(["kod1", "y"]).reset_index(drop=True)
    kume, c, prev = [], 0, None
    for k, y in zip(d["kod1"], d["y"]):
        if prev is None or k != prev[0] or (y - prev[1]).days > ARA_GUN:
            c += 1
        kume.append(c)
        prev = (k, y)
    d["kum"] = kume
    print("kayit (tek kodlu, bilgi formu haric):", len(d), "hisse:", d["kod1"].nunique(), "teklif kumesi:", d["kum"].nunique())
    print("asama dagilimi:", d["tur"].value_counts().to_dict())
    sec = {
        "ilk": d[d["tur"].isin(["duyuru", "onay", "teklif"])],
        "onay": d[d["tur"] == "onay"],
        "teklif": d[d["tur"] == "teklif"],
        "muafiyet": d[d["tur"] == "muafiyet"],
        "bitis": d[d["tur"] == "bitis"],
    }
    out = {}
    for g, df in sec.items():
        out[g] = df.sort_values("y").groupby("kum", as_index=False).first()
        print(f"olay {g}: {len(out[g])}")
    return out


def evren_listesi(ek):
    s = set(ek)
    if os.path.exists("bist_symbols.txt"):
        with open("bist_symbols.txt", encoding="utf-8") as fh:
            for t in re.split(r"[\s,;]+", fh.read()):
                t = t.strip().upper().replace(".IS", "")
                if re.fullmatch(r"[A-Z0-9]{3,6}", t):
                    s.add(t)
    return sorted(s)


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


def satir(ad, net, fxu, fev, kume, y1, y2):
    net, fxu, fev = (np.array(v, dtype=float) for v in (net, fxu, fev))
    if len(net) < 8:
        return f"{ad:16s} n={len(net)} (az)"
    se = fev.std(ddof=1)
    t = fev.mean() / (se / np.sqrt(len(fev))) if se > 0 else 0
    df = pd.DataFrame({"k": kume, "f": fev}).groupby("k")["f"].mean()
    tk = np.nan
    if len(df) > 5 and df.std(ddof=1) > 0:
        tk = df.mean() / (df.std(ddof=1) / np.sqrt(len(df)))
    return (f"{ad:16s} n={len(net):4d} net ort {net.mean():+6.1f} med {np.median(net):+6.1f} "
            f"kaz %{100 * (net > 0).mean():2.0f} | XU100 fark {fxu.mean():+6.1f} "
            f"| evren fark {fev.mean():+6.1f} med {np.median(fev):+6.1f} t={t:4.1f} "
            f"t_kume={tk:4.1f}({len(df)}) | Y1 {np.mean(y1) if len(y1) else float('nan'):+6.1f} "
            f"Y2 {np.mean(y2) if len(y2) else float('nan'):+6.1f}")


def main():
    olay = olaylari_oku()
    hedefler = sorted(set(k for df in olay.values() for k in df["kod1"]))
    semboller = evren_listesi(hedefler)
    print("indirilecek hisse:", len(semboller), "(olay hissesi", len(hedefler), ")")
    fiyat = indir(semboller)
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

    def hazirla(df, grup):
        out = []
        for _, r in df.iterrows():
            s = r["kod1"]
            if s not in kol:
                continue
            ann = r["y"].normalize()
            if ann < gunler[0] + pd.Timedelta(days=40) or ann > gunler[-1]:
                continue
            a = int(gunler.searchsorted(ann, side="left"))
            e1 = int(gunler.searchsorted(ann, side="right"))
            if a < 25 or e1 >= len(gunler) - 1:
                continue
            saat = r["y"].hour + r["y"].minute / 60
            e0 = a if (a < len(gunler) and gunler[a] == ann and saat < 17.5) else e1
            j = kol[s]
            p_on, p_e1, p_20 = V[a - 1, j], V[e1, j], V[a - 21, j]
            tepki = (p_e1 / p_on - 1) * 100 if np.isfinite(p_on) and np.isfinite(p_e1) and p_on > 0 else np.nan
            once = (p_on / p_20 - 1) * 100 if np.isfinite(p_on) and np.isfinite(p_20) and p_20 > 0 else np.nan
            out.append(dict(s=s, j=j, y=r["y"], ann=ann, e1=e1, e0=e0, grup=grup, tepki=tepki, once=once,
                            ozet=str(r["ozet"])[:70]))
        return out

    ev = {g: hazirla(olay[g], g) for g in GRUPLAR}
    for g in GRUPLAR:
        print(f"islenen {g}: {len(ev[g])}")
    if len(ev["ilk"]) < 20:
        print("olay az, bitti")
        return

    onbellek = {}

    def evren(e, x):
        key = (e, x)
        if key not in onbellek:
            oran = V[x] / V[e] - 1
            oran = oran[np.isfinite(oran)]
            onbellek[key] = oran.mean() * 100 if len(oran) else np.nan
        return onbellek[key]

    def getiri(o, e, x, mal=MALIYET):
        if x >= len(gunler) or x <= e:
            return None
        p0, p1 = V[e, o["j"]], V[x, o["j"]]
        if not (np.isfinite(p0) and np.isfinite(p1)) or p0 <= 0:
            return None
        net = (p1 / p0 - 1) * 100 - mal
        fxu = net - ((xuv[x] / xuv[e] - 1) * 100)
        fev = net - evren(e, x)
        if not (np.isfinite(fxu) and np.isfinite(fev)):
            return None
        return net, fxu, fev

    def strateji(secim, mod, h, mal=MALIYET):
        orta = secim[len(secim) // 2]["ann"] if secim else None
        net, fxu, fev, kume, y1, y2 = [], [], [], [], [], []
        for o in sorted(secim, key=lambda z: z["ann"]):
            e = o["e0"] if mod == "E0" else o["e1"]
            g = getiri(o, e, e + h, mal)
            if g is None:
                continue
            net.append(g[0]); fxu.append(g[1]); fev.append(g[2]); kume.append(o["ann"].strftime("%Y-%m"))
            (y1 if o["ann"] <= orta else y2).append(g[2])
        return net, fxu, fev, kume, y1, y2

    def yaz(ad, secim, mod, h, mal=MALIYET):
        print(satir(ad, *strateji(secim, mod, h, mal)))

    print("\n=== 1) Asamaya gore, giris E1 (duyuru sonrasi ilk kapanis), tutma H gun ===")
    for g in GRUPLAR:
        print(f"-- {g}")
        for h in HS:
            yaz(f"{g} H{h}", ev[g], "E1", h)

    print("\n=== 2) Duyuru tepkisi ve oncesi (alinamayan / sizinti kontrolu), brut % ===")
    for g in GRUPLAR:
        tp = np.array([o["tepki"] for o in ev[g] if np.isfinite(o["tepki"])])
        on = np.array([o["once"] for o in ev[g] if np.isfinite(o["once"])])
        if len(tp) >= 5:
            print(f"{g:9s} n={len(tp):3d} tepki (onceki kapanis->E1 kapanis) ort {tp.mean():+5.1f} med {np.median(tp):+5.1f} "
                  f"| duyuru oncesi 20g ort {on.mean():+5.1f} med {np.median(on):+5.1f}")

    print("\n=== 3) E0 (ayni gun kapanisi, duyuru 17:30 oncesi) ===")
    for h in [5, 20]:
        yaz(f"ilk E0 H{h}", ev["ilk"], "E0", h)
        yaz(f"onay E0 H{h}", ev["onay"], "E0", h)

    print(f"\n=== 4) Maliyet duyarliligi %{MALIYET_YUKSEK} (ilk, onay) ===")
    for h in [5, 20, 60]:
        yaz(f"ilk H{h} m1.5", ev["ilk"], "E1", h, MALIYET_YUKSEK)
        yaz(f"onay H{h} m1.5", ev["onay"], "E1", h, MALIYET_YUKSEK)

    print("\n=== 5) Yil yil, ilk ve onay, H20 ===")
    for y in sorted(set(o["ann"].year for o in ev["ilk"])):
        yaz(f"{y} ilk", [o for o in ev["ilk"] if o["ann"].year == y], "E1", 20)
        yaz(f"{y} onay", [o for o in ev["onay"] if o["ann"].year == y], "E1", 20)

    print("\n=== 6) En iyi 5 cikarilinca (ilk ve onay, H20) ===")
    for g in ["ilk", "onay"]:
        net, fxu, fev, kume, y1, y2 = strateji(ev[g], "E1", 20)
        if len(fev) > 15:
            idx = np.argsort(fev)[:-5]
            print(satir(g + " -top5", [net[i] for i in idx], [fxu[i] for i in idx],
                        [fev[i] for i in idx], [kume[i] for i in idx], [], []))

    print("\n=== 7) Plasebo (ayni hisse ve sure, rastgele gun) ===")
    for g in ["ilk", "onay"]:
        for h in [5, 20]:
            gercek = strateji(ev[g], "E1", h)[2]
            if len(gercek) < 8:
                continue
            gm = float(np.mean(gercek))
            ort = []
            for _ in range(PLASEBO_N):
                tt = []
                for o in ev[g]:
                    ust = len(gunler) - 1 - h
                    if ust <= 61:
                        continue
                    e = int(RNG.integers(61, ust))
                    r = getiri(o, e, e + h)
                    if r is not None:
                        tt.append(r[2])
                if tt:
                    ort.append(np.mean(tt))
            ort = np.array(ort)
            print(f"{g:6s} H{h:<3d} gercek {gm:+5.1f} plasebo ort {ort.mean():+5.1f} "
                  f"(plaseboda >= gercek %{100 * (ort >= gm).mean():.0f})")

    print("\n=== 8) En iyi / en kotu 8 olay (ilk, H20, evren farki) ===")
    liste = []
    for o in ev["ilk"]:
        r = getiri(o, o["e1"], o["e1"] + 20)
        if r:
            liste.append((r[2], o))
    liste.sort(key=lambda z: z[0])
    for g, o in liste[:8] + liste[-8:]:
        print(f"{o['s']:6s} ann {o['ann'].date()} tepki {o['tepki']:+6.1f} once {o['once']:+6.1f} evren fark {g:+6.1f} | {o['ozet']}")

    sat = []
    for g in GRUPLAR:
        for o in ev[g]:
            row = dict(grup=g, hisse=o["s"], ann=o["ann"].date(), tepki=round(o["tepki"], 2) if np.isfinite(o["tepki"]) else None,
                       once20=round(o["once"], 2) if np.isfinite(o["once"]) else None, ozet=o["ozet"])
            for h in HS:
                r = getiri(o, o["e1"], o["e1"] + h)
                row[f"net_h{h}"] = None if r is None else round(r[0], 2)
                row[f"evren_fark_h{h}"] = None if r is None else round(r[2], 2)
            sat.append(row)
    pd.DataFrame(sat).to_csv("kap_devir_sonuc.csv", index=False, encoding="utf-8-sig")
    print("\nkap_devir_sonuc.csv yazildi:", len(sat), "satir")


if __name__ == "__main__":
    sys.exit(main())
