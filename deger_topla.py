import time

import pandas as pd
import yfinance as yf

from tavan_aday import sembol_oku


def main():
    semboller = sembol_oku()
    satirlar = []
    for i, s in enumerate(semboller, 1):
        kod = s.replace(".IS", "")
        hisse = None
        for deneme in range(3):
            try:
                info = yf.Ticker(s).info
                hisse = info.get("sharesOutstanding") or info.get(
                    "impliedSharesOutstanding")
                satirlar.append({
                    "kod": kod,
                    "hisse": hisse,
                    "float": info.get("floatShares"),
                    "pd_yahoo": info.get("marketCap"),
                })
                break
            except Exception as e:
                time.sleep(2 * (deneme + 1))
                if deneme == 2:
                    print("hata", kod, e, flush=True)
        if i % 50 == 0:
            print(f"{i}/{len(semboller)}", flush=True)
        time.sleep(0.2)
    df = pd.DataFrame(satirlar)
    df.to_csv("deger_hisse.csv", index=False)
    print("toplam:", len(df), "hisse sayisi dolu:", df["hisse"].notna().sum())
    print(df.head(10).to_string())


if __name__ == "__main__":
    main()
