@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."
title Kuyumcu Ekran - Kurulum
color 1F
cls
echo ================================================================
echo    KUYUMCU FIYAT EKRANI - KURULUM
echo ================================================================
echo  Bu islem bir kez yapilir. Internet baglantisi gereklidir.
echo  Toplam 2-5 dakika surebilir. Pencereyi KAPATMAYIN.
echo ================================================================
echo.

rem Internetten indirilen dosyalardaki "engelli" isaretini kaldir (her seferinde uyari cikmasin)
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -LiteralPath '%CD%' -Recurse -File | Unblock-File" >nul 2>nul

rem Eski bir surum acik kaldiysa (ekran/sunucu) kapat: yoksa yeni kurulum eski sunucuya baglanir
call "%~dp0kapat.bat" >nul 2>nul

echo [1/5] Python kontrol ediliyor...
call "%~dp0python_bul.bat"
if defined PYEXE goto :python_tamam
echo       Python bulunamadi. Otomatik kuruluyor (izin isterse EVET deyin)...
where winget >nul 2>nul
if errorlevel 1 goto :python_elle
winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
call "%~dp0python_bul.bat"
if defined PYEXE goto :python_tamam
:python_elle
echo.
echo  [!] Python otomatik kurulamadi. Simdi indirme sayfasi acilacak:
echo      1. Sari "Download Python" dugmesine basin, inen dosyayi calistirin.
echo      2. ILK EKRANDA en alttaki "Add python.exe to PATH" kutusunu ISARETLEYIN.
echo      3. "Install Now" deyin, bitince bu pencereyi kapatip kurulumu tekrar baslatin.
start "" "https://www.python.org/downloads/"
pause
exit /b 1

:python_tamam
echo       [OK] Python hazir.
echo.
echo [2/5] Program dosyalari hazirlaniyor (1-3 dakika)...
if not exist ".venv\Scripts\python.exe" (
  %PYEXE% -m venv .venv
  if errorlevel 1 goto :hata
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q --upgrade pip
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 goto :hata_internet
echo       [OK] Program dosyalari hazir.
echo.

echo [3/5] Tarayici kontrol ediliyor...
set "TARAYICI="
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set "TARAYICI=Chrome"
if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" set "TARAYICI=Chrome"
if exist "%LocalAppData%\Google\Chrome\Application\chrome.exe" set "TARAYICI=Chrome"
if not defined TARAYICI if exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" set "TARAYICI=Edge"
if not defined TARAYICI if exist "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" set "TARAYICI=Edge"
if defined TARAYICI (echo       [OK] %TARAYICI% kullanilacak.) else (echo       [!] Chrome veya Edge bulunamadi; varsayilan tarayici kullanilacak.)
echo.

echo [4/5] Yonetim paneli sifresi...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0sifre.ps1" -SadeceYoksa
if errorlevel 1 goto :hata
echo.

echo [5/5] Masaustu kisayollari olusturuluyor...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0kisayol.ps1"
echo.
echo ================================================================
echo    KURULUM TAMAMLANDI
echo ================================================================
echo  Masaustunde 4 kisayol var:
echo    - "Kuyumcu Ekran"   : TV fiyat ekranini acar (cikmak icin ESC)
echo    - "Fiyat Yonetimi"  : kar ve fiyat ayarlari (sifre sorar)
echo    - "Kuyumcu Menu"    : sifre degistirme, kontrol ve diger islemler
echo    - "Kuyumcu Guncelle": size gonderilen guncelleme dosyasini kurar
echo.
choice /c EH /n /m "Fiyat ekrani simdi acilsin mi? (E = Evet, H = Hayir): "
if errorlevel 2 exit /b 0
call "%~dp0baslat.bat"
exit /b 0

:hata_internet
echo.
echo  [!] Dosyalar indirilemedi. Internet baglantisini kontrol edip kurulumu tekrar baslatin.
pause
exit /b 1

:hata
echo.
echo  [!] Kurulum tamamlanamadi. Yukaridaki mesajin fotografini cekip destek veren kisiye gonderin.
pause
exit /b 1
