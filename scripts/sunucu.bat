@echo off
chcp 65001 >nul
title Kuyumcu Ekran Sunucu
cd /d "%~dp0.."
rem Sunucu bekcisi: sunucu kapanirsa 5 sn sonra yeniden baslatir.
rem Baska bir sunucu zaten calisiyorsa (ornegin kisayola iki kez tiklandiysa) beklemede kalir,
rem o kapanirsa devreye girer. Bu pencereyi kapatmak bu bekciyi durdurur.
if not defined PORT set "PORT=8000"
if not exist logs mkdir logs
:dongu
curl.exe -s -o nul "http://127.0.0.1:%PORT%/api/health"
if not errorlevel 1 (
  ping -n 11 127.0.0.1 >nul
  goto dongu
)
echo [%date% %time%] Sunucu baslatiliyor...
".venv\Scripts\python.exe" -m backend.app.main
echo [%date% %time%] Sunucu kapandi (kod %errorlevel%). 5 sn sonra yeniden baslatilacak...
echo [%date% %time%] Sunucu kapandi, kod %errorlevel%, yeniden baslatiliyor>> "logs\bekci.log"
ping -n 6 127.0.0.1 >nul
goto dongu
