"""Web arayüzü: kullanıcıların tarayıcıdan sistemi kullandığı HTML sayfaları."""

import os

from flask import (Blueprint, abort, current_app, flash, redirect, render_template,
                   request, send_from_directory, url_for)

from . import servis
from .db import ORNEK_SITE_DOSYASI, demo_sifirla, get_db, ornek_siteyi_sifirla
from .hatalar import BulunamadiHatasi, UygulamaHatasi

web_bp = Blueprint("web", __name__)


@web_bp.get("/")
def bulgu_listesi():
    db = get_db()
    filtreler = {
        "onem": request.args.get("onem", ""),
        "durum": request.args.get("durum", ""),
        "atanan_id": request.args.get("atanan_id", ""),
        "site_id": request.args.get("site_id", ""),
    }
    try:
        bulgular = servis.bulgulari_listele(db, **filtreler)
    except UygulamaHatasi as hata:
        flash(hata.mesaj, "hata")
        bulgular = servis.bulgulari_listele(db)
    return render_template("liste.html", bulgular=bulgular, filtreler=filtreler,
                           kullanicilar=servis.kullanicilari_listele(db),
                           siteler=servis.siteleri_listele(db))


# --- Site tarama -------------------------------------------------------------

@web_bp.post("/tara")
def url_tara():
    """Ana sayfadaki arama çubuğundan gelen adresi tarar."""
    url = request.form.get("url", "")
    try:
        sonuc = servis.url_tara(get_db(), url, request.form.get("ad", ""))
    except UygulamaHatasi as hata:
        flash(hata.mesaj, "hata")
        return redirect(request.referrer or url_for("web.siteler"))
    _tarama_mesaji(sonuc)
    return redirect(url_for("web.site_detay", site_id=sonuc["site_id"]))


def _tarama_mesaji(sonuc: dict) -> None:
    if sonuc["bulunan"] == 0:
        flash(f"Tarama tamamlandı: hiç sorun bulunmadı. Erişilebilirlik puanı {sonuc['puan']}/100.", "basari")
    else:
        flash(f"Tarama tamamlandı: {sonuc['bulunan']} sorun bulundu, {sonuc['yeni_bulgu']} yeni bulgu kaydedildi. "
              f"Erişilebilirlik puanı {sonuc['puan']}/100.", "basari")


@web_bp.get("/siteler")
def siteler():
    return render_template("siteler.html", siteler=servis.siteleri_listele(get_db()))


@web_bp.get("/site/<int:site_id>")
def site_detay(site_id: int):
    try:
        site = servis.site_getir(get_db(), site_id)
    except BulunamadiHatasi:
        abort(404)
    return render_template("site.html", site=site)


@web_bp.post("/site/<int:site_id>/tara")
def site_tara(site_id: int):
    try:
        _tarama_mesaji(servis.site_tara(get_db(), site_id))
    except BulunamadiHatasi:
        abort(404)
    except UygulamaHatasi as hata:
        flash(hata.mesaj, "hata")
    return redirect(url_for("web.site_detay", site_id=site_id))


@web_bp.post("/site/<int:site_id>/tumunu-duzelt")
def tumunu_duzelt(site_id: int):
    try:
        sonuc = servis.tumunu_duzelt(get_db(), site_id)
        flash(f"{sonuc['duzeltilen']} bulgu otomatik düzeltildi ve doğrulandı."
              + (f" {sonuc['basarisiz']} bulgu düzeltilemedi." if sonuc["basarisiz"] else ""), "basari")
    except BulunamadiHatasi:
        abort(404)
    except UygulamaHatasi as hata:
        flash(hata.mesaj, "hata")
    return redirect(url_for("web.site_detay", site_id=site_id))


@web_bp.post("/demo-sifirla")
def demo_verilerini_sifirla():
    demo_sifirla()
    flash("Demo verileri sıfırlandı: örnek site ilk (hatalı) haline döndü, taramalar silindi.", "basari")
    return redirect(url_for("web.siteler"))


# --- Bulgular -----------------------------------------------------------------

