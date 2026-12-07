"""Temettü sekmesi: ilk nakit kâr payı duyurusunda al, ex-1 günü kapanışta sat (BIST).
Kaynak: kap_karpayi_olaylar.csv (geçmiş, Şubat-Temmuz) + kap_temettu_canli.json (günlük tarayıcı).
Kural: o yılın ilk nakit duyurusu, KAP brüt TL / giriş fiyatı >= %4, ex'e >= 20 gün, duyuru 10 Şub-10 Tem arası.
Giriş = duyurudan sonraki ilk işlem günü kapanışı, çıkış = ex gününden önceki işlem günü kapanışı.
Azami pozisyon = 20 günlük medyan TL hacmin %10'u. Yatırım tavsiyesi değildir."""
import json
import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(HERE, "kap_karpayi_olaylar.csv")
CANLI = os.path.join(HERE, "kap_temettu_canli.json")
PARAM = dict(verim=4.0, lead=20, adv_pct=10.0, pencere=20, canli_baslangic="2026-12-07",
             sezon_bas=(2, 10), sezon_son=(7, 10), maliyet=0.4, gecmis_gun=400)
KOLON = ["no", "yayin", "kod", "ad", "sekil", "brut_tl", "hak_teklif", "hak_kesin"]
OZET = {  # kap_karpayi_portfoy3 / likidite testleri (2022-2026 Şubat-Temmuz duyuruları, N=10 dilim, boştaki dilim XU100'de)
    "yillik": 69, "xu": 46.5, "fark": 23, "fark_pahali": 18, "fark_tavan": 14.4, "olay_yil": 28,
    "yil_yil_ustte": "her yıl XU100'ün üstünde", "mdd": "−%23 (XU100 ile benzer)", "kapasite": "≈20 milyon TL'ye kadar",
}


def _oku():
    frames = []
    if os.path.exists(CSV):
        frames.append(pd.read_csv(CSV, encoding="utf-8-sig", dtype=str)[KOLON])
    if os.path.exists(CANLI):
        with open(CANLI, encoding="utf-8") as fh:
            j = json.load(fh)
        if j:
            frames.append(pd.DataFrame(j).reindex(columns=KOLON).astype(str))
    if not frames:
        return pd.DataFrame(columns=KOLON)
    d = pd.concat(frames, ignore_index=True).drop_duplicates("no", keep="last")
    return d


def _olaylar(d):
    d = d.copy()
    d["y"] = pd.to_datetime(d["yayin"], format="%d.%m.%Y %H:%M:%S", errors="coerce")
    d["brut"] = pd.to_numeric(d["brut_tl"], errors="coerce")
    d = d.dropna(subset=["y"])
    d = d[d["sekil"].notna() & ~d["sekil"].isin(["Ödenmeyecek", "nan", ""]) & (d["brut"] > 0)]
    d = d[~d["kod"].astype(str).str.contains(",")]
    d["ex"] = pd.to_datetime(d["hak_teklif"].replace({"nan": None, "": None}).fillna(d["hak_kesin"].replace({"nan": None, "": None})),
                             errors="coerce")
    d = d.dropna(subset=["ex"])
    d["ann"] = d["y"].dt.normalize()
    d = d[d["ex"] > d["ann"]].sort_values("y")
    d["yil"] = d["y"].dt.year
    f = d.groupby(["kod", "yil"], as_index=False).first()   # yılın İLK nakit duyurusu
    f["lead"] = (f["ex"] - f["ann"]).dt.days
    return f


def _sezon(t, P):
    md = (t.month, t.day)
    return P["sezon_bas"] <= md <= P["sezon_son"]


def _bir_once_is_gunu(t):
    t = t - pd.Timedelta(days=1)
    while t.weekday() >= 5:
        t -= pd.Timedelta(days=1)
    return t


def _bir_sonra_is_gunu(t):
    t = t + pd.Timedelta(days=1)
    while t.weekday() >= 5:
        t += pd.Timedelta(days=1)
    return t


