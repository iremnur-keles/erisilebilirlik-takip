"""SERVİS TESTLERİ: site tarama, otomatik düzeltme ve otomatik doğrulama (geçici veritabanı ve dosya)."""

import pytest

from app import servis
from app.hatalar import GecersizDurumGecisiHatasi, GecersizVeriHatasi, KuralIhlaliHatasi
from conftest import GELISTIRICI_1


def _bulgu(db, site_id, kural):
    return next(b for b in servis.bulgulari_listele(db, site_id=site_id) if b["kural_kodu"] == kural)


def test_tarama_sorunlari_bulgu_olarak_kaydeder(db, ornek_site_id):
    sonuc = servis.site_tara(db, ornek_site_id)
    assert sonuc == {"site_id": ornek_site_id, "bulunan": 7, "yeni_bulgu": 7, "puan": 30}
    bulgular = servis.bulgulari_listele(db, site_id=ornek_site_id)
    assert {b["kaynak"] for b in bulgular} == {"tarama"}
    assert bulgular[0]["onem"] == "kritik"            # en acil olan en üstte


def test_ikinci_tarama_mukerrer_bulgu_olusturmaz(db, ornek_site_id):
    servis.site_tara(db, ornek_site_id)
    sonuc = servis.site_tara(db, ornek_site_id)
    assert sonuc["yeni_bulgu"] == 0
    assert len(servis.bulgulari_listele(db, site_id=ornek_site_id)) == 7
    assert len(servis.site_getir(db, ornek_site_id)["taramalar"]) == 2


def test_otomatik_duzeltme_siteyi_degistirir_ve_bulguyu_kapatir(db, ornek_site_id):
    servis.site_tara(db, ornek_site_id)
    bulgu = _bulgu(db, ornek_site_id, "img-alt")

    sonuc = servis.otomatik_duzelt(db, bulgu["id"], "Bu haftanın menüsü")

    assert sonuc["dogrulama"] == "basarili"
    detay = servis.bulgu_getir(db, bulgu["id"])
    assert detay["durum"] == "dogrulandi"
    assert [h["yeni_durum"] for h in detay["gecmis"]] == ["acik", "duzeltildi", "dogrulandi"]
    assert detay["dogrulamalar"][0]["yontem"] == "otomatik"
    site = servis.site_getir(db, ornek_site_id)
    assert 'alt="Bu haftanın menüsü"' in servis.site_kaynagini_oku(site)
    assert site["son_tarama"]["puan"] == 40           # 30 + görselin cezası (10)


def test_tumunu_duzelt_puani_100_yapar(db, ornek_site_id):
    servis.site_tara(db, ornek_site_id)
    sonuc = servis.tumunu_duzelt(db, ornek_site_id)
    assert sonuc == {"duzeltilen": 7, "basarisiz": 0}
    assert servis.site_tara(db, ornek_site_id) == {
        "site_id": ornek_site_id, "bulunan": 0, "yeni_bulgu": 0, "puan": 100}
    assert servis.istatistik(db)["otomatik_duzeltilen"] == 7


def test_kapanmis_bulgu_tekrar_otomatik_duzeltilemez(db, ornek_site_id):
    servis.site_tara(db, ornek_site_id)
    bulgu = _bulgu(db, ornek_site_id, "hareketli")
    servis.otomatik_duzelt(db, bulgu["id"])
    with pytest.raises(GecersizDurumGecisiHatasi):
        servis.otomatik_duzelt(db, bulgu["id"])


def test_atanmis_tarama_bulgusu_da_otomatik_duzeltilebilir(db, ornek_site_id):
    servis.site_tara(db, ornek_site_id)
    bulgu = _bulgu(db, ornek_site_id, "baglanti-metni")
    servis.gorev_ata(db, bulgu["id"], GELISTIRICI_1)
    servis.otomatik_duzelt(db, bulgu["id"])
    detay = servis.bulgu_getir(db, bulgu["id"])
    assert detay["durum"] == "dogrulandi"
    assert "otomatik düzeltildi" in detay["aktif_gorev"]["duzeltme_notu"]


def test_elle_duzeltilmeyen_bulgu_otomatik_dogrulamada_yeniden_acilir(db, ornek_site_id):
    """Geliştirici 'düzelttim' der ama kodu değiştirmezse sistem bunu yakalar."""
    servis.site_tara(db, ornek_site_id)
    bulgu = _bulgu(db, ornek_site_id, "hareketli")
    servis.gorev_ata(db, bulgu["id"], GELISTIRICI_1)
    servis.duzeltildi_isaretle(db, bulgu["id"], "Düzelttim")       # ama dosyada değişiklik yok

    assert servis.otomatik_dogrula(db, bulgu["id"])["dogrulama"] == "basarisiz"
    assert servis.bulgu_getir(db, bulgu["id"])["durum"] == "yeniden_acildi"


def test_dis_site_taranir_ama_otomatik_duzeltilemez(db, monkeypatch, dis_site_html):
    monkeypatch.setattr(servis, "sayfa_indir", lambda url: dis_site_html)
    sonuc = servis.url_tara(db, "belediye.example.com")       # https:// kendiliğinden eklenir
    assert sonuc["bulunan"] == 2                               # lang + img-alt
    bulgu = _bulgu(db, sonuc["site_id"], "img-alt")
    assert bulgu["sayfa_url"] == "https://belediye.example.com"
    with pytest.raises(KuralIhlaliHatasi):
        servis.otomatik_duzelt(db, bulgu["id"])


def test_acilamayan_site_kaydedilmez(db, monkeypatch):
    def hata(url):
        raise GecersizVeriHatasi("Sayfaya bağlanılamadı.")
    monkeypatch.setattr(servis, "sayfa_indir", hata)
    with pytest.raises(GecersizVeriHatasi):
        servis.url_tara(db, "https://olmayan-site.example")
    assert servis.siteleri_listele(db) == []


def test_gecersiz_adres_reddedilir(db):
    with pytest.raises(GecersizVeriHatasi):
        servis.url_tara(db, "")


def test_elle_girilen_bulgu_otomatik_duzeltilemez(db, gecerli_bulgu):
    bulgu_id = servis.bulgu_olustur(db, gecerli_bulgu)
    with pytest.raises(KuralIhlaliHatasi):
        servis.otomatik_duzelt(db, bulgu_id)
