"""Servis katmanı: site tarama, bulgu, görev ve doğrulama işlemlerinin iş mantığı.

API ve web arayüzü yalnızca bu fonksiyonları çağırır; veritabanına
doğrudan SQL yazmazlar. Bu sayede iş mantığı tek bir yerde toplanır.
"""

import os
import sqlite3
import urllib.error
import urllib.request
from datetime import date, datetime
from urllib.parse import urlparse

from flask import current_app

from . import tarayici
from .hatalar import (BulunamadiHatasi, GecersizDurumGecisiHatasi, GecersizVeriHatasi,
                      KuralIhlaliHatasi)
from .kurallar import (
    DOGRULAMA_SONUCLARI,
    DURUMLAR,
    KAPALI_DURUMLAR,
    ONEM_DERECELERI,
    WCAG_DESENI,
    gecikmis_mi,
    gecis_kontrol_et,
    son_tarih_hesapla,
)


def _simdi() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _metin(veri: dict, alan: str) -> str:
    deger = veri.get(alan)
    return deger.strip() if isinstance(deger, str) else ""


def _tam_sayi(deger, alan_adi: str) -> int:
    try:
        return int(deger)
    except (TypeError, ValueError):
        raise GecersizVeriHatasi(f"'{alan_adi}' bir sayı olmalıdır.") from None


# --- Kullanıcılar -----------------------------------------------------------

def kullanicilari_listele(db: sqlite3.Connection) -> list[dict]:
    satirlar = db.execute("SELECT id, ad, rol FROM kullanici ORDER BY ad").fetchall()
    return [dict(s) for s in satirlar]


def kullanici_getir(db: sqlite3.Connection, kullanici_id) -> dict:
    kullanici_id = _tam_sayi(kullanici_id, "kullanıcı")
    satir = db.execute("SELECT id, ad, rol FROM kullanici WHERE id = ?", (kullanici_id,)).fetchone()
    if satir is None:
        raise BulunamadiHatasi(f"{kullanici_id} numaralı kullanıcı bulunamadı.")
    return dict(satir)


# --- Bulgu doğrulama (validation) -------------------------------------------

def bulgu_verisini_dogrula(veri: dict) -> dict:
    """Formdan/API'den gelen veriyi kontrol eder, temizlenmiş halini döndürür."""
    if not isinstance(veri, dict):
        raise GecersizVeriHatasi("İstek gövdesi bir JSON nesnesi olmalıdır.")

    hatalar = []
    baslik = _metin(veri, "baslik")
    sayfa_url = _metin(veri, "sayfa_url")
    wcag = _metin(veri, "wcag_kriteri")
    onem = _metin(veri, "onem")

    if len(baslik) < 3:
        hatalar.append("Başlık en az 3 karakter olmalıdır.")
    elif len(baslik) > 200:
        hatalar.append("Başlık en fazla 200 karakter olabilir.")
    if not sayfa_url.startswith(("http://", "https://")):
        hatalar.append("Sayfa URL'si http:// veya https:// ile başlamalıdır.")
    if not WCAG_DESENI.match(wcag):
        hatalar.append("WCAG kriteri '1.4.3' biçiminde olmalıdır.")
    if onem not in ONEM_DERECELERI:
        hatalar.append("Önem derecesi kritik, yuksek, orta veya dusuk olmalıdır.")

    if hatalar:
        raise GecersizVeriHatasi(" ".join(hatalar))

    return {
        "baslik": baslik,
        "aciklama": _metin(veri, "aciklama"),
        "sayfa_url": sayfa_url,
        "wcag_kriteri": wcag,
        "onem": onem,
    }


# --- Bulgu işlemleri --------------------------------------------------------

def _durum_gecmisine_yaz(db, bulgu_id, eski, yeni, aciklama=""):
    db.execute(
        "INSERT INTO durum_gecmisi (bulgu_id, eski_durum, yeni_durum, aciklama, tarih) "
        "VALUES (?, ?, ?, ?, ?)",
        (bulgu_id, eski, yeni, aciklama, _simdi()),
    )


def _durum_degistir(db, bulgu: dict, yeni_durum: str, aciklama: str = "") -> None:
    """Geçişi kurala göre kontrol eder, durumu günceller ve geçmişe yazar."""
    gecis_kontrol_et(bulgu["durum"], yeni_durum)
    db.execute(
        "UPDATE bulgu SET durum = ?, guncelleme_tarihi = ? WHERE id = ?",
        (yeni_durum, _simdi(), bulgu["id"]),
    )
    _durum_gecmisine_yaz(db, bulgu["id"], bulgu["durum"], yeni_durum, aciklama)


