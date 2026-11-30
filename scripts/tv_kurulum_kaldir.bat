@echo off
chcp 65001 >nul
setlocal
set "KISAYOL=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Kuyumcu Ekran.lnk"
if exist "%KISAYOL%" (del "%KISAYOL%" & echo [OK] Otomatik baslatma kaldirildi.) else (echo Otomatik baslatma zaten kapali.)
echo Uyku ayarlarini geri almak icin: Ayarlar ^> Sistem ^> Guc ve uyku.
pause
