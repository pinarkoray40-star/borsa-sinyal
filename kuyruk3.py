"""
kuyruk3.py - "Kuyruk 3" sekmesi: Kuyruk 2'nin KAPISIZ hali + güç 60g filtresi (portföylü canlı takip). signals.py bu
dosyayı içe aktarır; tek başına çalıştırılmaz.

Kuyruk 2 ile her şey aynıdır (Büyük Hareket sinyali, teyit %0, ertesi gün kapanış girişi, portföy değeri / 20,
işlem hacmi önceliği, 1,5 katta piramit, %25 izleyen stop, 252 gün, %0,8 maliyet); İKİ FARK vardır:
  1) piyasa genişliği kapısı yoktur: PARAM["genislik"] = None, yani genişlik düşük olsa da yeni alım yapılır.
  2) güç filtresi: sinyal gününde 60 günlük gücü (kuyruk_gelistir.ozellikler "güç 60g") tüm hisselerin yüzdeliğinde
     PARAM["guc_min"] (%70) altında kalan sinyaller alınmaz (BH sinyallerinin yaklaşık %12'si).
Filtre, buyuk.sinyaller çıktısına (21 günlük bekleme uygulandıktan sonra) uygulanır; test (kuyruk_guc.py) ile aynı sıra.
Test (kuyruk_guc.py, 17 Aralık 2026, kapısız): K20 yıllık +167, maks düşüş -26, en kötü yıl +105 (filtresiz kapısız:
+152, -28, +82). Son dönemde (25.03.2024-): +122, -27 (filtresiz +110, -28). Güç 60g aynı veride bulundu (hafif bakış
yanlılığı), rastgele eleme kontrolü her ayarda geçilmedi; canlı karne ile sınanmalı.
Güç matrisi hesaplanamazsa filtre uygulanmaz ve sekmede uyarı görünür.
Canlı başlangıç 17.12.2026 (kural bu tarihte filtreli hale geldi). Hesap kuyruk2.kuyruk2_block ile yapılır. Yayınlanmış sinyaller sinyal_kaydi.csv'de kalır.
"""
import numpy as np

import buyuk as BY
import kuyruk2

PARAM = dict(kuyruk2.PARAM)
PARAM.update({"genislik": None, "live_from": "2026-12-17", "guc_min": 0.70, "kayit": "kuyruk3"})


def _guc_matrisi(close, volume):
    import kuyruk_gelistir as KG
    return np.asarray(KG.ozellikler(close, volume)["güç 60g"], dtype=float)


def kuyruk3_block(close, volume, now=None, P: dict = PARAM):
    gmin = P.get("guc_min")
    F, uyari = None, None
    if gmin is not None:
        try:
            F = _guc_matrisi(close, volume)
        except Exception as exc:
            uyari = f"güç 60g hesaplanamadı, filtre uygulanmadı ({exc})"
            print("kuyruk3:", uyari)
    sayac = {"elenen": 0}
    orig = BY.sinyaller

    def sinyaller(mask, cooldown):
        ii, jj = orig(mask, cooldown)
        if F is None:
            return ii, jj
        ki, kj = [], []
        for i, j in zip(ii, jj):
            row = F[i]
            v = row[j]
            ok = np.isfinite(row)
            p = float((row[ok] < v).mean()) if (np.isfinite(v) and ok.sum() >= 50) else np.nan
            if np.isfinite(p) and p < gmin:
                sayac["elenen"] += 1
                continue
            ki.append(i)
            kj.append(j)
        return ki, kj

    BY.sinyaller = sinyaller
    try:
        D = kuyruk2.kuyruk2_block(close, volume, now, P)
    finally:
        BY.sinyaller = orig
    if D is not None:
        D["guc"] = {"min": gmin, "elenen": sayac["elenen"], "uyari": uyari}
    return D
