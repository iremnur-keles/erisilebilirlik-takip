"""Veritabanı bağlantısı, örnek veriler ve komut satırı yardımcıları."""

import os
import shutil
import sqlite3

import click
from flask import current_app, g

SEMA_SURUMU = 2
ORNEK_SITE_DOSYASI = "kampus-kafe.html"
ORNEK_SITE_URL = "http://127.0.0.1:5000/ornek-site"


def get_db() -> sqlite3.Connection:
    """İstek boyunca tek bir SQLite bağlantısı kullanır."""
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_hata=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    """Tabloları (yeniden) oluşturur. Var olan veriler silinir."""
    db = get_db()
    with current_app.open_resource("schema.sql") as f:
        db.executescript(f.read().decode("utf-8"))


def sema_guncel_mi() -> bool:
    """Veritabanı var ve şeması bu sürümle uyumluysa True döner."""
    db = get_db()
    if db.execute("PRAGMA user_version").fetchone()[0] != SEMA_SURUMU:
        return False
    return db.execute("SELECT COUNT(*) FROM kullanici").fetchone()[0] > 0


def ornek_siteyi_sifirla() -> str:
    """Örnek sitenin orijinal (hatalı) halini çalışma kopyasına yazar ve yolunu döndürür."""
    klasor = current_app.config["SITE_KLASORU"]
    os.makedirs(klasor, exist_ok=True)
    hedef = os.path.join(klasor, ORNEK_SITE_DOSYASI)
    kaynak = os.path.join(current_app.root_path, "..", "ornek-site", "index.html")
    shutil.copyfile(kaynak, hedef)
    return hedef


def ornek_veri_yukle() -> None:
    """Sunum için örnek kullanıcılar, örnek site ve birkaç elle girilmiş bulgu ekler.

    Örnek site bilerek TARANMAMIŞ bırakılır; sunumda canlı olarak taranır.
    """
    from datetime import date, timedelta

    from . import servis

    db = get_db()
    db.executemany(
        "INSERT INTO kullanici (ad, rol) VALUES (?, ?)",
        [
            ("Ayşe Yılmaz", "test_uzmani"),
            ("Mehmet Demir", "gelistirici"),
            ("Zeynep Kaya", "gelistirici"),
            ("Ali Çelik", "yonetici"),
        ],
    )
    db.commit()

    ornek_siteyi_sifirla()
    servis.site_ekle(db, ORNEK_SITE_URL, "Kampüs Kafe (örnek site)", dosya=ORNEK_SITE_DOSYASI)

    # Elle girilmiş (manuel) bulgular: başka bir sitede test uzmanının bulduğu sorunlar
    dis_site = "https://kutuphane.example.com"
    b1 = servis.bulgu_olustur(db, {
        "baslik": "Kitap arama sonuçları ekran okuyucuya duyurulmuyor",
        "aciklama": "Arama yapıldığında sonuç sayısı değişiyor ama ekran okuyucu bunu okumuyor.",
        "sayfa_url": f"{dis_site}/arama", "wcag_kriteri": "4.1.2", "onem": "yuksek", "olusturan_id": 1,
    })
    b2 = servis.bulgu_olustur(db, {
        "baslik": "Üye girişi formunda hata mesajı yalnızca kırmızı renkle gösteriliyor",
        "aciklama": "Şifre yanlış girildiğinde kutu kırmızı oluyor ama yazılı bir uyarı çıkmıyor.",
        "sayfa_url": f"{dis_site}/giris", "wcag_kriteri": "3.3.2", "onem": "kritik", "olusturan_id": 1,
    })
    servis.bulgu_olustur(db, {
        "baslik": "Etkinlik takviminde klavyeyle gezinilemiyor",
        "aciklama": "Takvimdeki günler yalnızca fareyle seçilebiliyor.",
        "sayfa_url": f"{dis_site}/etkinlikler", "wcag_kriteri": "2.1.1", "onem": "orta", "olusturan_id": 1,
    })
    servis.gorev_ata(db, b1, atanan_id=2)
    servis.gorev_ata(db, b2, atanan_id=3, son_tarih=(date.today() - timedelta(days=1)).isoformat())


def demo_sifirla() -> None:
    """Veritabanını ve örnek siteyi sunum öncesi başlangıç durumuna döndürür."""
    init_db()
    ornek_veri_yukle()


def init_app(app) -> None:
    app.teardown_appcontext(close_db)

    @app.cli.command("init-db")
    def init_db_komutu():
        """Veritabanını sıfırdan oluşturur (boş)."""
        init_db()
        ornek_siteyi_sifirla()
        click.echo("Veritabanı oluşturuldu.")

    @app.cli.command("ornek-veri")
    def ornek_veri_komutu():
        """Veritabanını ve örnek siteyi sıfırlar, örnek verileri yükler."""
        demo_sifirla()
        click.echo("Örnek veriler yüklendi; örnek site ilk (hatalı) haline döndü.")