def _bulgu_ekle(db, alanlar: dict, gecmis_aciklama: str) -> int:
    """Bulgu satırını ekler ve ilk durum kaydını yazar (commit etmez)."""
    zaman = _simdi()
    alanlar = {**alanlar, "durum": "acik", "olusturma_tarihi": zaman, "guncelleme_tarihi": zaman}
    sutunlar = ", ".join(alanlar)
    yer_tutucular = ", ".join("?" for _ in alanlar)
    imlec = db.execute(f"INSERT INTO bulgu ({sutunlar}) VALUES ({yer_tutucular})", list(alanlar.values()))
    _durum_gecmisine_yaz(db, imlec.lastrowid, None, "acik", gecmis_aciklama)
    return imlec.lastrowid


def bulgu_olustur(db: sqlite3.Connection, veri: dict) -> int:
    """Kullanıcının formdan/API'den elle girdiği bulguyu kaydeder."""
    temiz = bulgu_verisini_dogrula(veri)
    olusturan_id = veri.get("olusturan_id") if isinstance(veri, dict) else None
    if olusturan_id not in (None, ""):
        olusturan_id = kullanici_getir(db, olusturan_id)["id"]
    else:
        olusturan_id = None

    bulgu_id = _bulgu_ekle(db, {**temiz, "kaynak": "manuel", "olusturan_id": olusturan_id},
                           "Bulgu elle kaydedildi.")
    db.commit()
    return bulgu_id


def _bulgu_satiri(db, bulgu_id) -> dict:
    bulgu_id = _tam_sayi(bulgu_id, "bulgu")
    satir = db.execute("SELECT * FROM bulgu WHERE id = ?", (bulgu_id,)).fetchone()
    if satir is None:
        raise BulunamadiHatasi(f"{bulgu_id} numaralı bulgu bulunamadı.")
    return dict(satir)


def _aktif_gorev(db, bulgu_id) -> dict | None:
    satir = db.execute(
        "SELECT g.*, k.ad AS atanan_ad FROM gorev g JOIN kullanici k ON k.id = g.atanan_id "
        "WHERE g.bulgu_id = ? AND g.aktif = 1",
        (bulgu_id,),
    ).fetchone()
    return dict(satir) if satir else None


def bulgu_getir(db: sqlite3.Connection, bulgu_id, bugun: date | None = None) -> dict:
    """Bulguyu görevleri, doğrulamaları ve durum geçmişiyle birlikte döndürür."""
    bugun = bugun or date.today()
    bulgu = _bulgu_satiri(db, bulgu_id)
    bulgu["aktif_gorev"] = _aktif_gorev(db, bulgu["id"])
    bulgu["gorevler"] = [dict(s) for s in db.execute(
        "SELECT g.*, k.ad AS atanan_ad FROM gorev g JOIN kullanici k ON k.id = g.atanan_id "
        "WHERE g.bulgu_id = ? ORDER BY g.id", (bulgu["id"],)).fetchall()]
    bulgu["dogrulamalar"] = [dict(s) for s in db.execute(
        "SELECT d.*, COALESCE(k.ad, 'Otomatik tarama') AS dogrulayan_ad FROM dogrulama d "
        "LEFT JOIN kullanici k ON k.id = d.dogrulayan_id WHERE d.bulgu_id = ? ORDER BY d.id",
        (bulgu["id"],)).fetchall()]
    bulgu["site"] = (dict(db.execute("SELECT * FROM site WHERE id = ?", (bulgu["site_id"],)).fetchone())
                     if bulgu["site_id"] else None)
    bulgu["otomatik_duzeltilebilir"] = bool(
        bulgu["kural_kodu"] and bulgu["site"] and bulgu["site"]["dosya"])
    bulgu["gecmis"] = [dict(s) for s in db.execute(
        "SELECT * FROM durum_gecmisi WHERE bulgu_id = ? ORDER BY id", (bulgu["id"],)).fetchall()]
    son_tarih = bulgu["aktif_gorev"]["son_tarih"] if bulgu["aktif_gorev"] else None
    bulgu["gecikmis"] = gecikmis_mi(son_tarih, bulgu["durum"], bugun)
    return bulgu


