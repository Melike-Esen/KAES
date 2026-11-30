@echo off
chcp 65001 >nul
rem Fiyat ekranini (tam ekran tarayici), sunucu bekcisini ve sunucuyu kapatir.
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "Get-CimInstance Win32_Process | Where-Object { ($_.Name -in 'chrome.exe','msedge.exe' -and $_.CommandLine -like '*KuyumcuEkranChrome*') -or ($_.Name -eq 'cmd.exe' -and $_.CommandLine -like '*sunucu.bat*') -or ($_.Name -eq 'python.exe' -and $_.CommandLine -like '*backend.app.main*') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
echo Fiyat ekrani ve sunucu kapatildi.
