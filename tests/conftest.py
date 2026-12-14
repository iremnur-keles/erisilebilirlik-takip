"""Testler için ortak hazırlık (fixture) tanımları.

Her test, geçici klasörde sıfırdan oluşturulan ayrı bir veritabanı kullanır;
böylece testler birbirini etkilemez.
"""

import pytest

from app import create_app, servis
from app.db import ORNEK_SITE_DOSYASI, ORNEK_SITE_URL, get_db, init_db, ornek_siteyi_sifirla

# Testlerde kullanılan sabit kullanıcı numaraları
TEST_UZMANI = 1
GELISTIRICI_1 = 2
GELISTIRICI_2 = 3
YONETICI = 4


@pytest.fixture
def app(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.sqlite"),
                      "SITE_KLASORU": str(tmp_path / "siteler")})
    with app.app_context():
        init_db()
        get_db().executemany(
            "INSERT INTO kullanici (ad, rol) VALUES (?, ?)",
            [("Test Uzmanı", "test_uzmani"), ("Geliştirici Bir", "gelistirici"),
             ("Geliştirici İki", "gelistirici"), ("Yönetici", "yonetici")],
        )
        get_db().commit()
    yield app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def db(app):
    with app.app_context():
        yield get_db()


@pytest.fixture
def gecerli_bulgu():
    """Geçerli bir bulgu verisi; testler ihtiyaç duydukları alanı bozarak kullanır."""
    return {
        "baslik": "Görselde alternatif metin yok",
        "aciklama": "Ana sayfadaki logo",
        "sayfa_url": "https://ornek.edu.tr",
        "wcag_kriteri": "1.1.1",
        "onem": "yuksek",
        "olusturan_id": TEST_UZMANI,
    }


@pytest.fixture
def ornek_site_id(db):
    """Sistemin barındırdığı (otomatik düzeltilebilir) örnek siteyi hazırlar."""
    ornek_siteyi_sifirla()
    return servis.site_ekle(db, ORNEK_SITE_URL, "Kampüs Kafe", dosya=ORNEK_SITE_DOSYASI)


@pytest.fixture
def dis_site_html():
    """İnternetten indirilmiş gibi kullanılan, 2 sorunlu küçük bir sayfa."""
    return ('<!DOCTYPE html><html><head><title>Dış site</title></head><body>'
            '<h1>Belediye</h1><img src="baskan.jpg"><p>Duyurular</p></body></html>')