def bulgulari_listele(db: sqlite3.Connection, onem=None, durum=None, atanan_id=None,
                      site_id=None, bugun: date | None = None) -> list[dict]:
    """Bulguları filtreler; önce en acil (önem sırası), sonra en eski olan gelir."""
    bugun = bugun or date.today()
    kosullar, parametreler = [], []
    if onem:
        if onem not in ONEM_DERECELERI:
            raise GecersizVeriHatasi(f"Geçersiz önem filtresi: '{onem}'.")
        kosullar.append("b.onem = ?")
        parametreler.append(onem)
    if durum:
        if durum not in DURUMLAR:
            raise GecersizVeriHatasi(f"Geçersiz durum filtresi: '{durum}'.")
        kosullar.append("b.durum = ?")
        parametreler.append(durum)
    if atanan_id not in (None, ""):
        kosullar.append("g.atanan_id = ?")
        parametreler.append(_tam_sayi(atanan_id, "atanan"))
    if site_id not in (None, ""):
        kosullar.append("b.site_id = ?")
        parametreler.append(_tam_sayi(site_id, "site"))

    where = ("WHERE " + " AND ".join(kosullar)) if kosullar else ""
    sorgu = (
        "SELECT b.*, g.atanan_id, g.son_tarih, k.ad AS atanan_ad, s.ad AS site_ad, s.dosya AS site_dosya "
        "FROM bulgu b "
        "LEFT JOIN gorev g ON g.bulgu_id = b.id AND g.aktif = 1 "
        "LEFT JOIN kullanici k ON k.id = g.atanan_id "
        "LEFT JOIN site s ON s.id = b.site_id "
        f"{where} ORDER BY b.id"
    )
    bulgular = [dict(s) for s in db.execute(sorgu, parametreler).fetchall()]
    for b in bulgular:
        b["gecikmis"] = gecikmis_mi(b["son_tarih"], b["durum"], bugun)

    # Sıralama algoritması: kapalı bulgular en sona; açıklar önem sırasına,
    # aynı önemde gecikmiş olan öne, sonra en eski kayıt öne.
    bulgular.sort(key=lambda b: (
        b["durum"] in KAPALI_DURUMLAR,
        ONEM_DERECELERI[b["onem"]]["sira"],
        not b["gecikmis"],
        b["olusturma_tarihi"],
    ))
    return bulgular


# --- Görev atama ------------------------------------------------------------

def gorev_ata(db: sqlite3.Connection, bulgu_id, atanan_id, son_tarih: str | None = None,
              bugun: date | None = None) -> None:
    """Bulguyu bir geliştiriciye atar. Son tarih verilmezse önem derecesinden hesaplanır."""
    bugun = bugun or date.today()
    bulgu = _bulgu_satiri(db, bulgu_id)
    kullanici = kullanici_getir(db, atanan_id)
    if kullanici["rol"] != "gelistirici":
        raise KuralIhlaliHatasi("Bulgular yalnızca geliştirici rolündeki kişilere atanabilir.")

    if son_tarih:
        try:
            date.fromisoformat(son_tarih)
        except ValueError:
            raise GecersizVeriHatasi("Son tarih YYYY-AA-GG biçiminde olmalıdır.") from None
    else:
        son_tarih = son_tarih_hesapla(bulgu["onem"], bugun).isoformat()

    _durum_degistir(db, bulgu, "atandi", f"{kullanici['ad']} kişisine atandı.")
    db.execute("UPDATE gorev SET aktif = 0 WHERE bulgu_id = ?", (bulgu["id"],))
    db.execute(
        "INSERT INTO gorev (bulgu_id, atanan_id, son_tarih, aktif, olusturma_tarihi) "
        "VALUES (?, ?, ?, 1, ?)",
        (bulgu["id"], kullanici["id"], son_tarih, _simdi()),
    )
    db.commit()


