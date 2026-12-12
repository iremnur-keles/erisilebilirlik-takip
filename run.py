"""Uygulamayı başlatır. Veritabanı yoksa oluşturur ve örnek verileri yükler.

Kullanım:  python run.py
Ardından tarayıcıda http://127.0.0.1:5000 adresini açın.
"""

from app import create_app
from app.db import init_db, ornek_veri_yukle, veritabani_bos_mu

app = create_app()

if __name__ == "__main__":
    with app.app_context():
        if veritabani_bos_mu():
            init_db()
            ornek_veri_yukle()
            print("Veritabanı oluşturuldu ve örnek veriler yüklendi.")
    app.run(debug=True)
