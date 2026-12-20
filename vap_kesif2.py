"""VAP kesif 2 (hizli surum): vap.org.tr JS paketlerinde veri adresi ve hisse bazli sayfa arar.
Paralel indirir, her bolumu hemen basar. Siteye ve sinyallere dokunmaz."""
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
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
VERI = re.compile(
    r"""["'`]((?:https?:)?//[^"'`\s]+|/[A-Za-z0-9_\-\./]*(?:json|csv|xlsx|data|api|graphql|query|chart|series)"""
    r"""[A-Za-z0-9_\-\./\?=&]*)["'`]""", re.I)


def al(url, sn=25):
    try:
        return requests.get(url, headers=UA, timeout=sn)
    except Exception as e:  # noqa
        print(f"  HATA {url[-70:]}: {type(e).__name__}", flush=True)
        return None


def script_tara(s):
    rs = al(s)
    if rs is None or rs.status_code != 200:
        return s, set(), set()
    t = rs.text
    rotalar, veri = set(), set()
    for m in re.findall(r'["\'`]/?([a-z0-9\-]{6,80})["\'`]', t):
        if "-" in m and ARA.search(m):
            rotalar.add(m)
    for m in VERI.findall(t):
        if len(m) < 160 and "fonts.g" not in m and "w3.org" not in m:
            veri.add(m)
    return s, rotalar, veri


def main():
    r = al(BASE, 40)
    if r is None:
        return
    html = r.text
    scriptler = sorted({urljoin(BASE, x) for x in re.findall(r'<script[^>]+src=["\']([^"\']+)["\']', html, re.I)})
    scriptler = [s for s in scriptler if "vap.org.tr" in s]
    print(f"VAP scripti: {len(scriptler)}", flush=True)

    print("\n=== bilinen sayfalar", flush=True)
    for p in SAYFALAR:
        rp = al(BASE + p, 40)
        if rp is None:
            continue
        t = rp.text
        print(f"\n{p}: durum {rp.status_code} boyut {len(t)}", flush=True)
        for m in sorted(set(VERI.findall(t)))[:15]:
            if "fonts.g" not in m and "w3.org" not in m:
                print("    veri:", m[:150], flush=True)

    rotalar, veri = set(), set()
    with ThreadPoolExecutor(max_workers=8) as ex:
        isler = [ex.submit(script_tara, s) for s in scriptler]
        for i, f in enumerate(as_completed(isler), 1):
            _, ro, ve = f.result()
            rotalar |= ro
            veri |= ve
            if i % 20 == 0:
                print(f"  script {i}/{len(scriptler)}", flush=True)
    print(f"\nAnahtarli rota adayi {len(rotalar)}:", flush=True)
    for x in sorted(rotalar)[:150]:
        print("   ", x, flush=True)
    print(f"\nVeri adresi adayi {len(veri)} (ilk 150):", flush=True)
    for x in sorted(veri)[:150]:
        print("   ", x, flush=True)
    print("\nBitti", flush=True)


if __name__ == "__main__":
    sys.exit(main())