def duzeltildi_isaretle(db: sqlite3.Connection, bulgu_id, duzeltme_notu: str) -> None:
    """Geliştirici, yaptığı düzeltmeyi açıklayarak bulguyu 'Düzeltildi' yapar."""
    bulgu = _bulgu_satiri(db, bulgu_id)
    if bulgu["durum"] in ("acik", "yeniden_acildi"):
        # Durum makinesi bu geçişe yalnızca otomatik düzeltme için izin verir.
        raise GecersizDurumGecisiHatasi(
            f"'{DURUMLAR[bulgu['durum']]}' durumundaki bir bulgu elle düzeltildi olarak "
            "işaretlenemez; önce bir geliştiriciye atanmalıdır.")
    duzeltme_notu = (duzeltme_notu or "").strip()
    if not duzeltme_notu:
        raise GecersizVeriHatasi("Düzeltme notu boş bırakılamaz; ne yapıldığını yazın.")
    _durum_degistir(db, bulgu, "duzeltildi", duzeltme_notu)
    db.execute(
        "UPDATE gorev SET duzeltme_notu = ? WHERE bulgu_id = ? AND aktif = 1",
        (duzeltme_notu, bulgu["id"]),
    )
    db.commit()


# --- Doğrulama --------------------------------------------------------------

def dogrula(db: sqlite3.Connection, bulgu_id, dogrulayan_id, sonuc: str, aciklama: str = "") -> None:
    """Düzeltmeyi kontrol eder: başarılıysa bulgu kapanır, değilse yeniden açılır."""
    bulgu = _bulgu_satiri(db, bulgu_id)
    dogrulayan = kullanici_getir(db, dogrulayan_id)
    aciklama = (aciklama or "").strip()

    if sonuc not in DOGRULAMA_SONUCLARI:
        raise GecersizVeriHatasi("Doğrulama sonucu 'basarili' veya 'basarisiz' olmalıdır.")
    if sonuc == "basarisiz" and not aciklama:
        raise GecersizVeriHatasi("Başarısız doğrulamada sorunun ne olduğu açıklanmalıdır.")

    yeni_durum = "dogrulandi" if sonuc == "basarili" else "yeniden_acildi"
    gecis_kontrol_et(bulgu["durum"], yeni_durum)

    gorev = _aktif_gorev(db, bulgu["id"])
    if gorev and gorev["atanan_id"] == dogrulayan["id"]:
        raise KuralIhlaliHatasi("Düzeltmeyi yapan kişi kendi düzeltmesini doğrulayamaz.")

    db.execute(
        "INSERT INTO dogrulama (bulgu_id, dogrulayan_id, yontem, sonuc, aciklama, tarih) "
        "VALUES (?, ?, 'manuel', ?, ?, ?)",
        (bulgu["id"], dogrulayan["id"], sonuc, aciklama, _simdi()),
    )
    _durum_degistir(db, bulgu, yeni_durum,
                    f"{dogrulayan['ad']}: {DOGRULAMA_SONUCLARI[sonuc]}. {aciklama}".strip())
    db.commit()


# --- İstatistik -------------------------------------------------------------

def istatistik(db: sqlite3.Connection, bugun: date | None = None) -> dict:
    bugun = bugun or date.today()
    bulgular = bulgulari_listele(db, bugun=bugun)
    acik_bulgular = [b for b in bulgular if b["durum"] not in KAPALI_DURUMLAR]

    durum_sayilari = {k: 0 for k in DURUMLAR}
    for b in bulgular:
        durum_sayilari[b["durum"]] += 1

    onem_sayilari = {k: 0 for k in ONEM_DERECELERI}
    for b in acik_bulgular:
        onem_sayilari[b["onem"]] += 1

    wcag_sayilari: dict[str, int] = {}
    for b in bulgular:
        wcag_sayilari[b["wcag_kriteri"]] = wcag_sayilari.get(b["wcag_kriteri"], 0) + 1

    # Ortalama çözüm süresi: kayıt anından "Doğrulandı" anına kadar geçen gün
    sureler = []
    for satir in db.execute(
        "SELECT b.olusturma_tarihi, MAX(h.tarih) AS kapanis FROM bulgu b "
        "JOIN durum_gecmisi h ON h.bulgu_id = b.id AND h.yeni_durum = 'dogrulandi' "
        "GROUP BY b.id"
    ):
        fark = datetime.fromisoformat(satir["kapanis"]) - datetime.fromisoformat(satir["olusturma_tarihi"])
        sureler.append(fark.total_seconds() / 86400)

    tarama_bulgulari = [b for b in bulgular if b["kaynak"] == "tarama"]
    otomatik_dogrulanan = db.execute(
        "SELECT COUNT(DISTINCT bulgu_id) FROM dogrulama WHERE yontem = 'otomatik' AND sonuc = 'basarili'"
    ).fetchone()[0]

    return {
        "toplam": len(bulgular),
        "taramayla_bulunan": len(tarama_bulgulari),
        "elle_girilen": len(bulgular) - len(tarama_bulgulari),
        "otomatik_duzeltilen": otomatik_dogrulanan,
        "acik": len(acik_bulgular),
        "kapali": len(bulgular) - len(acik_bulgular),
        "gecikmis": sum(1 for b in bulgular if b["gecikmis"]),
        "durumlara_gore": durum_sayilari,
        "onemlere_gore_acik": onem_sayilari,
        "wcag_kriterlerine_gore": dict(sorted(wcag_sayilari.items(), key=lambda x: -x[1])),
        "ortalama_cozum_suresi_gun": round(sum(sureler) / len(sureler), 2) if sureler else None,
    }


