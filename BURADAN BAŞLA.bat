@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Kamil Esen Kuyumculuk - Fiyat Ekrani
color 1F

:menu
cls
set "SURUM=?"
if exist "VERSION" set /p SURUM=<"VERSION"
echo.
echo   ============================================================
echo      KAMIL ESEN KUYUMCULUK  -  CANLI FIYAT EKRANI   (surum %SURUM%)
echo   ============================================================
echo.
if not exist ".venv\Scripts\python.exe" (
  echo      ^>^>^> ILK KEZ mi kullaniyorsunuz? Once 1'e basin. ^<^<^<
  echo.
)
echo      1  Ilk kurulum  (bir kez yapilir, internet gerekir)
echo      2  Fiyat ekranini ac  (TV, cikmak icin ESC)
echo      3  Fiyat yonetimi  (kar, yuvarlama, urun ekleme)
echo      4  Yonetim sifresini degistir
echo      5  Masaustune kisayollari yeniden koy
echo      6  TV bilgisayari ayarlari  (acilista baslat, uyku kapali)
echo      7  Kontrol et  (baglanti ve fiyatlar dogru mu?)
echo      8  Kullanim kilavuzunu ac
echo      9  Fiyat ekranini ve sunucuyu kapat
echo      G  Guncelleme yukle  (size gonderilen guncelleme dosyasini kurar)
echo      U  Laptoptan yonetim  (ayni Wi-Fi'deki laptoptan fiyat ayari)
echo      0  Cikis
echo.
choice /c 1234567890GU /n /m "   Seciminiz (bir rakam, G veya U tuslayin): "
set "SECIM=%errorlevel%"
if "%SECIM%"=="10" exit /b 0
if "%SECIM%"=="11" goto :guncelle
if "%SECIM%"=="12" call :kurulu && powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\uzaktan_yonetim.ps1"
if "%SECIM%"=="1" call "scripts\kurulum.bat"
if "%SECIM%"=="2" call :kurulu && call "scripts\baslat.bat"
if "%SECIM%"=="3" call :kurulu && call "scripts\admin_ac.bat"
if "%SECIM%"=="4" call :sifre
if "%SECIM%"=="5" powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\kisayol.ps1" & pause
if "%SECIM%"=="6" call "scripts\tv_kurulum.bat"
if "%SECIM%"=="7" call :kontrol
if "%SECIM%"=="8" start "" "%~dp0KULLANIM KILAVUZU.html"
if "%SECIM%"=="9" call "scripts\kapat.bat" & pause
goto menu

:guncelle
rem Guncelleme bu menunun dosyasini da degistirir; bu yuzden ayri pencerede baslatilip menu kapatilir
call :kurulu || goto menu
start "Kuyumcu Guncelleme" powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\guncelleme_yukle.ps1"
exit

:kurulu
if exist ".venv\Scripts\python.exe" exit /b 0
echo.
echo   Kurulum henuz yapilmamis. Once kurulum yapilacak.
pause
call "scripts\kurulum.bat"
exit /b 1

:sifre
powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\sifre.ps1"
pause
exit /b 0

:kontrol
call :kurulu || exit /b 0
curl.exe -s -o nul "http://127.0.0.1:8000/api/health"
if errorlevel 1 (
  echo.
  echo   Sunucu kapali. Once 2 ile fiyat ekranini acin, sonra tekrar kontrol edin.
  pause
  exit /b 0
)
set "PYTHONIOENCODING=utf-8"
".venv\Scripts\python.exe" "scripts\veri_kontrol.py"
pause
exit /b 0
