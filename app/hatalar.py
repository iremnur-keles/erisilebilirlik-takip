"""Uygulamaya özel hata (istisna) sınıfları.

Her hata sınıfı, API'nin döndüreceği HTTP durum kodunu da taşır.
Böylece iş kuralları katmanı HTTP'den habersiz kalır, API katmanı
ise hatayı doğru koda çevirir.
"""


class UygulamaHatasi(Exception):
    """Tüm uygulama hatalarının ortak atası."""

    durum_kodu = 400

    def __init__(self, mesaj: str):
        super().__init__(mesaj)
        self.mesaj = mesaj


class GecersizVeriHatasi(UygulamaHatasi):
    """Eksik ya da hatalı biçimde gönderilen veri (ör. boş başlık, geçersiz URL)."""

    durum_kodu = 400


class BulunamadiHatasi(UygulamaHatasi):
    """İstenen kayıt (bulgu, kullanıcı) veritabanında yok."""

    durum_kodu = 404


class GecersizDurumGecisiHatasi(UygulamaHatasi):
    """Bulgunun mevcut durumundan istenen duruma geçmesine izin verilmiyor."""

    durum_kodu = 409


class KuralIhlaliHatasi(UygulamaHatasi):
    """Veri geçerli ama bir iş kuralı çiğneniyor (ör. kişi kendi düzeltmesini doğruluyor)."""

    durum_kodu = 422