# --- Siteler ----------------------------------------------------------------

def _site_klasoru() -> str:
    return current_app.config["SITE_KLASORU"]


def site_ekle(db: sqlite3.Connection, url: str, ad: str = "", dosya: str | None = None) -> int:
    """Siteyi kaydeder. Aynı adres zaten kayıtlıysa mevcut sitenin numarasını döndürür."""
    url = (url or "").strip()
    if not url.startswith(("http://", "https://")) or not urlparse(url).netloc:
        raise GecersizVeriHatasi("Site adresi http:// veya https:// ile başlayan geçerli bir adres olmalıdır.")
    mevcut = db.execute("SELECT id FROM site WHERE url = ?", (url,)).fetchone()
    if mevcut:
        return mevcut["id"]
    ad = (ad or "").strip() or urlparse(url).netloc
    imlec = db.execute(
        "INSERT INTO site (ad, url, dosya, olusturma_tarihi) VALUES (?, ?, ?, ?)",
        (ad, url, dosya, _simdi()))
    db.commit()
    return imlec.lastrowid


def _site_satiri(db, site_id) -> dict:
    site_id = _tam_sayi(site_id, "site")
    satir = db.execute("SELECT * FROM site WHERE id = ?", (site_id,)).fetchone()
    if satir is None:
        raise BulunamadiHatasi(f"{site_id} numaralı site bulunamadı.")
    return dict(satir)


def _son_tarama(db, site_id) -> dict | None:
    satir = db.execute("SELECT * FROM tarama WHERE site_id = ? ORDER BY id DESC LIMIT 1", (site_id,)).fetchone()
    return dict(satir) if satir else None


def siteleri_listele(db: sqlite3.Connection) -> list[dict]:
    siteler = [dict(s) for s in db.execute("SELECT * FROM site ORDER BY id").fetchall()]
    for s in siteler:
        s["son_tarama"] = _son_tarama(db, s["id"])
        ilk = db.execute("SELECT puan FROM tarama WHERE site_id = ? ORDER BY id LIMIT 1", (s["id"],)).fetchone()
        s["ilk_puan"] = ilk["puan"] if ilk else None
        s["acik_bulgu"] = db.execute(
            "SELECT COUNT(*) FROM bulgu WHERE site_id = ? AND durum != 'dogrulandi'", (s["id"],)).fetchone()[0]
    return siteler


def site_getir(db: sqlite3.Connection, site_id) -> dict:
    site = _site_satiri(db, site_id)
    site["son_tarama"] = _son_tarama(db, site["id"])
    site["taramalar"] = [dict(t) for t in db.execute(
        "SELECT * FROM tarama WHERE site_id = ? ORDER BY id", (site["id"],)).fetchall()]
    site["bulgular"] = bulgulari_listele(db, site_id=site["id"])
    site["barindiriliyor"] = bool(site["dosya"])
    return site


def site_kaynagini_oku(site: dict) -> str:
    """Sitenin HTML kodunu getirir: barındırılan sitede dosyadan, diğerlerinde internetten."""
    if site["dosya"]:
        with open(os.path.join(_site_klasoru(), site["dosya"]), encoding="utf-8", newline="") as f:
            return f.read()
    return sayfa_indir(site["url"])


