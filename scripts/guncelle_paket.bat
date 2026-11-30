@echo off
rem Not: burada 'chcp 65001' KULLANILMAZ; asagidaki Turkce karakterlerle birlikte cmd'nin dosyada yanlis yere atlamasina yol acar.
title Kuyumcu Ekran - Guncelleme
rem Bu dosya hem ZIP ayiklanip hem de ZIP icinden dogrudan cift tiklanarak calisir.
rem Asil isi asagidaki PowerShell bolumu yapar (dosyanin kendisinden okunur).
set "GUNCELLE_BAT=%~f0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "iex ((Get-Content -LiteralPath $env:GUNCELLE_BAT -Raw -Encoding UTF8) -split '#POWERSHELL#')[2]"
exit /b
#POWERSHELL#
$ErrorActionPreference = "Stop"
$host.UI.RawUI.WindowTitle = "Kuyumcu Ekran - Güncelleme"
Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
$DESEN = "KuyumcuEkran-Guncelleme-*.zip"
$burasi = Split-Path -Parent $env:GUNCELLE_BAT
$gecici = $null

function Bekle { if (-not $env:KUYUMCU_SESSIZ) { Read-Host "Kapatmak için Enter'a basın" | Out-Null } }
function Paket-Surumu([string]$zipYolu) {
    try {
        $z = [System.IO.Compression.ZipFile]::OpenRead($zipYolu)
        try {
            $v = $z.Entries | Where-Object { $_.FullName -eq "KuyumcuEkran/VERSION" } | Select-Object -First 1
            $g = $z.Entries | Where-Object { $_.FullName -eq "KuyumcuEkran/scripts/guncelle.ps1" } | Select-Object -First 1
            if (-not $v -or -not $g) { return $null }
            $r = New-Object System.IO.StreamReader($v.Open())
            try { return [version]($r.ReadToEnd().Trim()) } finally { $r.Dispose() }
        } finally { $z.Dispose() }
    } catch { return $null }
}

# 1) Yeni sürüm dosyaları: ZIP ayıklandıysa yanımızda, değilse ZIP'i bulup kendimiz açarız
$kaynak = Join-Path $burasi "KuyumcuEkran"
if (-not (Test-Path -LiteralPath (Join-Path $kaynak "scripts\guncelle.ps1"))) {
    Write-Host "Güncelleme dosyası aranıyor..." -ForegroundColor Gray
    if ($env:KUYUMCU_ARAMA) { $arama = $env:KUYUMCU_ARAMA -split ";" }
    else {
        $arama = @((New-Object -ComObject Shell.Application).NameSpace("shell:Downloads").Self.Path,
                   [Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("MyDocuments"))
    }
    $bulunan = foreach ($k in $arama) {
        if ($k -and (Test-Path -LiteralPath $k)) {
            foreach ($f in Get-ChildItem -LiteralPath $k -Filter $DESEN -File -ErrorAction SilentlyContinue) {
                $v = Paket-Surumu $f.FullName
                if ($v) { [pscustomobject]@{ Yol = $f.FullName; Surum = $v } }
            }
        }
    }
    $paket = $bulunan | Sort-Object Surum -Descending | Select-Object -First 1
    if (-not $paket -and -not $env:KUYUMCU_SESSIZ) {
        Write-Host "Güncelleme dosyası bulunamadı. Açılan pencerede size gönderilen dosyayı seçin" -ForegroundColor Yellow
        Write-Host "(adı 'KuyumcuEkran-Guncelleme-...' ile başlar)." -ForegroundColor Yellow
        Add-Type -AssemblyName System.Windows.Forms
        $dlg = New-Object System.Windows.Forms.OpenFileDialog
        $dlg.Title = "Güncelleme dosyasını seçin"
        $dlg.Filter = "Güncelleme dosyası (*.zip)|*.zip"
        if ($dlg.ShowDialog() -eq "OK") {
            $v = Paket-Surumu $dlg.FileName
            if ($v) { $paket = [pscustomobject]@{ Yol = $dlg.FileName; Surum = $v } }
        }
    }
    if (-not $paket) {
        Write-Host "Güncelleme dosyası bulunamadı. Size gönderilen dosyayı İndirilenler klasörüne kaydedip tekrar deneyin." -ForegroundColor Red
        Bekle; exit 1
    }
    Write-Host "Bulunan güncelleme: $($paket.Surum)  ($([IO.Path]::GetFileName($paket.Yol)))" -ForegroundColor Gray
    $gecici = Join-Path $env:TEMP "KuyumcuGuncelleme-$($paket.Surum)"
    if (Test-Path -LiteralPath $gecici) { Remove-Item -LiteralPath $gecici -Recurse -Force }
    [System.IO.Compression.ZipFile]::ExtractToDirectory($paket.Yol, $gecici)
    Get-ChildItem -LiteralPath $gecici -Recurse -File | Unblock-File -ErrorAction SilentlyContinue
    $kaynak = Join-Path $gecici "KuyumcuEkran"
}

# 2) Paketin kendi güncelleyicisi: kurulu programı bulur, yedekler, günceller, ekranı açar
$argumanlar = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", (Join-Path $kaynak "scripts\guncelle.ps1"), "-Kaynak", $kaynak)
if ($env:KUYUMCU_HEDEF) { $argumanlar += @("-Hedef", $env:KUYUMCU_HEDEF) }
if ($env:KUYUMCU_SESSIZ) { $argumanlar += "-Sessiz" }
& powershell @argumanlar
$kod = $LASTEXITCODE
if ($gecici) { Remove-Item -LiteralPath $gecici -Recurse -Force -ErrorAction SilentlyContinue }
exit $kod
