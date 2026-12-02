import glob

import pandas as pd
import yfinance as yf

ORNEK = ["THYAO", "ASELS", "EREGL", "BIMAS", "TUPRS", "AKBNK"]


def main():
    kal = pd.read_csv(glob.glob("**/kalemler.csv", recursive=True)[0], dtype=str)
    b = pd.read_csv(glob.glob("**/bilanco.csv.gz", recursive=True)[0],
                    dtype={"kalem": str})
    b["deger"] = pd.to_numeric(b["deger"], errors="coerce")
    print("kalemler.csv kolonlar:", list(kal.columns))
    print(kal.head(5).to_string())

    kodlar = set(b["kalem"].unique())
    kod_kol = max(kal.columns, key=lambda c: len(set(kal[c].dropna()) & kodlar))
    print("kod kolonu:", kod_kol)

    mask = pd.Series(False, index=kal.index)
    for c in kal.columns:
        if c == kod_kol:
            continue
        mask |= kal[c].fillna("").str.contains("sermaye|sermayesi", case=False)
    aday = kal[mask]
    print("=" * 80)
    print("SERMAYE iceren kalemler:")
    print(aday.to_string())
    aday_kodlar = list(aday[kod_kol])

    print("=" * 80)
    son = b.groupby("kod")[["yil", "ay"]].max()
    for k in ORNEK:
        if k not in son.index:
            print(k, "bilancoda yok")
            continue
        y, a = son.loc[k]
        s = b[(b["kod"] == k) & (b["yil"] == y) & (b["ay"] == a)]
        print(f"{k} donem {y}/{a}")
        for kd in aday_kodlar + ["2N", "3L"]:
            v = s.loc[s["kalem"] == kd, "deger"]
            if len(v):
                print(f"   {kd}: {v.iloc[-1]:,.0f}")
        try:
            t = yf.Ticker(k + ".IS")
            info = t.info
            px = t.history(period="5d")["Close"].iloc[-1]
            print(f"   yahoo: hisse sayisi {info.get('sharesOutstanding')}"
                  f"  piyasa degeri {info.get('marketCap')}  fiyat {px:.2f}")
        except Exception as e:
            print("   yahoo hata:", e)

    print("=" * 80)
    print("KAPSAMA (son donemi olan hisse sayisi, aday kodlar):")
    for kd in aday_kodlar:
        n = b[b["kalem"] == kd]["kod"].nunique()
        print(f"   {kd}: {n} hisse")


if __name__ == "__main__":
    main()
