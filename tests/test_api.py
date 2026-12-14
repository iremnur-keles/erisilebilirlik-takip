"""ENTEGRASYON TESTLERİ: HTTP isteği -> API -> servis -> veritabanı zinciri birlikte test edilir."""

from conftest import GELISTIRICI_1, TEST_UZMANI


def _bulgu_ekle(client, veri):
    yanit = client.post("/api/bulgular", json=veri)
    assert yanit.status_code == 201
    return yanit.get_json()["id"]


def test_bulgu_ekleme_201_dondurur(client, gecerli_bulgu):
    yanit = client.post("/api/bulgular", json=gecerli_bulgu)
    assert yanit.status_code == 201
    veri = yanit.get_json()
    assert veri["durum"] == "acik"
    assert veri["wcag_kriteri"] == "1.1.1"


def test_eksik_alanla_bulgu_ekleme_400_ve_hata_mesaji(client):
    yanit = client.post("/api/bulgular", json={"baslik": "x"})
    assert yanit.status_code == 400
    assert "hata" in yanit.get_json()


def test_json_olmayan_govde_400_dondurur(client):
    yanit = client.post("/api/bulgular", data="duz metin", content_type="text/plain")
    assert yanit.status_code == 400


def test_olmayan_bulgu_404_dondurur(client):
    yanit = client.get("/api/bulgular/12345")
    assert yanit.status_code == 404
    assert "bulunamadı" in yanit.get_json()["hata"]


def test_izinsiz_durum_gecisi_409_dondurur(client, gecerli_bulgu):
    bulgu_id = _bulgu_ekle(client, gecerli_bulgu)
    # Açık bulguyu atamadan doğrudan doğrulamaya çalış
    yanit = client.post(f"/api/bulgular/{bulgu_id}/dogrulama",
                        json={"dogrulayan_id": TEST_UZMANI, "sonuc": "basarili"})
    assert yanit.status_code == 409


def test_kural_ihlali_422_dondurur(client, gecerli_bulgu):
    bulgu_id = _bulgu_ekle(client, gecerli_bulgu)
    yanit = client.post(f"/api/bulgular/{bulgu_id}/gorev", json={"atanan_id": TEST_UZMANI})
    assert yanit.status_code == 422


def test_bulgunun_tam_yasam_dongusu(client, gecerli_bulgu):
    """Bulgu -> görev -> düzeltme -> doğrulama akışının uçtan uca testi."""
    bulgu_id = _bulgu_ekle(client, gecerli_bulgu)

    yanit = client.post(f"/api/bulgular/{bulgu_id}/gorev", json={"atanan_id": GELISTIRICI_1})
    assert yanit.status_code == 200 and yanit.get_json()["durum"] == "atandi"

    yanit = client.post(f"/api/bulgular/{bulgu_id}/duzeltildi",
                        json={"duzeltme_notu": "alt=\"Üniversite logosu\" eklendi"})
    assert yanit.get_json()["durum"] == "duzeltildi"

    yanit = client.post(f"/api/bulgular/{bulgu_id}/dogrulama",
                        json={"dogrulayan_id": TEST_UZMANI, "sonuc": "basarili"})
    assert yanit.get_json()["durum"] == "dogrulandi"

    ist = client.get("/api/istatistik").get_json()
    assert ist["kapali"] == 1


def test_listeleme_filtresi(client, gecerli_bulgu):
    _bulgu_ekle(client, {**gecerli_bulgu, "onem": "kritik"})
    _bulgu_ekle(client, {**gecerli_bulgu, "onem": "dusuk"})
    yanit = client.get("/api/bulgular?onem=kritik")
    assert [b["onem"] for b in yanit.get_json()] == ["kritik"]
    assert client.get("/api/bulgular?onem=hatali").status_code == 400


# --- Tarama ve otomatik düzeltme API'si ---------------------------------------

def test_api_ile_tara_duzelt_dogrula(client, app, ornek_site_id):
    yanit = client.post(f"/api/siteler/{ornek_site_id}/tara")
    assert yanit.status_code == 200 and yanit.get_json()["bulunan"] == 7

    bulgular = client.get(f"/api/bulgular?site_id={ornek_site_id}").get_json()
    hedef = next(b for b in bulgular if b["kural_kodu"] == "kontrast")
    yanit = client.post(f"/api/bulgular/{hedef['id']}/otomatik-duzelt", json={})
    assert yanit.status_code == 200
    assert yanit.get_json()["durum"] == "dogrulandi"

    # Kapanmış bulguyu tekrar düzeltmeye çalışmak 409 döner
    assert client.post(f"/api/bulgular/{hedef['id']}/otomatik-duzelt").status_code == 409

    yanit = client.post(f"/api/siteler/{ornek_site_id}/tumunu-duzelt")
    assert yanit.get_json() == {"duzeltilen": 6, "basarisiz": 0}
    assert client.get(f"/api/siteler/{ornek_site_id}").get_json()["son_tarama"]["puan"] == 100


def test_api_gecersiz_adres_400(client):
    yanit = client.post("/api/siteler/tara", json={"url": "ftp://abc"})
    assert yanit.status_code == 400
    assert "hata" in yanit.get_json()


def test_api_elle_bulguda_otomatik_dogrulama_422(client, gecerli_bulgu):
    bulgu_id = _bulgu_ekle(client, gecerli_bulgu)
    assert client.post(f"/api/bulgular/{bulgu_id}/otomatik-dogrula").status_code == 422
