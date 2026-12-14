"""Uygulamayı başlatır. Veritabanı yoksa ya da eski sürümdeyse oluşturur ve örnek verileri yükler.

Kullanım:  python run.py
Ardından tarayıcıda http://127.0.0.1:5000 adresini açın.
"""

from app import create_app
from app.db import demo_sifirla, sema_guncel_mi

app = create_app()

if __name__ == "__main__":
    with app.app_context():
        if not sema_guncel_mi():
            demo_sifirla()
            print("Veritabanı oluşturuldu ve örnek veriler yüklendi.")
    app.run(debug=True)
