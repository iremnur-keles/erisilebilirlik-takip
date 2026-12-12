"""Web arayüzü: kullanıcıların tarayıcıdan sistemi kullandığı HTML sayfaları."""

import os

from flask import (Blueprint, abort, current_app, flash, redirect, render_template,
                   request, send_from_directory, url_for)

from . import servis
from .db import get_db
from .hatalar import BulunamadiHatasi, UygulamaHatasi

web_bp = Blueprint("web", __name__)


@web_bp.get("/")
def bulgu_listesi():
    db = get_db()
    filtreler = {
        "onem": request.args.get("onem", ""),
        "durum": request.args.get("durum", ""),
        "atanan_id": request.args.get("atanan_id", ""),
    }
    try:
        bulgular = servis.bulgulari_listele(db, **filtreler)
    except UygulamaHatasi as hata:
        flash(hata.mesaj, "hata")
        bulgular = servis.bulgulari_listele(db)
    return render_template("liste.html", bulgular=bulgular, filtreler=filtreler,
                           kullanicilar=servis.kullanicilari_listele(db))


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


def _islem_yap(bulgu_id: int, islem, basari_mesaji: str):
    """Ortak kalıp: işlemi dene, hata olursa kullanıcıya göster, detay sayfasına dön."""
    try:
        islem()
        flash(basari_mesaji, "basari")
    except BulunamadiHatasi:
        abort(404)
    except UygulamaHatasi as hata:
        flash(hata.mesaj, "hata")
    return redirect(url_for("web.bulgu_detay", bulgu_id=bulgu_id))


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


@web_bp.get("/istatistik")
def istatistik():
    return render_template("istatistik.html", ist=servis.istatistik(get_db()))


@web_bp.get("/ornek-site")
def ornek_site():
    """Sunumda incelenecek, bilerek erişilebilirlik hataları içeren örnek sayfa."""
    klasor = os.path.join(current_app.root_path, "..", "ornek-site")
    return send_from_directory(os.path.abspath(klasor), "index.html")
