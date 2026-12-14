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


def test_ana_sayfada_tarama_cubugu_var(client):
    sayfa = client.get("/").get_data(as_text=True)
    assert 'name="url"' in sayfa and "Tara" in sayfa


def test_arayuzden_tara_ve_duzelt(client, ornek_site_id):
    from app.db import ORNEK_SITE_URL
    yanit = client.post("/tara", data={"url": ORNEK_SITE_URL}, follow_redirects=True)
    sayfa = yanit.get_data(as_text=True)
    assert "7 sorun bulundu" in sayfa and "Tümünü otomatik düzelt (7)" in sayfa

    yanit = client.post("/bulgu/1/otomatik-duzelt", data={"metin": ""}, follow_redirects=True)
    assert "bulgu doğrulandı ve kapandı" in yanit.get_data(as_text=True)

    yanit = client.post(f"/site/{ornek_site_id}/tumunu-duzelt", follow_redirects=True)
    assert "6 bulgu otomatik düzeltildi" in yanit.get_data(as_text=True)

    # Örnek site sayfası düzeltilmiş halini gösterir
    ornek = client.get("/ornek-site").get_data(as_text=True)
    assert "<marquee" not in ornek and "<label for=" in ornek


def test_hatali_adres_tarandiginda_mesaj_gosterilir(client):
    yanit = client.post("/tara", data={"url": "ftp://abc"}, follow_redirects=True)
    assert "http:// veya https://" in yanit.get_data(as_text=True)


def test_demo_sifirlama(client, app):
    yanit = client.post("/demo-sifirla", follow_redirects=True)
    sayfa = yanit.get_data(as_text=True)
    assert "Demo verileri sıfırlandı" in sayfa and "Kampüs Kafe" in sayfa


def test_siteler_sayfasi_acilir(client, ornek_site_id):
    assert client.get("/siteler").status_code == 200
    assert client.get(f"/site/{ornek_site_id}").status_code == 200
    assert client.get("/site/999").status_code == 404
