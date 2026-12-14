"""BİRİM TESTLERİ: durum makinesi ve son tarih hesaplama (veritabanı kullanılmaz)."""

from datetime import date

import pytest

from app.hatalar import GecersizDurumGecisiHatasi, GecersizVeriHatasi
from app.kurallar import gecikmis_mi, gecis_kontrol_et, son_tarih_hesapla


@pytest.mark.parametrize("mevcut, hedef", [
    ("acik", "atandi"),
    ("acik", "duzeltildi"),          # yalnızca otomatik düzeltme bu geçişi kullanır
    ("atandi", "duzeltildi"),
    ("atandi", "atandi"),            # yeniden atama
    ("duzeltildi", "dogrulandi"),
    ("duzeltildi", "yeniden_acildi"),
    ("yeniden_acildi", "atandi"),
    ("yeniden_acildi", "duzeltildi"),  # otomatik düzeltmenin yeniden denenmesi
])
def test_izinli_gecisler_hata_vermez(mevcut, hedef):
    gecis_kontrol_et(mevcut, hedef)  # hata fırlatmazsa test geçer


@pytest.mark.parametrize("mevcut, hedef", [
    ("acik", "dogrulandi"),          # doğrulamadan önce düzeltme şart
    ("atandi", "dogrulandi"),
    ("dogrulandi", "acik"),          # kapanan bulgu değiştirilemez
    ("dogrulandi", "atandi"),
    ("yeniden_acildi", "dogrulandi"),
])
def test_izinsiz_gecisler_hata_firlatir(mevcut, hedef):
    with pytest.raises(GecersizDurumGecisiHatasi):
        gecis_kontrol_et(mevcut, hedef)


def test_bilinmeyen_durum_gecersiz_veri_hatasidir():
    with pytest.raises(GecersizVeriHatasi):
        gecis_kontrol_et("acik", "silindi")


@pytest.mark.parametrize("onem, beklenen", [
    ("kritik", date(2026, 12, 3)),
    ("yuksek", date(2026, 12, 8)),
    ("orta", date(2026, 12, 15)),
    ("dusuk", date(2026, 12, 31)),
])
def test_son_tarih_onem_derecesine_gore_hesaplanir(onem, beklenen):
    assert son_tarih_hesapla(onem, date(2026, 12, 1)) == beklenen


def test_bilinmeyen_onem_derecesi_hata_verir():
    with pytest.raises(GecersizVeriHatasi):
        son_tarih_hesapla("acil", date(2026, 12, 1))


def test_gecikmis_mi():
    bugun = date(2026, 12, 10)
    assert gecikmis_mi("2026-12-09", "atandi", bugun) is True
    assert gecikmis_mi("2026-12-10", "atandi", bugun) is False      # son gün henüz geçmedi
    assert gecikmis_mi("2026-12-01", "dogrulandi", bugun) is False  # kapalı bulgu gecikmiş sayılmaz
    assert gecikmis_mi(None, "acik", bugun) is False                # atanmamış bulgunun son tarihi yok
