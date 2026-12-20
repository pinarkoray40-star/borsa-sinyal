"""VAP / MKK hisse bazli yatirimci sayisi ve sahiplik verisi kesfi.
Amac: veriyi hangi adresten, hangi gecmis derinligiyle cekebiliriz?
Siteye ve mevcut sinyallere dokunmaz, sadece rapor basar."""
import re
import sys
import time
from urllib.parse import urljoin, urlparse

import requests

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
      "Accept-Language": "tr-TR,tr;q=0.9"}
ANAHTAR = re.compile(r"yatirimci|yatırımcı|hisse|pay-?sahip|sahiplik|takas|excel|csv|indir|download|api", re.I)

ADAYLAR = [
    "https://www.vap.org.tr",
    "https://vap.org.tr",
    "https://www.mkk.com.tr/tr/veri-analiz-platformu",
    "https://www.mkk.com.tr",
]


def al(url, **kw):
    try:
        r = requests.get(url, headers=UA, timeout=30, allow_redirects=True, **kw)
        return r
    except Exception as e:  # noqa
        print(f"  HATA {url}: {type(e).__name__}: {e}")
        return None


def sayfa_incele(url):
    print(f"\n=== {url}")
    r = al(url)
    if r is None:
        return
    print(f"  durum {r.status_code}  son adres {r.url}  boyut {len(r.text)}  tip {r.headers.get('content-type')}")
    html = r.text
    m = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
    print("  baslik:", (m.group(1).strip() if m else "-")[:120])
    linkler = set(re.findall(r'href=["\']([^"\']+)["\']', html, re.I))
    linkler = sorted({urljoin(r.url, x) for x in linkler if ANAHTAR.search(x)})
    print(f"  anahtarli baglanti {len(linkler)} (ilk 40):")
    for x in linkler[:40]:
        print("    ", x[:160])
    scriptler = sorted({urljoin(r.url, x) for x in re.findall(r'<script[^>]+src=["\']([^"\']+)["\']', html, re.I)})
    print(f"  script {len(scriptler)}")
    bulunan = set()
    for s in scriptler[:12]:
        if urlparse(s).netloc and urlparse(s).netloc != urlparse(r.url).netloc and "vap" not in s and "mkk" not in s:
            continue
        rs = al(s)
        if rs is None or rs.status_code != 200:
            continue
        for p in re.findall(r'["\'](/?(?:api|Api|API)/[A-Za-z0-9_\-/\.\{\}]+)["\']', rs.text):
            bulunan.add(p)
        for p in re.findall(r'https?://[A-Za-z0-9_\-\./]+(?:api|Api)[A-Za-z0-9_\-/\.]*', rs.text):
            bulunan.add(p)
        time.sleep(0.5)
    print(f"  JS icinde api yolu {len(bulunan)} (ilk 80):")
    for p in sorted(bulunan)[:80]:
        print("    ", p[:160])


def yahoo_kurumsal():
    print("\n=== Yahoo kurumsal oran denemesi (BIST)")
    try:
        import yfinance as yf
    except Exception as e:  # noqa
        print("  yfinance yok:", e)
        return
    for kod in ["THYAO", "ASELS", "EREGL", "KTLEV", "ASTOR"]:
        try:
            t = yf.Ticker(kod + ".IS")
            info = t.info or {}
            alan = {k: info.get(k) for k in ("heldPercentInstitutions", "heldPercentInsiders", "floatShares", "sharesOutstanding")}
            try:
                mh = t.major_holders
                mh_s = "yok" if mh is None or len(mh) == 0 else f"{len(mh)} satir"
            except Exception as e:  # noqa
                mh_s = f"hata {type(e).__name__}"
            try:
                ih = t.institutional_holders
                ih_s = "yok" if ih is None or len(ih) == 0 else f"{len(ih)} satir"
            except Exception as e:  # noqa
                ih_s = f"hata {type(e).__name__}"
            print(f"  {kod}: {alan} | major_holders {mh_s} | institutional_holders {ih_s}")
        except Exception as e:  # noqa
            print(f"  {kod}: hata {type(e).__name__}: {e}")
        time.sleep(1)


def main():
    for u in ADAYLAR:
        sayfa_incele(u)
    yahoo_kurumsal()
    print("\nBitti")


if __name__ == "__main__":
    sys.exit(main())
