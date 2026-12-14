"""SERVİS TESTLERİ: iş kuralları gerçek (geçici) bir SQLite veritabanıyla test edilir."""

from datetime import date

import pytest

from app import servis
from app.hatalar import (BulunamadiHatasi, GecersizDurumGecisiHatasi, GecersizVeriHatasi,
                         KuralIhlaliHatasi)
from conftest import GELISTIRICI_1, GELISTIRICI_2, TEST_UZMANI, YONETICI


# --- FR1: Bulgu kaydetme ve veri doğrulama ---------------------------------

def test_gecerli_bulgu_acik_durumda_kaydedilir(db, gecerli_bulgu):
    bulgu_id = servis.bulgu_olustur(db, gecerli_bulgu)
    bulgu = servis.bulgu_getir(db, bulgu_id)
    assert bulgu["durum"] == "acik"
    assert bulgu["baslik"] == gecerli_bulgu["baslik"]
    assert [h["yeni_durum"] for h in bulgu["gecmis"]] == ["acik"]


@pytest.mark.parametrize("alan, deger", [
    ("baslik", ""),
    ("baslik", "ab"),
    ("sayfa_url", "ornek.com"),
    ("wcag_kriteri", "kontrast"),
    ("onem", "acil"),
])
def test_gecersiz_bulgu_verisi_reddedilir(db, gecerli_bulgu, alan, deger):
    gecerli_bulgu[alan] = deger
    with pytest.raises(GecersizVeriHatasi):
        servis.bulgu_olustur(db, gecerli_bulgu)


def test_olmayan_bulgu_bulunamadi_hatasi_verir(db):
    with pytest.raises(BulunamadiHatasi):
        servis.bulgu_getir(db, 999)


# --- FR3: Görev atama --------------------------------------------------------

def test_atama_durumu_degistirir_ve_son_tarih_hesaplar(db, gecerli_bulgu):
    bulgu_id = servis.bulgu_olustur(db, gecerli_bulgu)  # önem: yuksek -> 7 gün
    servis.gorev_ata(db, bulgu_id, GELISTIRICI_1, bugun=date(2026, 12, 1))
    bulgu = servis.bulgu_getir(db, bulgu_id)
    assert bulgu["durum"] == "atandi"
    assert bulgu["aktif_gorev"]["atanan_id"] == GELISTIRICI_1
    assert bulgu["aktif_gorev"]["son_tarih"] == "2026-12-08"


def test_yeniden_atamada_yalnizca_son_gorev_aktif_kalir(db, gecerli_bulgu):
    bulgu_id = servis.bulgu_olustur(db, gecerli_bulgu)
    servis.gorev_ata(db, bulgu_id, GELISTIRICI_1)
    servis.gorev_ata(db, bulgu_id, GELISTIRICI_2)
    bulgu = servis.bulgu_getir(db, bulgu_id)
    assert len(bulgu["gorevler"]) == 2
    assert bulgu["aktif_gorev"]["atanan_id"] == GELISTIRICI_2


def test_gelistirici_olmayan_kisiye_atama_yapilamaz(db, gecerli_bulgu):
    bulgu_id = servis.bulgu_olustur(db, gecerli_bulgu)
    with pytest.raises(KuralIhlaliHatasi):
        servis.gorev_ata(db, bulgu_id, TEST_UZMANI)
    assert servis.bulgu_getir(db, bulgu_id)["durum"] == "acik"  # durum değişmemeli


def test_olmayan_kullaniciya_atama_yapilamaz(db, gecerli_bulgu):
    bulgu_id = servis.bulgu_olustur(db, gecerli_bulgu)
    with pytest.raises(BulunamadiHatasi):
        servis.gorev_ata(db, bulgu_id, 999)


# --- FR4-FR5: Düzeltme ve doğrulama -----------------------------------------

def _duzeltilmis_bulgu(db, veri):
    bulgu_id = servis.bulgu_olustur(db, veri)
    servis.gorev_ata(db, bulgu_id, GELISTIRICI_1)
    servis.duzeltildi_isaretle(db, bulgu_id, "alt metni eklendi")
    return bulgu_id


def test_atanmamis_bulgu_elle_duzeltildi_yapilamaz(db, gecerli_bulgu):
    bulgu_id = servis.bulgu_olustur(db, gecerli_bulgu)
    with pytest.raises(GecersizDurumGecisiHatasi):
        servis.duzeltildi_isaretle(db, bulgu_id, "düzelttim")
    assert servis.bulgu_getir(db, bulgu_id)["durum"] == "acik"


