"""
kuyruk3.py - "Kuyruk 3" sekmesi: Kuyruk 2'nin KAPISIZ hali (portföylü canlı takip). signals.py bu dosyayı içe aktarır;
tek başına çalıştırılmaz.

Kuyruk 2 ile her şey aynıdır (Büyük Hareket sinyali, teyit %0, ertesi gün kapanış girişi, portföy değeri / 20,
işlem hacmi önceliği, 1,5 katta piramit, %25 izleyen stop, 252 gün, %0,8 maliyet); TEK FARK piyasa genişliği
kapısı yoktur: PARAM["genislik"] = None, yani genişlik düşük olsa da yeni alım yapılır.
Test (kuyruk_havuz2.py, 16 Aralık 2026): BH + işlem hacmi önceliği, kapısız: K20 yıllık +152, maks düşüş -28,
en kötü yıl +82 (kapı %40: +152, -23, +69). Geniş havuzlar (G1/G3) ve ONSEL önceliği daha iyi çıkmadı.
Canlı başlangıç 16.12.2026.
Hesap kuyruk2.kuyruk2_block ile yapılır; sadece parametre farklıdır. Kayıt tutmaz.
"""
import kuyruk2

PARAM = dict(kuyruk2.PARAM)
PARAM.update({"genislik": None, "live_from": "2026-12-16"})


def kuyruk3_block(close, volume, now=None, P: dict = PARAM):
    return kuyruk2.kuyruk2_block(close, volume, now, P)
