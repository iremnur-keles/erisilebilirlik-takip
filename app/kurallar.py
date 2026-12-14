"""İş kuralları: önem dereceleri, durumlar ve durum geçiş makinesi.

Bu modül veritabanına ve Flask'a bağımlı değildir; bu yüzden
birim testleriyle tek başına test edilebilir.
"""

import re
from datetime import date, timedelta

from .hatalar import GecersizDurumGecisiHatasi, GecersizVeriHatasi

# --- Önem dereceleri -------------------------------------------------------
# "sira": listelemede öncelik sırası (1 = en acil)
# "cozum_suresi_gun": görev atanınca önerilen son tarih kaç gün sonra olacak
ONEM_DERECELERI = {
    "kritik": {"etiket": "Kritik", "sira": 1, "cozum_suresi_gun": 2},
    "yuksek": {"etiket": "Yüksek", "sira": 2, "cozum_suresi_gun": 7},
    "orta": {"etiket": "Orta", "sira": 3, "cozum_suresi_gun": 14},
    "dusuk": {"etiket": "Düşük", "sira": 4, "cozum_suresi_gun": 30},
}

# --- Durumlar ---------------------------------------------------------------
DURUMLAR = {
    "acik": "Açık",
    "atandi": "Atandı",
    "duzeltildi": "Düzeltildi",
    "dogrulandi": "Doğrulandı",
    "yeniden_acildi": "Yeniden Açıldı",
}

# Durum makinesi: her durumdan hangi durumlara geçilebileceği.
# "atandi" -> "atandi" geçişi, görevin başka birine yeniden atanmasıdır.
# "acik"/"yeniden_acildi" -> "duzeltildi" geçişi yalnızca sistemin OTOMATİK
# düzeltmesi içindir; elle düzeltme için bulgunun önce atanmış olması gerekir
# (bu ek kural servis.duzeltildi_isaretle içinde kontrol edilir).
IZINLI_GECISLER = {
    "acik": {"atandi", "duzeltildi"},
    "atandi": {"atandi", "duzeltildi"},
    "duzeltildi": {"dogrulandi", "yeniden_acildi"},
    "yeniden_acildi": {"atandi", "duzeltildi"},
    "dogrulandi": set(),  # son durum: kapanmış bulgu değiştirilemez
}

KAPALI_DURUMLAR = {"dogrulandi"}

ROLLER = {
    "test_uzmani": "Test Uzmanı",
    "gelistirici": "Geliştirici",
    "yonetici": "Proje Yöneticisi",
}

DOGRULAMA_SONUCLARI = {"basarili": "Başarılı", "basarisiz": "Başarısız"}

# Sık karşılaşılan WCAG 2.2 başarı kriterleri (form listesinde gösterilir).
WCAG_KRITERLERI = {
    "1.1.1": "Metin Dışı İçerik (alternatif metin)",
    "1.3.1": "Bilgi ve İlişkiler",
    "1.4.3": "Kontrast (Minimum)",
    "1.4.4": "Metni Yeniden Boyutlandırma",
    "1.4.11": "Metin Dışı Kontrast",
    "2.1.1": "Klavye",
    "2.2.2": "Duraklatma, Durdurma, Gizleme",
    "2.4.1": "Blokları Atlama",
    "2.4.4": "Bağlantı Amacı",
    "2.4.7": "Görünür Odak",
    "3.1.1": "Sayfanın Dili",
    "3.3.2": "Etiketler veya Talimatlar",
    "4.1.2": "Ad, Rol, Değer",
}

WCAG_DESENI = re.compile(r"^[1-4]\.\d{1,2}\.\d{1,2}$")


def gecis_kontrol_et(mevcut: str, hedef: str) -> None:
    """Geçiş kurala uygun değilse GecersizDurumGecisiHatasi fırlatır."""
    if hedef not in DURUMLAR:
        raise GecersizVeriHatasi(f"Bilinmeyen durum: '{hedef}'.")
    if hedef not in IZINLI_GECISLER.get(mevcut, set()):
        raise GecersizDurumGecisiHatasi(
            f"'{DURUMLAR.get(mevcut, mevcut)}' durumundaki bir bulgu "
            f"'{DURUMLAR[hedef]}' durumuna geçirilemez."
        )


def son_tarih_hesapla(onem: str, baslangic: date) -> date:
    """Önem derecesine göre önerilen çözüm son tarihini döndürür."""
    if onem not in ONEM_DERECELERI:
        raise GecersizVeriHatasi(f"Bilinmeyen önem derecesi: '{onem}'.")
    return baslangic + timedelta(days=ONEM_DERECELERI[onem]["cozum_suresi_gun"])


def gecikmis_mi(son_tarih: str | None, durum: str, bugun: date) -> bool:
    """Bulgu kapanmamışsa ve son tarihi geçtiyse True döner."""
    if not son_tarih or durum in KAPALI_DURUMLAR:
        return False
    return date.fromisoformat(son_tarih) < bugun
