@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."
title Kuyumcu Ekran

rem --- Ayarlar ---
set "PORT=8000"
set "URL=http://127.0.0.1:%PORT%/"

if not exist ".venv\Scripts\python.exe" (
  echo Kurulum henuz yapilmamis. Kurulum baslatiliyor...
  call "%~dp0kurulum.bat"
  exit /b
)

rem Sunucu zaten calisiyorsa tekrar baslatma
curl.exe -s -o nul "%URL%api/health" && goto :tarayici

echo Sunucu baslatiliyor...
start "Kuyumcu Ekran Sunucu" /min "%~dp0sunucu.bat"

rem Sunucu hazir olana kadar bekle (en fazla ~30 sn)
set /a DENEME=0
:bekle
ping -n 2 127.0.0.1 >nul
curl.exe -s -o nul "%URL%api/health" && goto :tarayici
set /a DENEME+=1
if %DENEME% LSS 30 goto :bekle
echo HATA: Sunucu baslamadi. "Kuyumcu Menu" kisayolundan 7 (Kontrol) secin
echo veya logs\sunucu.log dosyasini destek veren kisiye gonderin.
pause
exit /b 1

:tarayici
set "PROFIL=%LocalAppData%\KuyumcuEkranChrome"
set "CHROME="
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set "CHROME=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if not defined CHROME if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" set "CHROME=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if not defined CHROME if exist "%LocalAppData%\Google\Chrome\Application\chrome.exe" set "CHROME=%LocalAppData%\Google\Chrome\Application\chrome.exe"
if defined CHROME goto :chrome

rem Chrome yoksa Windows ile gelen Edge kullanilir
set "EDGE="
if exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" set "EDGE=%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
if not defined EDGE if exist "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" set "EDGE=%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
if defined EDGE (
  start "" "%EDGE%" --kiosk "%URL%" --edge-kiosk-type=fullscreen --user-data-dir="%PROFIL%-Edge" ^
    --no-first-run --disable-session-crashed-bubble --noerrdialogs --disable-features=Translate
  exit /b 0
)
echo Chrome veya Edge bulunamadi; varsayilan tarayici aciliyor.
start "" "%URL%"
exit /b 0

:chrome
rem Ayri profil: normal Chrome acikken de tam ekran calisir, "geri yukle" balonu cikmaz.
start "" "%CHROME%" --kiosk "%URL%" --user-data-dir="%PROFIL%" ^
  --no-first-run --no-default-browser-check --disable-session-crashed-bubble ^
  --disable-infobars --noerrdialogs --disable-translate --overscroll-history-navigation=0 ^
  --disable-features=Translate,TranslateUI
exit /b 0
