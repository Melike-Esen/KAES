@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."
title Kuyumcu Ekran - TV bilgisayari kurulumu

echo ============================================================
echo   Kuyumcu Ekran - TV bilgisayari (mini PC) kurulumu
echo ============================================================
echo Bu islem SADECE TV'ye bagli bilgisayarda calistirilmalidir:
echo   - Bilgisayar acilinca ekran otomatik baslar
echo   - Ekran ve bilgisayar uykuya gecmez
echo   - Ekran koruyucu kapatilir
echo.
choice /c EH /m "Devam edilsin mi? (E=Evet, H=Hayir)"
if errorlevel 2 exit /b 0

if not exist ".venv\Scripts\python.exe" (
  echo Once scripts\kurulum.bat dosyasini calistirin.
  pause
  exit /b 1
)

rem 1) Baslangic klasorune kisayol: oturum acilinca baslat.bat calisir
set "KISAYOL=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Kuyumcu Ekran.lnk"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:KISAYOL);" ^
  "$s.TargetPath='%~dp0baslat.bat'; $s.WorkingDirectory='%~dp0..'; $s.WindowStyle=7; $s.Save()"
if exist "%KISAYOL%" (echo [OK] Otomatik baslatma kisayolu olusturuldu.) else (echo [HATA] Kisayol olusturulamadi.)

rem 2) Fise takiliyken ekran ve bilgisayar hic uyumasin
powercfg /change monitor-timeout-ac 0
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
echo [OK] Uyku ve ekran kapanmasi devre disi (fise takiliyken).

rem 3) Ekran koruyucu kapali
reg add "HKCU\Control Panel\Desktop" /v ScreenSaveActive /t REG_SZ /d 0 /f >nul
echo [OK] Ekran koruyucu kapatildi.

echo.
echo ============================================================
echo   Elle yapilmasi gerekenler (bir kez):
echo ============================================================
echo  1. Otomatik oturum acma: Win+R ^> netplwiz ^> "Kullanicilar bu bilgisayari
echo     kullanmak icin kullanici adi ve parola girmelidir" isaretini kaldirin.
echo  2. Ekran yonu: Ayarlar ^> Sistem ^> Ekran ^> Ekran yonu ^> Dikey.
echo  3. Elektrik kesilip gelince PC kendiliginden acilsin: BIOS'ta
echo     "Restore on AC Power Loss" / "AC Back" = Power On.
echo  4. Windows Update: Ayarlar ^> Guncelleme ^> Etkin saatler = dukkan saatleri
echo     (mesai icinde yeniden baslatmasin).
echo  5. .env dosyasinda ADMIN_PASSWORD guclu bir sifre olsun.
echo.
echo Kaldirmak icin: scripts\tv_kurulum_kaldir.bat
pause
