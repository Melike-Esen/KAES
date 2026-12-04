# LAPTOP için: dükkânın ağında kasadaki Kuyumcu Ekran programını KENDİLİĞİNDEN bulur ve Fiyat Yönetimi'ni açar.
# Kasanın IP adresi (192.168.1.x) modem yeniden başlayınca değişse bile çalışır: müşteri adres yazmaz,
# masaüstündeki "Fiyat Yönetimi" simgesine çift tıklar.
#   -Kur       : bu dosyayı laptopa kopyalar ve masaüstüne "Fiyat Yönetimi" kısayolunu koyar (bir kez)
#   -SadeceBul : tarayıcı açmadan bulunan adresi yazar (test için)
param([int]$Port = 8000, [switch]$Kur, [switch]$SadeceBul)

$ErrorActionPreference = "Stop"
$IMZA = "4553454e"                     # /api/health "build": bizim programımız olduğunu doğrular
$SABIT_AD = "kuyumcu-kasa"
$klasor = Join-Path $env:LOCALAPPDATA "KuyumcuEkranLaptop"
$kayit = Join-Path $klasor "kasa.txt"  # en son bulunan adres (bir dahaki açılış anında olsun)

function Kurulum {
    New-Item -ItemType Directory -Force -Path $klasor | Out-Null
    $hedef = Join-Path $klasor "fiyat_yonetimi.ps1"
    if ($PSCommandPath -ne $hedef) { Copy-Item -LiteralPath $PSCommandPath -Destination $hedef -Force }
    $ikon = Join-Path $PSScriptRoot "kuyumcu.ico"
    if (Test-Path -LiteralPath $ikon) { Copy-Item -LiteralPath $ikon -Destination $klasor -Force }
    $masaustu = [Environment]::GetFolderPath("Desktop")
    $k = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $masaustu "Fiyat Yönetimi.lnk"))
    $k.TargetPath = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
    $k.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$hedef`""
    $k.WorkingDirectory = $klasor
    $yerelIkon = Join-Path $klasor "kuyumcu.ico"
    if (Test-Path -LiteralPath $yerelIkon) { $k.IconLocation = $yerelIkon }
    $k.Description = "Kuyumcu Ekran - Fiyat Yönetimi (kasayı kendisi bulur)"
    $k.Save()
    Write-Host "[OK] Masaüstüne 'Fiyat Yönetimi' kısayolu eklendi." -ForegroundColor Green
}

function Kasa-Mi([string]$adres) {
    if (-not $adres) { return $false }
    try {
        $h = Invoke-RestMethod -Uri "http://${adres}:$Port/api/health" -TimeoutSec 2
        return ($h.data.build -eq $IMZA)
    } catch { return $false }
}

# Laptopun bağlı olduğu ağdaki 254 adresin hepsini aynı anda dener (yaklaşık 2 saniye)
function Ag-Tara {
    $onekler = @(Get-NetIPConfiguration -ErrorAction SilentlyContinue |
        Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq "Up" } |
        ForEach-Object { $_.IPv4Address.IPAddress } | Where-Object { $_ -and $_ -notlike "169.254.*" } |
        ForEach-Object { ($_ -split "\.")[0..2] -join "." } | Select-Object -Unique)
    foreach ($onek in $onekler) {
        $denemeler = foreach ($i in 1..254) {
            $istemci = New-Object System.Net.Sockets.TcpClient
            [pscustomobject]@{ Ip = "$onek.$i"; Istemci = $istemci; Is = $istemci.ConnectAsync("$onek.$i", $Port) }
        }
        Start-Sleep -Milliseconds 1500
        $acik = @($denemeler | Where-Object { $_.Is.Status -eq "RanToCompletion" } | ForEach-Object { $_.Ip })
        foreach ($d in $denemeler) { try { $d.Istemci.Close() } catch {} }
        foreach ($ip in $acik) { if (Kasa-Mi $ip) { return $ip } }
    }
    return $null
}

if ($Kur) { Kurulum; Write-Host ""; Read-Host "Kapatmak için Enter'a basın" | Out-Null; exit 0 }

$Host.UI.RawUI.WindowTitle = "Fiyat Yönetimi"
Write-Host "Kasa aranıyor..." -ForegroundColor Yellow
$adaylar = @()
if (Test-Path -LiteralPath $kayit) { $adaylar += ([IO.File]::ReadAllText($kayit)).Trim() }
$adaylar += $SABIT_AD
$bulunan = $null
foreach ($a in $adaylar) { if (Kasa-Mi $a) { $bulunan = $a; break } }
if (-not $bulunan) {
    Write-Host "Dükkânın ağı taranıyor (birkaç saniye)..."
    $bulunan = Ag-Tara
}
if (-not $bulunan) {
    Write-Host ""
    Write-Host "KASA BULUNAMADI." -ForegroundColor Red
    Write-Host " 1) Bu laptop dükkânın Wi-Fi'sine bağlı mı?"
    Write-Host " 2) Kasa açık mı, TV'de fiyatlar görünüyor mu?"
    Write-Host " 3) İkisi de tamamsa kasada: Kuyumcu Menü -> U -> A yapın, sonra tekrar deneyin."
    Write-Host ""
    Read-Host "Kapatmak için Enter'a basın" | Out-Null
    exit 1
}
try {
    New-Item -ItemType Directory -Force -Path $klasor | Out-Null
    [IO.File]::WriteAllText($kayit, $bulunan)
} catch { Write-Host "(Adres kaydedilemedi: $($_.Exception.Message))" -ForegroundColor DarkGray }
$url = "http://${bulunan}:$Port/admin"
if ($SadeceBul) { Write-Output $url; exit 0 }
Write-Host "Bulundu: $url" -ForegroundColor Green
Start-Process $url
