"""KAP 'Pay Alim Satim Bildirimi' (MKK kisi/kurum) PDF eki kesfi.
Amac: detay sayfasinda ek (PDF) baglantisi var mi, Actions'tan indirilebiliyor mu,
metin cikiyor mu, icinde alim/satim, adet, fiyat, kisi, gorev nasil yaziyor.
kap_probe2.py ayni klasorde olmali. Yatirim tavsiyesi degildir."""
import functools
import html
import io
import re
import time
from datetime import date, timedelta

import requests

import kap_probe2 as kp

print = functools.partial(print, flush=True)

GUNLER = ["2026-11-10", "2026-11-11", "2026-10-14", "2026-05-12"]
HEDEF = 10  # incelenecek kayit sayisi


def duz(h):
    h = re.sub(r"(?is)<(script|style).*?</\1>", " ", h)
    h = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d)>", "\n", h)
    h = re.sub(r"<[^>]+>", " ", h)
    h = html.unescape(h)
    sat = [re.sub(r"\s+", " ", x).strip() for x in h.split("\n")]
    return [x for x in sat if x]


def pdf_metin(b):
    try:
        from pypdf import PdfReader
    except Exception as e:  # noqa: BLE001
        return f"(pypdf yok: {e})"
    try:
        rd = PdfReader(io.BytesIO(b))
        return "\n".join((p.extract_text() or "") for p in rd.pages)
    except Exception as e:  # noqa: BLE001
        return f"(pdf okunamadi: {e})"


def main():
    s = requests.Session()
    s.headers.update({"User-Agent": kp.UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    try:
        s.get(kp.PAGE_URL, timeout=30)
    except Exception as e:  # noqa: BLE001
        print("sayfa hata", e)

    secilen = []
    for iso in GUNLER:
        time.sleep(1.5)
        junk = []
        data = None
        for deneme in range(1, 5):
            data = kp.fetch_window(s, iso, iso, junk)
            if data is not None:
                break
            time.sleep(20 * deneme if "429" in (junk[-1] if junk else "") else 3 * deneme)
        if data is None:
            print(iso, "alinamadi")
            continue
        pas = [r for r in data if kp.norm(r.get("subject", "")) == "pay alim satim bildirimi"]
        print(f"{iso}: {len(data)} kayit, pay alim satim {len(pas)}")
        kodsuz = [r for r in pas if not str(r.get("stockCodes") or "").strip()]
        kodlu = [r for r in pas if str(r.get("stockCodes") or "").strip()]
        secilen += kodsuz[:3] + kodlu[:1]
    secilen = secilen[:HEDEF]

    for r in secilen:
        idx = r["disclosureIndex"]
        print(f"\n=== {idx} kod='{r.get('stockCodes')}' {r.get('publishDate')} {r.get('kapTitle')} ===")
        time.sleep(1.5)
        try:
            resp = s.get(f"https://www.kap.org.tr/tr/Bildirim/{idx}", timeout=40)
        except Exception as e:  # noqa: BLE001
            print("hata", e)
            continue
        print("HTTP", resp.status_code, len(resp.content), "bayt")
        if resp.status_code != 200:
            continue
        ham = resp.text
        for x in duz(ham)[:25]:
            print("  ", x[:200])
        # ek baglantilari
        linkler = set()
        for m in re.finditer(r'(?i)(?:href|src|data-url)\s*=\s*["\']([^"\']+)["\']', ham):
            u = m.group(1)
            if re.search(r"(?i)pdf|attach|ek|download|file|Bildirim/\d+|api", u) and not u.endswith((".css", ".js", ".png", ".svg", ".ico", ".woff2")):
                linkler.add(u)
        for m in re.finditer(r'(?i)["\'](/[^"\']*(?:pdf|attachment|download|file)[^"\']*)["\']', ham):
            linkler.add(m.group(1))
        print("  EK ADAYLARI:")
        for u in sorted(linkler)[:25]:
            print("   -", u[:200])
        # olasi adresler
        adaylar = [f"https://www.kap.org.tr/tr/api/BildirimPdf/{idx}",
                   f"https://www.kap.org.tr/tr/BildirimPdf/{idx}"]
        for u in sorted(linkler):
            if re.search(r"(?i)pdf|attachment|download", u):
                adaylar.append(u if u.startswith("http") else "https://www.kap.org.tr" + u)
        gor = set()
        for u in adaylar[:6]:
            if u in gor:
                continue
            gor.add(u)
            time.sleep(1.2)
            try:
                rr = s.get(u, timeout=40)
            except Exception as e:  # noqa: BLE001
                print("  GET", u[:120], "hata", e)
                continue
            ct = rr.headers.get("content-type", "")
            print(f"  GET {u[:120]} -> {rr.status_code} {ct} {len(rr.content)} bayt")
            if rr.status_code == 200 and (b"%PDF" in rr.content[:8] or "pdf" in ct.lower()):
                t = pdf_metin(rr.content)
                print("  PDF METIN (ilk 40 satir):")
                for x in t.splitlines()[:40]:
                    print("    |", x[:200])
                break


if __name__ == "__main__":
    main()