def temettu_block(close: pd.DataFrame, volume: pd.DataFrame, now=None, P: dict = PARAM):
    now = now if now is not None else pd.Timestamp.now(tz="UTC")
    ist = now.tz_convert("Europe/Istanbul")
    if pd.Timestamp(close.index[-1]).date() == ist.date() and (ist.hour, ist.minute) < (18, 40):
        close, volume = close.iloc[:-1], volume.iloc[:-1]
    dates = pd.DatetimeIndex(close.index).tz_localize(None).normalize()
    cols = {c.replace(".IS", ""): k for k, c in enumerate(close.columns)}
    C = close.to_numpy(dtype=float)
    Cf = close.ffill().to_numpy(dtype=float)
    TL = (close * volume).rolling(P["pencere"], min_periods=8).median().to_numpy()
    son = dates[-1]
    bugun = pd.Timestamp(ist.date())
    f = _olaylar(_oku())
    f = f[(f["ann"] >= bugun - pd.Timedelta(days=P["gecmis_gun"])) & (f["ann"] <= bugun)]
    canli0 = pd.Timestamp(P["canli_baslangic"])

    liste = []
    for _, r in f.iterrows():
        kod, ann, ex = r["kod"], r["ann"], r["ex"]
        e = dict(symbol=kod, name=str(r["ad"])[:70], ann=f"{ann:%Y-%m-%d}", ex=f"{ex:%Y-%m-%d}", lead=int(r["lead"]),
                 brut=float(r["brut"]), live=bool(ann >= canli0), no=str(r["no"]))
        j = cols.get(kod)
        if j is None:
            e.update(status="elenen", why="Fiyat verisi yok (listede değil)")
            liste.append(e)
            continue
        # giriş: duyuru sonrası ilk işlem günü
        i_e = int(dates.searchsorted(ann, side="right"))
        beklenen_giris = _bir_sonra_is_gunu(ann)
        if i_e < len(dates):
            e["entry_date"] = f"{dates[i_e]:%Y-%m-%d}"
            px = Cf[i_e, j]
        else:
            e["entry_date"] = f"{beklenen_giris:%Y-%m-%d}"
            px = Cf[-1, j]
            e["px_proxy"] = True
        if not np.isfinite(px) or px <= 0:
            e.update(status="elenen", why="Fiyat verisi yok")
            liste.append(e)
            continue
        e["entry_px"] = round(float(px), 4)
        verim = e["brut"] / px * 100
        e["verim"] = round(float(verim), 2)
        i_x = int(dates.searchsorted(ex, side="left")) - 1
        if int(dates.searchsorted(ex, side="left")) <= len(dates) - 1 and ex <= son:
            e["exit_date"] = f"{dates[i_x]:%Y-%m-%d}"
        else:
            e["exit_date"] = f"{_bir_once_is_gunu(ex):%Y-%m-%d}"
        # hacim ve azami pozisyon (giriş gününden önceki 20 gün medyan TL hacim)
        ia = min(i_e, len(dates)) - 1
        adv = TL[ia, j] if 0 <= ia < len(dates) else np.nan
        if np.isfinite(adv) and adv > 0:
            e["adv_mn"] = round(float(adv) / 1e6, 2)
            e["max_pos_mn"] = round(float(adv) * P["adv_pct"] / 100 / 1e6, 3)
        # süzgeç
        neden = []
        if not _sezon(ann, P):
            neden.append("Duyuru Şubat-Temmuz sezonu dışında (test edilmedi)")
        if verim < P["verim"]:
            neden.append(f"Verim %{verim:.1f} < %{P['verim']:.0f}")
        if e["lead"] < P["lead"]:
            neden.append(f"Ex'e {e['lead']} gün < {P['lead']}")
        if verim > 40:
            neden.append("Verim %40 üstü (veri hatası olabilir)")
        if neden:
            e.update(status="elenen", why="; ".join(neden))
            liste.append(e)
            continue
        # durum
        giris_oldu = i_e < len(dates)
        if not giris_oldu:
            e["status"] = "yarin"
        else:
            exit_gercek = ex <= son and i_x >= 0 and i_x < len(dates) and dates[i_x] <= son and ex <= son
            if exit_gercek and dates[i_x] <= son and (ex <= son):
                p1 = Cf[i_x, j]
                e["status"] = "kapandi"
                e["exit_px"] = round(float(p1), 4)
                e["ret"] = round(float((p1 / px - 1) * 100), 2)
                e["ret_net"] = round(float((p1 / px - 1) * 100 - 2 * P["maliyet"]), 2)
            else:
                e["status"] = "portfoyde"
                cur = Cf[-1, j]
                e["cur_px"] = round(float(cur), 4)
                e["ret"] = round(float((cur / px - 1) * 100), 2)
                e["gun"] = int(len(dates) - 1 - i_e)
        e["why"] = ""
        liste.append(e)

    sira = {"yarin": 0, "portfoyde": 1, "kapandi": 2, "elenen": 3}
    liste.sort(key=lambda e: (sira[e["status"]], -pd.Timestamp(e["ann"]).value))
    elenen = [e for e in liste if e["status"] == "elenen"]
    liste = [e for e in liste if e["status"] != "elenen"] + elenen[:60]
    kap = [e for e in liste if e["status"] == "kapandi"]
    sezon_ici = _sezon(bugun, P)
    # kapanan işlemlerin özeti (en az 5 olay)
    ozet = None
    if len(kap) >= 5:
        r = np.array([e["ret_net"] for e in kap])
        ozet = dict(n=len(kap), ort=float(r.mean()), med=float(np.median(r)), kaz=float((r > 0).mean() * 100))
    return dict(
        params=dict(verim=P["verim"], lead=P["lead"], adv_pct=P["adv_pct"], sezon="10 Şubat - 10 Temmuz duyuruları",
                    canli_baslangic=P["canli_baslangic"], maliyet=P["maliyet"]),
        data_date=f"{son:%Y-%m-%d}", sezon_ici=bool(sezon_ici),
        n_yarin=sum(e["status"] == "yarin" for e in liste), n_portfoy=sum(e["status"] == "portfoyde" for e in liste),
        n_kapandi=len(kap), n_elenen=len(elenen), kapanan_ozet=ozet, backtest=OZET,
        has_live=os.path.exists(CANLI), entries=liste,
    )
