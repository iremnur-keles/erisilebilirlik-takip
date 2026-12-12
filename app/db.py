"""Veritabanı bağlantısı ve komut satırı yardımcıları."""

import sqlite3

import click
from flask import current_app, g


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


def veritabani_bos_mu() -> bool:
    db = get_db()
    tablo = db.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'kullanici'"
    ).fetchone()
    if tablo is None:
        return True
    return db.execute("SELECT COUNT(*) FROM kullanici").fetchone()[0] == 0


def ornek_veri_yukle() -> None:
    """Sunum için örnek kullanıcılar ve farklı durumlarda bulgular ekler."""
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

    site = "http://127.0.0.1:5000/ornek-site"
    b1 = servis.bulgu_olustur(db, {
        "baslik": "Logo görselinde alternatif metin yok",
        "aciklama": "Ekran okuyucu logoyu yalnızca 'logo.png' diye okuyor.",
        "sayfa_url": site, "wcag_kriteri": "1.1.1", "onem": "yuksek", "olusturan_id": 1,
    })
    b2 = servis.bulgu_olustur(db, {
        "baslik": "Gri metnin arka planla kontrastı yetersiz",
        "aciklama": "#999 metin beyaz zeminde 2.8:1 oranında; en az 4.5:1 olmalı.",
        "sayfa_url": site, "wcag_kriteri": "1.4.3", "onem": "orta", "olusturan_id": 1,
    })
    b3 = servis.bulgu_olustur(db, {
        "baslik": "E-posta alanının etiketi (label) yok",
        "aciklama": "Bülten formundaki giriş alanı ekran okuyucuda adsız okunuyor.",
        "sayfa_url": site, "wcag_kriteri": "3.3.2", "onem": "kritik", "olusturan_id": 1,
    })
    b4 = servis.bulgu_olustur(db, {
        "baslik": "'Buraya tıklayın' bağlantısı amacını belirtmiyor",
        "aciklama": "Bağlantı metni tek başına okunduğunda nereye gittiği anlaşılmıyor.",
        "sayfa_url": site, "wcag_kriteri": "2.4.4", "onem": "dusuk", "olusturan_id": 1,
    })
    servis.bulgu_olustur(db, {
        "baslik": "Sayfanın dili (lang) tanımlanmamış",
        "aciklama": "<html> etiketinde lang özniteliği yok.",
        "sayfa_url": site, "wcag_kriteri": "3.1.1", "onem": "orta", "olusturan_id": 1,
    })

    # Farklı aşamalarda bulgular: atanmış, gecikmiş, düzeltilmiş, doğrulanmış
    servis.gorev_ata(db, b1, atanan_id=2)
    servis.gorev_ata(db, b3, atanan_id=3, son_tarih=(date.today() - timedelta(days=1)).isoformat())
    servis.gorev_ata(db, b2, atanan_id=2)
    servis.duzeltildi_isaretle(db, b2, "Metin rengi #595959 yapıldı (7:1 kontrast).")
    servis.gorev_ata(db, b4, atanan_id=3)
    servis.duzeltildi_isaretle(db, b4, "Bağlantı metni 'Erişilebilirlik raporunu indir' oldu.")
    servis.dogrula(db, b4, dogrulayan_id=1, sonuc="basarili", aciklama="NVDA ile kontrol edildi.")


def init_app(app) -> None:
    app.teardown_appcontext(close_db)

    @app.cli.command("init-db")
    def init_db_komutu():
        """Veritabanını sıfırdan oluşturur."""
        init_db()
        click.echo("Veritabanı oluşturuldu.")

    @app.cli.command("ornek-veri")
    def ornek_veri_komutu():
        """Veritabanını sıfırlar ve örnek verileri yükler."""
        init_db()
        ornek_veri_yukle()
        click.echo("Örnek veriler yüklendi.")
