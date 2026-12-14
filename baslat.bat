@echo off
REM Erisilebilirlik Hata Takip Sistemi - baslatma dosyasi
REM Cift tiklayinca sunucuyu baslatir ve tarayiciyi acar.
cd /d "%~dp0"
call venv\Scripts\activate
start "" cmd /c "timeout /t 3 >nul & start http://127.0.0.1:5000"
echo Uygulama baslatiliyor... Kapatmak icin bu pencereyi kapatin.
python run.py
pause
