"""Servis katmanı: bulgu, görev ve doğrulama işlemlerinin iş mantığı.

API ve web arayüzü yalnızca bu fonksiyonları çağırır; veritabanına
doğrudan SQL yazmazlar. Bu sayede iş mantığı tek bir yerde toplanır.
"""

import sqlite3
from datetime import date, datetime

from .hatalar import BulunamadiHatasi, GecersizVeriHatasi, KuralIhlaliHatasi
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


def bulgu_olustur(db: sqlite3.Connection, veri: dict) -> int:
    temiz = bulgu_verisini_dogrula(veri)
    olusturan_id = veri.get("olusturan_id") if isinstance(veri, dict) else None
    if olusturan_id not in (None, ""):
        olusturan_id = kullanici_getir(db, olusturan_id)["id"]
    else:
        olusturan_id = None

    zaman = _simdi()
    imlec = db.execute(
        "INSERT INTO bulgu (baslik, aciklama, sayfa_url, wcag_kriteri, onem, durum, "
        "olusturan_id, olusturma_tarihi, guncelleme_tarihi) "
        "VALUES (?, ?, ?, ?, ?, 'acik', ?, ?, ?)",
        (temiz["baslik"], temiz["aciklama"], temiz["sayfa_url"], temiz["wcag_kriteri"],
         temiz["onem"], olusturan_id, zaman, zaman),
    )
    bulgu_id = imlec.lastrowid
    _durum_gecmisine_yaz(db, bulgu_id, None, "acik", "Bulgu kaydedildi.")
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
        "SELECT d.*, k.ad AS dogrulayan_ad FROM dogrulama d "
        "JOIN kullanici k ON k.id = d.dogrulayan_id WHERE d.bulgu_id = ? ORDER BY d.id",
        (bulgu["id"],)).fetchall()]
    bulgu["gecmis"] = [dict(s) for s in db.execute(
        "SELECT * FROM durum_gecmisi WHERE bulgu_id = ? ORDER BY id", (bulgu["id"],)).fetchall()]
    son_tarih = bulgu["aktif_gorev"]["son_tarih"] if bulgu["aktif_gorev"] else None
    bulgu["gecikmis"] = gecikmis_mi(son_tarih, bulgu["durum"], bugun)
    return bulgu


def bulgulari_listele(db: sqlite3.Connection, onem=None, durum=None, atanan_id=None,
                      bugun: date | None = None) -> list[dict]:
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

    where = ("WHERE " + " AND ".join(kosullar)) if kosullar else ""
    sorgu = (
        "SELECT b.*, g.atanan_id, g.son_tarih, k.ad AS atanan_ad "
        "FROM bulgu b "
        "LEFT JOIN gorev g ON g.bulgu_id = b.id AND g.aktif = 1 "
        "LEFT JOIN kullanici k ON k.id = g.atanan_id "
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
        "INSERT INTO dogrulama (bulgu_id, dogrulayan_id, sonuc, aciklama, tarih) "
        "VALUES (?, ?, ?, ?, ?)",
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

    return {
        "toplam": len(bulgular),
        "acik": len(acik_bulgular),
        "kapali": len(bulgular) - len(acik_bulgular),
        "gecikmis": sum(1 for b in bulgular if b["gecikmis"]),
        "durumlara_gore": durum_sayilari,
        "onemlere_gore_acik": onem_sayilari,
        "wcag_kriterlerine_gore": dict(sorted(wcag_sayilari.items(), key=lambda x: -x[1])),
        "ortalama_cozum_suresi_gun": round(sum(sureler) / len(sureler), 2) if sureler else None,
    }
