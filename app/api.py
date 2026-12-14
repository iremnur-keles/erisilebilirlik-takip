"""REST API (JSON). Diğer sistemler ve otomatik testler bu uç noktaları kullanır."""

from flask import Blueprint, jsonify, request

from . import servis
from .db import get_db
from .hatalar import GecersizVeriHatasi, UygulamaHatasi

api_bp = Blueprint("api", __name__, url_prefix="/api")


@api_bp.errorhandler(UygulamaHatasi)
def uygulama_hatasi(hata: UygulamaHatasi):
    """Tüm uygulama hatalarını {"hata": "..."} biçiminde ve doğru HTTP koduyla döndürür."""
    return jsonify({"hata": hata.mesaj}), hata.durum_kodu


def _json_govde() -> dict:
    veri = request.get_json(silent=True)
    if not isinstance(veri, dict):
        raise GecersizVeriHatasi("İstek gövdesi geçerli bir JSON nesnesi olmalıdır.")
    return veri


@api_bp.get("/kullanicilar")
def kullanicilar():
    return jsonify(servis.kullanicilari_listele(get_db()))


@api_bp.get("/bulgular")
def bulgu_listesi():
    bulgular = servis.bulgulari_listele(
        get_db(),
        onem=request.args.get("onem"),
        durum=request.args.get("durum"),
        atanan_id=request.args.get("atanan_id"),
        site_id=request.args.get("site_id"),
    )
    return jsonify(bulgular)


@api_bp.post("/bulgular")
def bulgu_ekle():
    db = get_db()
    bulgu_id = servis.bulgu_olustur(db, _json_govde())
    return jsonify(servis.bulgu_getir(db, bulgu_id)), 201


@api_bp.get("/bulgular/<int:bulgu_id>")
def bulgu_detay(bulgu_id: int):
    return jsonify(servis.bulgu_getir(get_db(), bulgu_id))


@api_bp.post("/bulgular/<int:bulgu_id>/gorev")
def gorev_ata(bulgu_id: int):
    veri = _json_govde()
    db = get_db()
    servis.gorev_ata(db, bulgu_id, veri.get("atanan_id"), veri.get("son_tarih"))
    return jsonify(servis.bulgu_getir(db, bulgu_id))


@api_bp.post("/bulgular/<int:bulgu_id>/duzeltildi")
def duzeltildi(bulgu_id: int):
    veri = _json_govde()
    db = get_db()
    servis.duzeltildi_isaretle(db, bulgu_id, veri.get("duzeltme_notu", ""))
    return jsonify(servis.bulgu_getir(db, bulgu_id))


@api_bp.post("/bulgular/<int:bulgu_id>/dogrulama")
def dogrulama(bulgu_id: int):
    veri = _json_govde()
    db = get_db()
    servis.dogrula(db, bulgu_id, veri.get("dogrulayan_id"), veri.get("sonuc", ""),
                   veri.get("aciklama", ""))
    return jsonify(servis.bulgu_getir(db, bulgu_id))


# --- Site tarama ve otomatik düzeltme -----------------------------------------

@api_bp.get("/siteler")
def site_listesi():
    return jsonify(servis.siteleri_listele(get_db()))


@api_bp.post("/siteler/tara")
def url_tara():
    """Gövde: {"url": "https://...", "ad": "isteğe bağlı"}. Site yoksa kaydeder ve tarar."""
    veri = _json_govde()
    sonuc = servis.url_tara(get_db(), veri.get("url", ""), veri.get("ad", ""))
    return jsonify(sonuc), 201


@api_bp.get("/siteler/<int:site_id>")
def site_detay(site_id: int):
    return jsonify(servis.site_getir(get_db(), site_id))


@api_bp.post("/siteler/<int:site_id>/tara")
def site_tara(site_id: int):
    return jsonify(servis.site_tara(get_db(), site_id))


@api_bp.post("/siteler/<int:site_id>/tumunu-duzelt")
def tumunu_duzelt(site_id: int):
    return jsonify(servis.tumunu_duzelt(get_db(), site_id))


@api_bp.post("/bulgular/<int:bulgu_id>/otomatik-duzelt")
def otomatik_duzelt(bulgu_id: int):
    veri = request.get_json(silent=True) or {}
    db = get_db()
    servis.otomatik_duzelt(db, bulgu_id, veri.get("metin") if isinstance(veri, dict) else None)
    return jsonify(servis.bulgu_getir(db, bulgu_id))


@api_bp.post("/bulgular/<int:bulgu_id>/otomatik-dogrula")
def otomatik_dogrula(bulgu_id: int):
    db = get_db()
    servis.otomatik_dogrula(db, bulgu_id)
    return jsonify(servis.bulgu_getir(db, bulgu_id))


@api_bp.get("/istatistik")
def istatistik():
    return jsonify(servis.istatistik(get_db()))
