"""WEB ARAYÜZÜ TESTLERİ: sayfaların açıldığı ve formların çalıştığı kontrol edilir."""

from conftest import GELISTIRICI_1


def test_ana_sayfa_acilir(client):
    yanit = client.get("/")
    assert yanit.status_code == 200
    assert "Bulgular" in yanit.get_data(as_text=True)


def test_formdan_bulgu_eklenir_ve_detaya_yonlendirilir(client, gecerli_bulgu):
    yanit = client.post("/bulgu/yeni", data=gecerli_bulgu, follow_redirects=True)
    sayfa = yanit.get_data(as_text=True)
    assert yanit.status_code == 200
    assert "Bulgu kaydedildi" in sayfa
    assert gecerli_bulgu["baslik"] in sayfa


def test_hatali_form_400_ve_hata_mesaji_gosterir(client, gecerli_bulgu):
    gecerli_bulgu["sayfa_url"] = "ornek"
    yanit = client.post("/bulgu/yeni", data=gecerli_bulgu)
    assert yanit.status_code == 400
    assert "http://" in yanit.get_data(as_text=True)


def test_formdan_atama_yapilir(client, gecerli_bulgu):
    client.post("/bulgu/yeni", data=gecerli_bulgu)
    yanit = client.post("/bulgu/1/ata", data={"atanan_id": GELISTIRICI_1}, follow_redirects=True)
    assert "Görev atandı" in yanit.get_data(as_text=True)


def test_olmayan_bulgu_sayfasi_404(client):
    assert client.get("/bulgu/999").status_code == 404


def test_istatistik_ve_ornek_site_acilir(client):
    assert client.get("/istatistik").status_code == 200
    assert client.get("/ornek-site").status_code == 200
