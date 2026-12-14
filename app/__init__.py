"""Dijital Erişilebilirlik Hata Takip Sistemi - uygulama fabrikası."""

import os

from flask import Flask, jsonify, render_template, request

from . import db
from .db import ORNEK_SITE_URL
from .kurallar import (DOGRULAMA_SONUCLARI, DURUMLAR, IZINLI_GECISLER, ONEM_DERECELERI,
                       ROLLER, WCAG_KRITERLERI)
from .tarayici import KURALLAR as TARAMA_KURALLARI


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "gelistirme-anahtari"),
        DATABASE=os.path.join(app.instance_path, "takip.sqlite"),
        # Sistemin barındırdığı (ve otomatik düzeltebildiği) sitelerin çalışma kopyaları
        SITE_KLASORU=os.path.join(app.instance_path, "siteler"),
    )
    if test_config:
        app.config.update(test_config)
    os.makedirs(app.instance_path, exist_ok=True)

    # JSON çıktısında Türkçe karakterler okunur kalsın, alan sırası korunsun
    app.json.ensure_ascii = False
    app.json.sort_keys = False

    db.init_app(app)

    from .api import api_bp
    from .web import web_bp
    app.register_blueprint(api_bp)
    app.register_blueprint(web_bp)

    @app.context_processor
    def sabitler():
        # Şablonlarda etiketleri göstermek için sabitleri her sayfaya aktarır
        return {
            "ONEM_DERECELERI": ONEM_DERECELERI,
            "DURUMLAR": DURUMLAR,
            "IZINLI_GECISLER": IZINLI_GECISLER,
            "ROLLER": ROLLER,
            "DOGRULAMA_SONUCLARI": DOGRULAMA_SONUCLARI,
            "WCAG_KRITERLERI": WCAG_KRITERLERI,
            "TARAMA_KURALLARI": TARAMA_KURALLARI,
            "ornek_url": ORNEK_SITE_URL,
        }

    @app.errorhandler(404)
    def bulunamadi(_hata):
        if request.path.startswith("/api/"):
            return jsonify({"hata": "İstenen adres bulunamadı."}), 404
        return render_template("404.html"), 404

    return app
