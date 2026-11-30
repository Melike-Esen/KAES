@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."
title Fiyat Yonetimi

set "PORT=8000"
set "URL=http://127.0.0.1:%PORT%/"

if not exist ".venv\Scripts\python.exe" (
  echo Kurulum henuz yapilmamis. Kurulum baslatiliyor...
  call "%~dp0kurulum.bat"
  exit /b
)

rem Sifre hic belirlenmediyse once onu sor
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0sifre.ps1" -SadeceYoksa

rem Sunucu kapaliysa baslat
curl.exe -s -o nul "%URL%api/health" && goto :ac
echo Sunucu baslatiliyor...
start "Kuyumcu Ekran Sunucu" /min "%~dp0sunucu.bat"
set /a DENEME=0
:bekle
ping -n 2 127.0.0.1 >nul
curl.exe -s -o nul "%URL%api/health" && goto :ac
set /a DENEME+=1
if %DENEME% LSS 30 goto :bekle
echo HATA: Sunucu baslamadi.
pause
exit /b 1

:ac
rem Normal tarayici penceresinde yonetim paneli (kullanici adi: herhangi bir sey, sifre: yonetim sifresi)
start "" "%URL%admin"
exit /b 0
