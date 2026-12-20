"""VAP kesif 2: vap.org.tr JS paketlerinde veri adresi ve hisse bazli sayfa arar.
Sadece rapor basar, siteye ve sinyallere dokunmaz."""
import re
import sys
import time
from urllib.parse import urljoin

import requests

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
      "Accept-Language": "tr-TR,tr;q=0.9"}
BASE = "https://www.vap.org.tr/"
SAYFALAR = [
    "illere-gore-yatirimci-sayilari",
    "pay-senedi-yabanci-yatirimci-sayilari-ilk-10-ulke",
    "portfoy-dilimi-bazinda-yatirimci-sayilari",
    "uyruk-bazinda-yatirimci-sayilari",
    "yas-gruplari-bazinda-yatirimci-sayilari",
]
ARA = re.compile(r"hisse|pay-?senedi|sahiplik|takas|saklama|yatirimci-sayi|yatırımcı", re.I)
VERI = re.compile(r"""["'`]((?:https?:)?//[^"'`\s]+|/[A-Za-z0-9_\-\./]*(?:json|csv|xlsx|data|api|graphql|query|chart|series)[A-Za-z0-9_\-\./\?=&]*)["'`]""", re.I)


def al(url):
    try:
        return requests.get(url, headers=UA, timeout=40)
    except Exception as e:  # noqa
        print(f"  HATA {url}: {type(e).__name__}: {e}")
        return None


def main():
    r = al(BASE)
    if r is None:
        return
    html = r.text
    scriptler = sorted({urljoin(BASE, x) for x in re.findall(r'<script[^>]+src=["\']([^"\']+)["\']', html, re.I)})
    scriptler = [s for s in scriptler if "vap.org.tr" in s or s.startswith(BASE)]
    print(f"VAP scripti: {len(scriptler)}")
    rotalar, veri = set(), set()
    for i, s in enumerate(scriptler, 1):
        rs = al(s)
        if rs is None or rs.status_code != 200:
            continue
        t = rs.text
        for m in re.findall(r'["\'`]/?([a-z0-9\-]{6,80})["\'`]', t):
            if "-" in m and ARA.search(m):
                rotalar.add(m)
        for m in VERI.findall(t):
            if len(m) < 160 and "fonts.g" not in m and "w3.org" not in m:
                veri.add(m)
        time.sleep(0.3)
    print(f"\nAnahtarli rota adayi {len(rotalar)}:")
    for x in sorted(rotalar)[:120]:
        print("   ", x)
    print(f"\nVeri adresi adayi {len(veri)} (ilk 120):")
    for x in sorted(veri)[:120]:
        print("   ", x)

    print("\n=== bilinen sayfalar")
    for p in SAYFALAR:
        rp = al(BASE + p)
        if rp is None:
            continue
        t = rp.text
        print(f"\n{p}: durum {rp.status_code} boyut {len(t)}")
        for m in sorted(set(VERI.findall(t)))[:15]:
            if "fonts.g" not in m and "w3.org" not in m:
                print("    veri:", m[:150])
        for m in sorted(set(re.findall(r'href=["\']([^"\']+)["\']', t)))[:0]:
            print(m)
    print("\nBitti")


if __name__ == "__main__":
    sys.exit(main())