def sayfa_indir(url: str) -> str:
    istek = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (ErisilebilirlikTakip/1.0; ders projesi)",
        "Accept": "text/html,application/xhtml+xml",
    })
    try:
        with urllib.request.urlopen(istek, timeout=15) as yanit:
            ham = yanit.read(3_000_000)
            kodlama = yanit.headers.get_content_charset() or "utf-8"
    except urllib.error.HTTPError as h:
        raise GecersizVeriHatasi(f"Sayfa açılamadı: site {h.code} hatası döndürdü.") from None
    except (urllib.error.URLError, TimeoutError, OSError) as h:
        sebep = getattr(h, "reason", h)
        raise GecersizVeriHatasi(f"Sayfaya bağlanılamadı ({sebep}). Adresi ve internet bağlantısını kontrol edin.") from None
    return ham.decode(kodlama, errors="replace")


def _site_kaynagini_yaz(site: dict, kaynak: str) -> None:
    with open(os.path.join(_site_klasoru(), site["dosya"]), "w", encoding="utf-8", newline="") as f:
        f.write(kaynak)


def _tarama_kaydet(db, site_id, sorunlar) -> dict:
    puan = tarayici.erisilebilirlik_puani(sorunlar)
    imlec = db.execute(
        "INSERT INTO tarama (site_id, tarih, sorun_sayisi, puan) VALUES (?, ?, ?, ?)",
        (site_id, _simdi(), len(sorunlar), puan))
    return {"id": imlec.lastrowid, "sorun_sayisi": len(sorunlar), "puan": puan}


def site_tara(db: sqlite3.Connection, site_id) -> dict:
    """Siteyi tarar; daha önce kaydedilmemiş her sorunu yeni bulgu olarak ekler."""
    site = _site_satiri(db, site_id)
    sorunlar = tarayici.tara(site_kaynagini_oku(site))
    tarama = _tarama_kaydet(db, site["id"], sorunlar)

    yeni = 0
    sirali = sorted(sorunlar, key=lambda s: ONEM_DERECELERI[s.onem]["sira"])
    for s in sirali:
        # Aynı sorun için kapanmamış bir bulgu varsa tekrar ekleme (mükerrer kayıt önleme)
        acik_kayit = db.execute(
            "SELECT id FROM bulgu WHERE site_id = ? AND kural_kodu = ? AND hedef = ? AND durum != 'dogrulandi'",
            (site["id"], s.kural, s.hedef)).fetchone()
        if acik_kayit:
            continue
        _bulgu_ekle(db, {
            "baslik": s.baslik, "aciklama": s.aciklama, "sayfa_url": site["url"],
            "wcag_kriteri": s.wcag, "onem": s.onem, "kaynak": "tarama", "site_id": site["id"],
            "kural_kodu": s.kural, "hedef": s.hedef, "hatali_kod": s.hatali_kod,
            "onerilen_kod": s.onerilen_kod, "oneri_metni": s.oneri_metni,
        }, "Otomatik taramada bulundu.")
        yeni += 1
    db.commit()
    return {"site_id": site["id"], "bulunan": len(sorunlar), "yeni_bulgu": yeni, "puan": tarama["puan"]}


def url_tara(db: sqlite3.Connection, url: str, ad: str = "") -> dict:
    """Adresi verilen siteyi (gerekirse önce kaydedip) tarar."""
    url = (url or "").strip()
    if url and "://" not in url:
        url = "https://" + url
    site_id = site_ekle(db, url, ad)
    try:
        return site_tara(db, site_id)
    except GecersizVeriHatasi:
        # İlk taraması başarısız olan yeni siteyi listede bırakma
        if not db.execute("SELECT 1 FROM tarama WHERE site_id = ?", (site_id,)).fetchone():
            db.execute("DELETE FROM site WHERE id = ?", (site_id,))
            db.commit()
        raise


# --- Otomatik düzeltme ve doğrulama ----------------------------------------

def _sorun_hala_var_mi(site: dict, bulgu: dict) -> tuple[bool, list]:
    sorunlar = tarayici.tara(site_kaynagini_oku(site))
    var = any(s.kural == bulgu["kural_kodu"] and s.hedef == bulgu["hedef"] for s in sorunlar)
    return var, sorunlar


