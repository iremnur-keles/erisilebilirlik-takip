-- Dijital Erişilebilirlik Hata Takip Sistemi - veritabanı şeması (SQLite)

DROP TABLE IF EXISTS durum_gecmisi;
DROP TABLE IF EXISTS dogrulama;
DROP TABLE IF EXISTS gorev;
DROP TABLE IF EXISTS bulgu;
DROP TABLE IF EXISTS kullanici;

CREATE TABLE kullanici (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    ad   TEXT NOT NULL,
    rol  TEXT NOT NULL CHECK (rol IN ('test_uzmani', 'gelistirici', 'yonetici'))
);

CREATE TABLE bulgu (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    baslik             TEXT NOT NULL,
    aciklama           TEXT NOT NULL DEFAULT '',
    sayfa_url          TEXT NOT NULL,
    wcag_kriteri       TEXT NOT NULL,
    onem               TEXT NOT NULL CHECK (onem IN ('kritik', 'yuksek', 'orta', 'dusuk')),
    durum              TEXT NOT NULL DEFAULT 'acik'
                       CHECK (durum IN ('acik', 'atandi', 'duzeltildi', 'dogrulandi', 'yeniden_acildi')),
    olusturan_id       INTEGER REFERENCES kullanici (id),
    olusturma_tarihi   TEXT NOT NULL,
    guncelleme_tarihi  TEXT NOT NULL
);

-- Bir bulgu birden çok kez atanabilir; yalnızca son görev aktif (aktif = 1) olur.
CREATE TABLE gorev (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    bulgu_id          INTEGER NOT NULL REFERENCES bulgu (id) ON DELETE CASCADE,
    atanan_id         INTEGER NOT NULL REFERENCES kullanici (id),
    son_tarih         TEXT NOT NULL,
    aktif             INTEGER NOT NULL DEFAULT 1,
    duzeltme_notu     TEXT,
    olusturma_tarihi  TEXT NOT NULL
);

CREATE TABLE dogrulama (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    bulgu_id       INTEGER NOT NULL REFERENCES bulgu (id) ON DELETE CASCADE,
    dogrulayan_id  INTEGER NOT NULL REFERENCES kullanici (id),
    sonuc          TEXT NOT NULL CHECK (sonuc IN ('basarili', 'basarisiz')),
    aciklama       TEXT NOT NULL DEFAULT '',
    tarih          TEXT NOT NULL
);

CREATE TABLE durum_gecmisi (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    bulgu_id    INTEGER NOT NULL REFERENCES bulgu (id) ON DELETE CASCADE,
    eski_durum  TEXT,
    yeni_durum  TEXT NOT NULL,
    aciklama    TEXT NOT NULL DEFAULT '',
    tarih       TEXT NOT NULL
);

CREATE INDEX idx_bulgu_durum ON bulgu (durum);
CREATE INDEX idx_gorev_bulgu ON gorev (bulgu_id, aktif);
