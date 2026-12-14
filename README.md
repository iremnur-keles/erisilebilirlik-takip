# Dijital Erişilebilirlik Hata Takip Sistemi

Web sitelerini **tarayıp** erişilebilirlik sorunlarını (WCAG ihlallerini) otomatik bulan, her sorunu
**bulgu** olarak kaydeden, **önem derecesi** veren, bir geliştiriciye **görev** olarak atanmasını sağlayan,
sorunu **otomatik düzeltebilen** ve sayfayı yeniden tarayarak düzeltmeyi **doğrulayan** bir web uygulaması.

Yazılım Mühendisliği dersi final projesi.

## Özellikler

| No | Fonksiyonel gereksinim |
|----|------------------------|
| FR1 | Site adresi yapıştırılarak erişilebilirlik taraması; bulunan her sorunun bulgu olarak kaydedilmesi |
| FR2 | Her bulgu için sorunun nedeni, hatalı kod ve önerilen düzeltilmiş kodun gösterilmesi |
| FR3 | Sistemin barındırdığı sitelerde tek düğmeyle **otomatik düzeltme** ve yeniden taramayla **otomatik doğrulama** |
| FR4 | Site için 0-100 arası **erişilebilirlik puanı** ve tarama geçmişi |
| FR5 | Bulguların elle de girilebilmesi (başlık, sayfa, WCAG kriteri, önem) ve veri doğrulama |
| FR6 | Bulguları site/önem/durum/kişiye göre filtreleme; aciliyete göre sıralama |
| FR7 | Bulguyu geliştiriciye atama; son tarihin önem derecesine göre otomatik hesaplanması |
| FR8 | Elle düzeltme ve elle ya da otomatik doğrulama; başarısız doğrulamada bulgunun yeniden açılması |
| FR9 | İstatistik: durum ve önem dağılımı, gecikmiş bulgular, puan gelişimi, en sık ihlal edilen kurallar |
| FR10 | Her durum değişikliğinin geçmişe kaydedilmesi |

### Tarayıcının kontrol ettiği kurallar

| Kural | WCAG | Önem | Otomatik düzeltme |
|-------|------|------|-------------------|
| Etiketsiz form alanı | 3.3.2 | Kritik | Alanın önüne `<label>` eklenir |
| Görselde alternatif metin yok | 1.1.1 | Yüksek | `alt` metni eklenir (öneri düzenlenebilir) |
| Kayan / yanıp sönen yazı (`marquee`, `blink`) | 2.2.2 | Yüksek | Sabit paragrafa dönüştürülür |
| Klavyeyle kullanılamayan `div` buton | 2.1.1 | Yüksek | Gerçek `<button>` yapılır |
| Yakınlaştırmayı engelleyen viewport | 1.4.4 | Yüksek | Kısıtlama kaldırılır |
| Düşük renk kontrastı (< 4.5:1) | 1.4.3 | Orta | Yazı rengi 7:1 kontrasta kadar koyulaştırılır |
| Sayfa dili tanımsız | 3.1.1 | Orta | `lang="tr"` eklenir |
| Belirsiz bağlantı metni ("buraya tıklayın") | 2.4.4 | Düşük | Açıklayıcı metin yazılır |

**Erişilebilirlik puanı:** 100'den her sorun için Kritik 15, Yüksek 10, Orta 8, Düşük 4 puan düşülür.

**Durum akışı:**

```
           ┌──────────── otomatik düzeltme ────────────┐
           │                                           ▼
Açık ──► Atandı ──► Düzeltildi ──► Doğrulandı (kapalı)
            ▲                │
            │                ▼
            └──────── Yeniden Açıldı
```

## Kullanılan teknolojiler

- Python 3.10+
- Flask (web çatısı ve REST API)
- SQLite (veritabanı, Python ile birlikte gelir)
- Jinja2 (HTML şablonları)
- html.parser ve urllib (Python standart kütüphanesi: sayfa indirme ve HTML çözümleme)
- pytest (otomatik testler)

## Kurulum

```bash
cd erisilebilirlik-takip
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS / Linux:
source venv/bin/activate
pip install -r requirements.txt
```

## Çalıştırma

**Windows:** `baslat.bat` dosyasına çift tıklayın; sunucu başlar ve tarayıcı kendiliğinden açılır.

**Komut satırından:**

```bash
python run.py
```

Tarayıcıda **http://127.0.0.1:5000** adresini açın. İlk çalıştırmada veritabanı oluşturulur ve örnek veriler yüklenir.

## Demo (örnek site)

**http://127.0.0.1:5000/ornek-site** adresinde, bilerek gözle görülür erişilebilirlik hataları içeren
"Kampüs Kafe" sayfası vardır: kayan kampanya yazısı, okunmayan gri fiyat listesi, okunmayan sarı "Sipariş ver"
butonu, açılmayan menü görseli, etiketsiz sipariş formu ve "Buraya tıklayın" bağlantısı.

1. Ana sayfadaki arama çubuğuna `http://127.0.0.1:5000/ornek-site` yapıştırıp **Tara**'ya basın: 7 bulgu, puan 30.
2. Bir bulguyu açıp **Otomatik düzelt**'e basın. Örnek site sekmesini yenileyince değişiklik görünür.
3. **Tümünü otomatik düzelt** ile puan 100 olur.
4. Sunumdan önce **Siteler ve tarama** sayfasındaki **Demo verilerini sıfırla** düğmesiyle her şeyi başa alın
   (ya da komut satırında `flask --app app ornek-veri`).