@web_bp.route("/bulgu/yeni", methods=["GET", "POST"])
def bulgu_yeni():
    db = get_db()
    kullanicilar = servis.kullanicilari_listele(db)
    if request.method == "POST":
        try:
            bulgu_id = servis.bulgu_olustur(db, request.form.to_dict())
        except UygulamaHatasi as hata:
            flash(hata.mesaj, "hata")
            return render_template("yeni.html", form=request.form, kullanicilar=kullanicilar), 400
        flash("Bulgu kaydedildi.", "basari")
        return redirect(url_for("web.bulgu_detay", bulgu_id=bulgu_id))
    return render_template("yeni.html", form={}, kullanicilar=kullanicilar)


@web_bp.get("/bulgu/<int:bulgu_id>")
def bulgu_detay(bulgu_id: int):
    db = get_db()
    try:
        bulgu = servis.bulgu_getir(db, bulgu_id)
    except BulunamadiHatasi:
        abort(404)
    return render_template("detay.html", bulgu=bulgu, kullanicilar=servis.kullanicilari_listele(db))


def _islem_yap(bulgu_id: int, islem, basari_mesaji, hedef=None):
    """Ortak kalıp: işlemi dene, hata olursa kullanıcıya göster, sayfaya geri dön."""
    try:
        sonuc = islem()
        flash(basari_mesaji(sonuc) if callable(basari_mesaji) else basari_mesaji, "basari")
    except BulunamadiHatasi:
        abort(404)
    except UygulamaHatasi as hata:
        flash(hata.mesaj, "hata")
    return redirect(hedef or url_for("web.bulgu_detay", bulgu_id=bulgu_id))


@web_bp.post("/bulgu/<int:bulgu_id>/ata")
def gorev_ata(bulgu_id: int):
    f = request.form
    return _islem_yap(bulgu_id, lambda: servis.gorev_ata(
        get_db(), bulgu_id, f.get("atanan_id"), f.get("son_tarih") or None), "Görev atandı.")


@web_bp.post("/bulgu/<int:bulgu_id>/duzeltildi")
def duzeltildi(bulgu_id: int):
    return _islem_yap(bulgu_id, lambda: servis.duzeltildi_isaretle(
        get_db(), bulgu_id, request.form.get("duzeltme_notu", "")), "Bulgu 'Düzeltildi' olarak işaretlendi.")


@web_bp.post("/bulgu/<int:bulgu_id>/dogrula")
def dogrula(bulgu_id: int):
    f = request.form
    return _islem_yap(bulgu_id, lambda: servis.dogrula(
        get_db(), bulgu_id, f.get("dogrulayan_id"), f.get("sonuc", ""), f.get("aciklama", "")),
        "Doğrulama kaydedildi.")


def _otomatik_mesaj(sonuc: dict) -> str:
    if sonuc["dogrulama"] == "basarili":
        return "Sorun otomatik düzeltildi. Sayfa yeniden tarandı, sorun artık yok: bulgu doğrulandı ve kapandı."
    return "Düzeltme denendi ama yeniden taramada sorun hâlâ bulunuyor; bulgu yeniden açıldı."


@web_bp.post("/bulgu/<int:bulgu_id>/otomatik-duzelt")
def otomatik_duzelt(bulgu_id: int):
    hedef = None
    if request.form.get("geri") == "site" and request.form.get("site_id"):
        hedef = url_for("web.site_detay", site_id=request.form["site_id"])
    return _islem_yap(bulgu_id, lambda: servis.otomatik_duzelt(
        get_db(), bulgu_id, request.form.get("metin")), _otomatik_mesaj, hedef)


@web_bp.post("/bulgu/<int:bulgu_id>/otomatik-dogrula")
def otomatik_dogrula(bulgu_id: int):
    return _islem_yap(bulgu_id, lambda: servis.otomatik_dogrula(get_db(), bulgu_id), _otomatik_mesaj)


@web_bp.get("/istatistik")
def istatistik():
    db = get_db()
    return render_template("istatistik.html", ist=servis.istatistik(db), siteler=servis.siteleri_listele(db))


@web_bp.get("/ornek-site")
def ornek_site():
    """Sistemin barındırdığı örnek sitenin GÜNCEL (düzeltilmiş olabilir) kopyasını gösterir."""
    klasor = current_app.config["SITE_KLASORU"]
    if not os.path.exists(os.path.join(klasor, ORNEK_SITE_DOSYASI)):
        ornek_siteyi_sifirla()
    yanit = send_from_directory(klasor, ORNEK_SITE_DOSYASI, max_age=0)
    yanit.headers["Cache-Control"] = "no-store"
    return yanit