def _otomatik_dogrula_ic(db, bulgu: dict, site: dict) -> str:
    """Siteyi yeniden tarar; sorun gittiyse bulguyu kapatır, gitmediyse yeniden açar."""
    hala_var, sorunlar = _sorun_hala_var_mi(site, bulgu)
    _tarama_kaydet(db, site["id"], sorunlar)
    sonuc = "basarisiz" if hala_var else "basarili"
    aciklama = ("Yeniden taramada sorun hâlâ bulunuyor." if hala_var
                else "Yeniden taramada sorun bulunmadı.")
    db.execute(
        "INSERT INTO dogrulama (bulgu_id, dogrulayan_id, yontem, sonuc, aciklama, tarih) "
        "VALUES (?, NULL, 'otomatik', ?, ?, ?)",
        (bulgu["id"], sonuc, aciklama, _simdi()))
    bulgu = _bulgu_satiri(db, bulgu["id"])
    _durum_degistir(db, bulgu, "yeniden_acildi" if hala_var else "dogrulandi", f"Otomatik doğrulama: {aciklama}")
    return sonuc


def _tarama_bulgusu_ve_sitesi(db, bulgu_id) -> tuple[dict, dict]:
    bulgu = _bulgu_satiri(db, bulgu_id)
    if not bulgu["kural_kodu"] or not bulgu["site_id"]:
        raise KuralIhlaliHatasi("Bu bulgu elle girilmiş; otomatik işlem yalnızca taramayla bulunan bulgularda yapılabilir.")
    return bulgu, _site_satiri(db, bulgu["site_id"])


def otomatik_duzelt(db: sqlite3.Connection, bulgu_id, metin: str | None = None) -> dict:
    """Sorunu sitenin kodunda düzeltir, ardından yeniden tarayarak doğrular."""
    bulgu, site = _tarama_bulgusu_ve_sitesi(db, bulgu_id)
    if not site["dosya"]:
        raise KuralIhlaliHatasi(
            "Bu site sistemde barındırılmıyor; kodunu yalnızca sitenin sahibi değiştirebilir. "
            "Önerilen düzeltilmiş kodu site sahibine iletin.")
    gecis_kontrol_et(bulgu["durum"], "duzeltildi")

    try:
        yeni_kaynak = tarayici.duzelt(site_kaynagini_oku(site), bulgu["kural_kodu"], bulgu["hedef"], metin)
    except tarayici.DuzeltmeHatasi as h:
        raise KuralIhlaliHatasi(str(h)) from None
    _site_kaynagini_yaz(site, yeni_kaynak)

    not_metni = "Sistem tarafından otomatik düzeltildi." + (f" Kullanılan metin: \"{metin.strip()}\"" if metin and metin.strip() else "")
    _durum_degistir(db, bulgu, "duzeltildi", not_metni)
    db.execute("UPDATE gorev SET duzeltme_notu = ? WHERE bulgu_id = ? AND aktif = 1", (not_metni, bulgu["id"]))
    sonuc = _otomatik_dogrula_ic(db, bulgu, site)
    db.commit()
    return {"bulgu_id": bulgu["id"], "dogrulama": sonuc}


def otomatik_dogrula(db: sqlite3.Connection, bulgu_id) -> dict:
    """'Düzeltildi' durumundaki bulguyu siteyi yeniden tarayarak doğrular (elle düzeltmeler için)."""
    bulgu, site = _tarama_bulgusu_ve_sitesi(db, bulgu_id)
    if bulgu["durum"] != "duzeltildi":
        raise GecersizDurumGecisiHatasi(
            f"Yalnızca 'Düzeltildi' durumundaki bulgular doğrulanabilir (mevcut: '{DURUMLAR[bulgu['durum']]}').")
    sonuc = _otomatik_dogrula_ic(db, bulgu, site)
    db.commit()
    return {"bulgu_id": bulgu["id"], "dogrulama": sonuc}


def tumunu_duzelt(db: sqlite3.Connection, site_id) -> dict:
    """Sitenin otomatik düzeltilebilir tüm açık bulgularını sırayla düzeltir."""
    site = _site_satiri(db, site_id)
    if not site["dosya"]:
        raise KuralIhlaliHatasi("Bu site sistemde barındırılmadığı için otomatik düzeltilemez.")
    adaylar = db.execute(
        "SELECT id FROM bulgu WHERE site_id = ? AND kural_kodu IS NOT NULL "
        "AND durum IN ('acik', 'atandi', 'yeniden_acildi') ORDER BY id", (site["id"],)).fetchall()
    sonuc = {"duzeltilen": 0, "basarisiz": 0}
    for satir in adaylar:
        try:
            r = otomatik_duzelt(db, satir["id"])
            sonuc["duzeltilen" if r["dogrulama"] == "basarili" else "basarisiz"] += 1
        except KuralIhlaliHatasi:
            sonuc["basarisiz"] += 1
    return sonuc