Başka siteler de taranabilir (internet bağlantısı gerekir); bunlarda sistem sorunları bulur ve düzeltilmiş kodu
önerir, ancak sitenin kodunu yalnızca site sahibi değiştirebileceği için otomatik düzeltme yapılmaz.

## Testleri çalıştırma

```bash
pytest -v
```

| Dosya | Tür | Ne test ediliyor |
|-------|-----|------------------|
| `tests/test_kurallar.py` | Birim | Durum geçiş kuralları, son tarih hesaplama, gecikme kontrolü |
| `tests/test_tarayici.py` | Birim | Her tarama kuralı, kontrast hesabı, puan, otomatik düzeltmeler |
| `tests/test_servis.py` | Servis | Bulgu, görev ve doğrulama iş kuralları (geçici veritabanıyla) |
| `tests/test_tarama_servisi.py` | Servis | Site tarama, mükerrer kayıt önleme, otomatik düzeltme ve doğrulama |
| `tests/test_api.py` | Entegrasyon | HTTP API uç noktaları, hata kodları, uçtan uca akış |
| `tests/test_web.py` | Entegrasyon | Web sayfaları, formlar, tarama ve düzeltme akışı |

## REST API

Tüm hatalar `{"hata": "açıklama"}` biçiminde döner.

| Yöntem | Adres | Açıklama |
|--------|-------|----------|
| POST | `/api/siteler/tara` | `{"url": "https://..."}` siteyi kaydeder ve tarar |
| GET | `/api/siteler` | Siteler, son puanları |
| GET | `/api/siteler/<id>` | Site detayı, taramalar, bulgular |
| POST | `/api/siteler/<id>/tara` | Siteyi yeniden tarar |
| POST | `/api/siteler/<id>/tumunu-duzelt` | Tüm düzeltilebilir bulguları otomatik düzeltir |
| GET | `/api/bulgular?site_id=&onem=&durum=&atanan_id=` | Bulgu listesi (filtreli) |
| POST | `/api/bulgular` | Elle yeni bulgu |
| GET | `/api/bulgular/<id>` | Bulgu detayı, görevler, doğrulamalar, geçmiş |
| POST | `/api/bulgular/<id>/otomatik-duzelt` | `{"metin": "isteğe bağlı"}` otomatik düzelt ve doğrula |
| POST | `/api/bulgular/<id>/otomatik-dogrula` | Siteyi yeniden tarayarak doğrula |
| POST | `/api/bulgular/<id>/gorev` | `{"atanan_id": 2, "son_tarih": "2026-12-31"}` |
| POST | `/api/bulgular/<id>/duzeltildi` | `{"duzeltme_notu": "..."}` |
| POST | `/api/bulgular/<id>/dogrulama` | `{"dogrulayan_id": 1, "sonuc": "basarili", "aciklama": "..."}` |
| GET | `/api/kullanicilar` | Kullanıcı listesi |
| GET | `/api/istatistik` | Özet istatistikler |

**Hata kodları:** 400 geçersiz veri / sayfaya ulaşılamadı · 404 kayıt yok · 409 izin verilmeyen durum geçişi ·
422 iş kuralı ihlali (ör. barındırılmayan siteyi otomatik düzeltmeye çalışmak)

## Klasör yapısı

```
erisilebilirlik-takip/
├── app/
│   ├── __init__.py      # Uygulama fabrikası (create_app)
│   ├── tarayici.py      # Erişilebilirlik tarayıcısı ve otomatik düzeltici
│   ├── kurallar.py      # Önem, durum, geçiş kuralları
│   ├── servis.py        # İş mantığı: tarama, bulgu, görev, doğrulama, istatistik
│   ├── hatalar.py       # Özel hata sınıfları
│   ├── db.py            # Veritabanı bağlantısı, örnek veri, demo sıfırlama
│   ├── schema.sql       # Tablo tanımları
│   ├── api.py           # REST API uç noktaları
│   ├── web.py           # Web sayfaları
│   ├── templates/       # HTML şablonları
│   └── static/          # CSS
├── ornek-site/          # Bilerek hatalı örnek sayfanın orijinali (değişmez)
├── tests/               # Otomatik testler
├── baslat.bat           # Windows için çift tıklamalı başlatıcı
├── run.py               # Başlatma betiği
├── requirements.txt
└── README.md
```

Sistem örnek sitenin bir **çalışma kopyasını** `instance/siteler/` klasöründe tutar ve düzeltmeleri bu kopyaya yazar.

## Sınırlılıklar

- Tarayıcı sayfanın sunucudan gelen HTML kodunu inceler; içeriği sonradan JavaScript ile yüklenen sitelerde
  sorunların bir kısmını göremez. Harici CSS dosyalarındaki renkler kontrast kontrolüne girmez.
- Otomatik düzeltme yalnızca sistemin barındırdığı sitelerde yapılır.
- Kullanıcı girişi (kimlik doğrulama) yoktur; işlemi yapan kişi formdan seçilir.
- Otomatik kontroller WCAG kurallarının yalnızca bir bölümünü kapsar; tam değerlendirme için insan testi gerekir.