def test_duzeltme_notu_bos_olamaz(db, gecerli_bulgu):
    bulgu_id = servis.bulgu_olustur(db, gecerli_bulgu)
    servis.gorev_ata(db, bulgu_id, GELISTIRICI_1)
    with pytest.raises(GecersizVeriHatasi):
        servis.duzeltildi_isaretle(db, bulgu_id, "   ")


def test_basarili_dogrulama_bulguyu_kapatir(db, gecerli_bulgu):
    bulgu_id = _duzeltilmis_bulgu(db, gecerli_bulgu)
    servis.dogrula(db, bulgu_id, TEST_UZMANI, "basarili")
    bulgu = servis.bulgu_getir(db, bulgu_id)
    assert bulgu["durum"] == "dogrulandi"
    assert bulgu["dogrulamalar"][0]["sonuc"] == "basarili"
    assert [h["yeni_durum"] for h in bulgu["gecmis"]] == ["acik", "atandi", "duzeltildi", "dogrulandi"]


def test_basarisiz_dogrulama_bulguyu_yeniden_acar(db, gecerli_bulgu):
    bulgu_id = _duzeltilmis_bulgu(db, gecerli_bulgu)
    servis.dogrula(db, bulgu_id, TEST_UZMANI, "basarisiz", "Alt metin hâlâ 'resim' yazıyor")
    assert servis.bulgu_getir(db, bulgu_id)["durum"] == "yeniden_acildi"
    # yeniden açılan bulgu tekrar atanabilir
    servis.gorev_ata(db, bulgu_id, GELISTIRICI_2)
    assert servis.bulgu_getir(db, bulgu_id)["durum"] == "atandi"


def test_basarisiz_dogrulamada_aciklama_zorunlu(db, gecerli_bulgu):
    bulgu_id = _duzeltilmis_bulgu(db, gecerli_bulgu)
    with pytest.raises(GecersizVeriHatasi):
        servis.dogrula(db, bulgu_id, TEST_UZMANI, "basarisiz", "")


def test_duzelten_kisi_kendi_isini_dogrulayamaz(db, gecerli_bulgu):
    bulgu_id = _duzeltilmis_bulgu(db, gecerli_bulgu)
    with pytest.raises(KuralIhlaliHatasi):
        servis.dogrula(db, bulgu_id, GELISTIRICI_1, "basarili")
    assert servis.bulgu_getir(db, bulgu_id)["dogrulamalar"] == []  # kayıt eklenmemeli


def test_duzeltilmemis_bulgu_dogrulanamaz(db, gecerli_bulgu):
    bulgu_id = servis.bulgu_olustur(db, gecerli_bulgu)
    with pytest.raises(GecersizDurumGecisiHatasi):
        servis.dogrula(db, bulgu_id, YONETICI, "basarili")


def test_kapanmis_bulgu_yeniden_atanamaz(db, gecerli_bulgu):
    bulgu_id = _duzeltilmis_bulgu(db, gecerli_bulgu)
    servis.dogrula(db, bulgu_id, TEST_UZMANI, "basarili")
    with pytest.raises(GecersizDurumGecisiHatasi):
        servis.gorev_ata(db, bulgu_id, GELISTIRICI_2)


# --- FR2: Listeleme, filtreleme ve sıralama ---------------------------------

def test_liste_onem_sirasina_gore_siralanir_ve_filtrelenir(db, gecerli_bulgu):
    for onem in ["dusuk", "kritik", "orta"]:
        servis.bulgu_olustur(db, {**gecerli_bulgu, "onem": onem})
    assert [b["onem"] for b in servis.bulgulari_listele(db)] == ["kritik", "orta", "dusuk"]
    assert [b["onem"] for b in servis.bulgulari_listele(db, onem="orta")] == ["orta"]


def test_gecersiz_filtre_hata_verir(db):
    with pytest.raises(GecersizVeriHatasi):
        servis.bulgulari_listele(db, durum="kayip")


# --- FR6: İstatistik ---------------------------------------------------------

def test_istatistik_gecikmis_ve_kapali_bulgulari_sayar(db, gecerli_bulgu):
    gecikmis = servis.bulgu_olustur(db, gecerli_bulgu)
    servis.gorev_ata(db, gecikmis, GELISTIRICI_1, son_tarih="2026-01-01")
    kapali = _duzeltilmis_bulgu(db, gecerli_bulgu)
    servis.dogrula(db, kapali, TEST_UZMANI, "basarili")
    servis.bulgu_olustur(db, gecerli_bulgu)

    ist = servis.istatistik(db, bugun=date(2026, 12, 1))
    assert ist["toplam"] == 3
    assert ist["acik"] == 2
    assert ist["kapali"] == 1
    assert ist["gecikmis"] == 1
    assert ist["ortalama_cozum_suresi_gun"] is not None
