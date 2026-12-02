import pandas as pd
import yfinance as yf

ORNEK = ["THYAO", "ASELS", "EREGL", "AGHOL", "KCHOL", "ASGYO", "BIMAS",
         "TUPRS"]


def main():
    for k in ORNEK:
        print("=" * 70)
        try:
            s = yf.Ticker(k + ".IS").get_shares_full(start="2019-01-01")
        except Exception as e:
            print(k, "hata:", e)
            continue
        if s is None or len(s) == 0:
            print(k, "veri yok")
            continue
        s = s[~s.index.duplicated()].dropna()
        s.index = pd.DatetimeIndex(s.index).tz_localize(None)
        degisim = int((s.diff().fillna(0) != 0).sum())
        print(f"{k}: {len(s)} kayit, {s.index[0].date()} -> "
              f"{s.index[-1].date()}, ilk {s.iloc[0]:,.0f}, "
              f"son {s.iloc[-1]:,.0f}, degisim sayisi {degisim}")
        for y, v in s.groupby(s.index.year).last().items():
            print(f"   {y}: {v:,.0f}")


if __name__ == "__main__":
    main()
