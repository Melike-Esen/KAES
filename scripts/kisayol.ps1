# Masaüstüne altın logolu kısayolları koyar (OneDrive / "Masaüstü" klasörleri dahil).
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$desktop = [Environment]::GetFolderPath("Desktop")
$icon = Join-Path $root "frontend\assets\kuyumcu.ico"
$shell = New-Object -ComObject WScript.Shell

function New-Link([string]$name, [string]$target, [string]$desc, [string]$arguments = "", [int]$style = 7) {
    $path = Join-Path $desktop "$name.lnk"
    $link = $shell.CreateShortcut($path)
    $link.TargetPath = $target
    $link.Arguments = $arguments
    $link.WorkingDirectory = $root
    $link.WindowStyle = $style     # 7 = küçültülmüş başlar (siyah pencere göze batmaz), 1 = normal
    $link.Description = $desc
    if (Test-Path $icon) { $link.IconLocation = "$icon,0" }
    $link.Save()
    Write-Host "  [OK] Masaüstü: $name" -ForegroundColor Green
}

# Eski (Türkçe karaktersiz) adlı kısayol varsa kaldır, çift olmasın
$old = Join-Path $desktop "Fiyat Yonetimi.lnk"
if (Test-Path $old) { Remove-Item $old -Force }

New-Link "Kuyumcu Ekran" (Join-Path $root "scripts\baslat.bat") "TV fiyat ekranını açar"
New-Link "Fiyat Yönetimi" (Join-Path $root "scripts\admin_ac.bat") "Kâr ve fiyat ayarları"
New-Link "Kuyumcu Menü" (Join-Path $root "BURADAN BAŞLA.bat") "Kurulum, şifre, kontrol ve diğer işlemler"
# Güncelleme .bat yerine doğrudan PowerShell ile açılır: güncelleme sırasında kendi dosyası değişse de sorun olmaz
$ps = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
New-Link "Kuyumcu Güncelle" $ps "İndirilen güncelleme dosyasını kurar" `
    ("-NoProfile -ExecutionPolicy Bypass -File `"" + (Join-Path $root "scripts\guncelleme_yukle.ps1") + "`"") 1
