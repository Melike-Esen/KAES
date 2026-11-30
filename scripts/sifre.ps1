# Yönetim paneli şifresini sorar ve .env dosyasına yazar.
# -SadeceYoksa: şifre zaten belirlenmişse hiçbir şey sormaz.
param([switch]$SadeceYoksa)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$envPath = Join-Path $root ".env"
$placeholder = "buraya-guclu-bir-sifre-yazin"
$utf8 = New-Object System.Text.UTF8Encoding($false)

if (-not (Test-Path $envPath)) { Copy-Item (Join-Path $root ".env.example") $envPath }
$lines = [System.IO.File]::ReadAllLines($envPath, $utf8)
$current = ""
foreach ($l in $lines) { if ($l -like "ADMIN_PASSWORD=*") { $current = $l.Substring(15).Trim() } }

if ($SadeceYoksa -and $current -and $current -ne $placeholder) {
    Write-Host "Yönetim şifresi zaten belirlenmiş." -ForegroundColor Green
    exit 0
}

function Read-Plain([string]$prompt) {
    $secure = Read-Host $prompt -AsSecureString
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}

Write-Host ""
Write-Host "=== Yönetim paneli şifresi ===" -ForegroundColor Yellow
Write-Host "Fiyat ve kâr ayarlarını değiştirmek için bu şifre sorulacak."
Write-Host "Kurallar: en az 6 karakter; harf, rakam ve . ! @ * _ - + ? kullanılabilir."
Write-Host "Türkçe harf (ç ğ ı ö ş ü) ve boşluk KULLANMAYIN. Yazarken ekranda yıldız görünür."
Write-Host ""

while ($true) {
    $first = Read-Plain "Yeni şifre"
    if ($first -notmatch '^[A-Za-z0-9.!@*_+?-]{6,40}$') {
        Write-Host "Şifre uygun değil. En az 6 karakter olsun; Türkçe harf ve boşluk olmasın." -ForegroundColor Red
        continue
    }
    if ($first -eq $placeholder) { Write-Host "Bu örnek şifre kullanılamaz." -ForegroundColor Red; continue }
    $second = Read-Plain "Şifreyi tekrar yazın"
    if ($first -ne $second) { Write-Host "İki şifre aynı değil, tekrar deneyin." -ForegroundColor Red; continue }
    break
}

$found = $false
$out = foreach ($l in $lines) {
    if ($l -like "ADMIN_PASSWORD=*") { $found = $true; "ADMIN_PASSWORD=$first" } else { $l }
}
if (-not $found) { $out = @($out) + "ADMIN_PASSWORD=$first" }
[System.IO.File]::WriteAllLines($envPath, [string[]]$out, $utf8)
Write-Host ""
Write-Host "Şifre kaydedildi. Lütfen bir kağıda not edin." -ForegroundColor Green

# Sunucu açıksa kapatılır; bekçi onu yeni şifreyle hemen yeniden başlatır.
Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object { $_.CommandLine -like "*backend.app.main*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
