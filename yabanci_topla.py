"""
yabanci_topla.py - BIST hisselerinin güncel yabancı oranını her gün yabanci_oran.csv dosyasına ekler.

Kaynak: İş Yatırım hisse tarama (borsapy ile), tek istekte tüm hisseler.
Sütunlar: tarih (çekildiği gün), hisse, oran (%), hafta_baz, ay_baz (oranın 1 haftalık / 1 aylık değişimi, baz puan).
Geçmiş veri gelmez; kayıt ilk çalıştırmadan itibaren birikir. Sinyal değildir, ileride test için toplanır.
"""
import os
import sys
import time

import pandas as pd
from borsapy._providers.isyatirim_screener import get_screener_provider

DOSYA = "yabanci_oran.csv"
ASGARI_HISSE = 400     # bundan az hisse gelirse kaydetme (yarım veri)
KRITER = {"criteria_40": "oran", "criteria_44": "hafta_baz", "criteria_45": "ay_baz"}


def cek(kriter_id, alt, ust):
    """Tek kriter çeker; böylece bir kriteri boş olan hisse diğer listelerden düşmez."""
    for deneme in range(3):
        try:
            sonuc = get_screener_provider().screen(criterias=[(kriter_id, alt, ust, "False")])
            df = pd.DataFrame(sonuc)
            ad = f"criteria_{kriter_id}"
            if ad not in df.columns:
                raise RuntimeError(f"{ad} sütunu yok, gelen sütunlar: {list(df.columns)}")
            return df.drop_duplicates("symbol").set_index("symbol")[ad].rename(KRITER[ad])
        except Exception as exc:
            print(f"kriter {kriter_id}, deneme {deneme + 1}: {exc}")
            time.sleep(10 * (deneme + 1))
    return None


def main():
    oran = cek("40", "0", "100")
    if oran is None:
        sys.exit("Yabancı oranı alınamadı.")
    parcalar = [pd.to_numeric(oran, errors="coerce")]
    for kid, ad in (("44", "hafta_baz"), ("45", "ay_baz")):
        x = cek(kid, "-100000", "100000")
        parcalar.append(pd.to_numeric(x, errors="coerce") if x is not None else pd.Series(name=ad, dtype=float))
    df = pd.concat(parcalar, axis=1).dropna(subset=["oran"]).sort_index()
    df.index.name = "hisse"
    print("hisse sayısı:", len(df))
    if len(df) < ASGARI_HISSE:
        sys.exit(f"Beklenenden az hisse ({len(df)}), kaydedilmedi.")

    bugun = f"{pd.Timestamp.now(tz='Europe/Istanbul'):%Y-%m-%d}"
    yeni = df.reset_index()
    yeni.insert(0, "tarih", bugun)
    if os.path.exists(DOSYA):
        eski = pd.read_csv(DOSYA)
        eski = eski[eski["tarih"] != bugun]
        if len(eski):
            son = eski[eski["tarih"] == eski["tarih"].max()].set_index("hisse")["oran"]
            if son.sort_index().round(4).equals(df["oran"].sort_index().round(4)):
                print("Oranlar son kayıtla birebir aynı (tatil ya da henüz güncellenmemiş), eklenmedi.")
                return
        yeni = pd.concat([eski, yeni], ignore_index=True)
    yeni.to_csv(DOSYA, index=False)
    print(f"{DOSYA}: {yeni['tarih'].nunique()} gün, {len(yeni)} satır")
    print(df.sort_values("hafta_baz", ascending=False).head(10).to_string())


if __name__ == "__main__":
    main()
