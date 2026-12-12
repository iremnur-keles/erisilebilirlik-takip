# Dijital Erişilebilirlik Hata Takip Sistemi

Web sitelerinde tespit edilen erişilebilirlik sorunlarını (WCAG ihlallerini) **bulgu** olarak kaydeden,
**önem derecesi** veren, bir geliştiriciye **görev** olarak atayan ve düzeltme sonrası **doğrulayan** bir web uygulaması.

Yazılım Mühendisliği dersi final projesi.

## Özellikler

| No | Fonksiyonel gereksinim |
|----|------------------------|
| FR1 | Bulgu kaydetme (başlık, sayfa URL'si, WCAG kriteri, önem, açıklama) ve veri doğrulama |
| FR2 | Bulguları önem/durum/atanan kişiye göre filtreleme; aciliyete göre sıralama |
| FR3 | Bulguyu geliştiriciye görev olarak atama; son tarihin önem derecesine göre otomatik hesaplanması |
| FR4 | Geliştiricinin bulguyu düzeltme notuyla "Düzeltildi" olarak işaretlemesi |
| FR5 | Düzeltmenin doğrulanması: başarılıysa bulgu kapanır, başarısızsa yeniden açılır |
| FR6 | İstatistik: durum ve önem dağılımı, gecikmiş bulgular, ortalama çözüm süresi |
| FR7 | Her durum değişikliğinin geçmişe kaydedilmesi |

**Durum akışı:**

```
Açık ──► Atandı ──► Düzeltildi ──► Doğrulandı (kapalı)
            ▲  ▲          │
            │  └─(yeniden atama)
            │             ▼
            └──── Yeniden Açıldı
```

**Önem dereceleri ve çözüm süreleri:** Kritik 2 gün · Yüksek 7 gün · Orta 14 gün · Düşük 30 gün

## Kullanılan teknolojiler

- Python 3.10+
- Flask (web çatısı ve REST API)
- SQLite (veritabanı, Python ile birlikte gelir)
- Jinja2 (HTML şablonları)
- pytest (otomatik testler)

## Kurulum

```bash
# 1. Proje klasörüne girin
cd erisilebilirlik-takip

# 2. Sanal ortam oluşturun ve etkinleştirin
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS / Linux:
source venv/bin/activate

# 3. Bağımlılıkları yükleyin
pip install -r requirements.txt
```

## Çalıştırma

```bash
python run.py
```

Tarayıcıda **http://127.0.0.1:5000** adresini açın. İlk çalıştırmada veritabanı oluşturulur ve
örnek kullanıcılar ile farklı durumlarda 5 örnek bulgu yüklenir.

Veritabanını sıfırlayıp örnek verileri yeniden yüklemek için:

```bash
flask --app app ornek-veri
```

Boş bir veritabanıyla başlamak için: `flask --app app init-db`

**Örnek site:** http://127.0.0.1:5000/ornek-site adresinde, bilerek 6 erişilebilirlik hatası içeren
"Kampüs Kafe" sayfası vardır. Demo sırasında bu sayfadaki hatalar sisteme bulgu olarak girilebilir.

## Testleri çalıştırma

```bash
pytest -v
```

| Dosya | Tür | Ne test ediliyor |
|-------|-----|------------------|
| `tests/test_kurallar.py` | Birim | Durum geçiş kuralları, son tarih hesaplama, gecikme kontrolü |
| `tests/test_servis.py` | Birim/servis | Bulgu, görev ve doğrulama iş kuralları (geçici veritabanıyla) |
| `tests/test_api.py` | Entegrasyon | HTTP API uç noktaları, hata kodları, uçtan uca akış |
| `tests/test_web.py` | Entegrasyon | Web sayfaları ve formlar |

## REST API

Tüm hatalar `{"hata": "açıklama"}` biçiminde döner.

| Yöntem | Adres | Açıklama |
|--------|-------|----------|
| GET | `/api/kullanicilar` | Kullanıcı listesi |
| GET | `/api/bulgular?onem=&durum=&atanan_id=` | Bulgu listesi (filtreli) |
| POST | `/api/bulgular` | Yeni bulgu |
| GET | `/api/bulgular/<id>` | Bulgu detayı, görevler, doğrulamalar, geçmiş |
| POST | `/api/bulgular/<id>/gorev` | Görev ata `{"atanan_id": 2, "son_tarih": "2026-12-31"}` |
| POST | `/api/bulgular/<id>/duzeltildi` | `{"duzeltme_notu": "..."}` |
| POST | `/api/bulgular/<id>/dogrulama` | `{"dogrulayan_id": 1, "sonuc": "basarili", "aciklama": "..."}` |
| GET | `/api/istatistik` | Özet istatistikler |

**Hata kodları:** 400 geçersiz veri · 404 kayıt yok · 409 izin verilmeyen durum geçişi · 422 iş kuralı ihlali

Örnek (izinsiz geçiş hatası):

```bash
curl -X POST http://127.0.0.1:5000/api/bulgular/5/dogrulama \
     -H "Content-Type: application/json" \
     -d '{"dogrulayan_id": 1, "sonuc": "basarili"}'
# 409 -> {"hata": "'Açık' durumundaki bir bulgu 'Doğrulandı' durumuna geçirilemez."}
```

Windows PowerShell'de:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/api/bulgular/5/dogrulama `
  -ContentType "application/json" -Body '{"dogrulayan_id": 1, "sonuc": "basarili"}'
```

## Klasör yapısı

```
erisilebilirlik-takip/
├── app/
│   ├── __init__.py      # Uygulama fabrikası (create_app)
│   ├── kurallar.py      # Önem, durum, geçiş kuralları (iş kuralları)
│   ├── servis.py        # İş mantığı: bulgu, görev, doğrulama, istatistik
│   ├── hatalar.py       # Özel hata sınıfları
│   ├── db.py            # Veritabanı bağlantısı, örnek veri
│   ├── schema.sql       # Tablo tanımları
│   ├── api.py           # REST API uç noktaları
│   ├── web.py           # Web sayfaları
│   ├── templates/       # HTML şablonları
│   └── static/          # CSS
├── ornek-site/          # Bilerek hatalı örnek sayfa (demo için)
├── tests/               # Otomatik testler
├── run.py               # Başlatma betiği
├── requirements.txt
└── README.md
```

## Sınırlılıklar

- Kullanıcı girişi (kimlik doğrulama) yoktur; işlemi yapan kişi formdan seçilir.
- Bulgular elle girilir; sayfaların otomatik taranması kapsam dışıdır.
- SQLite tek sunuculu, düşük eşzamanlı kullanım içindir.
