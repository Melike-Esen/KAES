# Otomatik güncelleme (gizli pencerede çalışır). Sunucu GitHub'daki deploy dalında yeni sürüm bulunca başlatır:
#   -Url   : dalın zip adresi (api.github.com/.../zipball/<dal>) veya bir Release zip adresi
#   -Surum : beklenen sürüm (zip içindeki VERSION ile aynı olmalı)
#   -Hedef : kurulu programın klasörü
# Her adım logs\otomatik_guncelleme.log dosyasına yazılır. Hata olursa ekran yeniden açılır.
#   -Kontrol : sadece indir ve doğrula, hiçbir şey kurma (deneme için)
param([Parameter(Mandatory = $true)][string]$Url, [Parameter(Mandatory = $true)][string]$Surum,
      [Parameter(Mandatory = $true)][string]$Hedef, [switch]$Kontrol)

$ErrorActionPreference = "Stop"
$logDosyasi = Join-Path $Hedef "logs\otomatik_guncelleme.log"
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $logDosyasi) | Out-Null
function Log([string]$m) {
    Add-Content -LiteralPath $logDosyasi -Value ("[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $m) -Encoding UTF8
}
function Ekran-Acik {
    try { Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/health" -TimeoutSec 3 | Out-Null; return $true } catch { return $false }
}

# Aynı anda iki güncelleme çalışmasın
$kilit = Join-Path $env:TEMP "kuyumcu_otomatik_guncelleme.lock"
try { $kilitAkisi = [IO.File]::Open($kilit, "OpenOrCreate", "ReadWrite", "None") }
catch { Log "Başka bir güncelleme sürüyor; bu deneme atlandı."; exit 0 }

$calisma = Join-Path $env:TEMP "KuyumcuOtomatik-$Surum"
try {
    if ($Url -notmatch '^https://(api\.github\.com/repos/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/zipball/|github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/releases/download/)') {
        throw "Güvenilmeyen indirme adresi: $Url"
    }
    Log "Yeni sürüm bulundu: $Surum. İndiriliyor: $Url"
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    if (Test-Path -LiteralPath $calisma) { Remove-Item -LiteralPath $calisma -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $calisma | Out-Null
    $zip = Join-Path $calisma "guncelleme.zip"
    $ProgressPreference = "SilentlyContinue"
    Invoke-WebRequest -Uri $Url -OutFile $zip -UseBasicParsing -Headers @{ "User-Agent" = "KuyumcuEkran-Updater" }

    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $acik = Join-Path $calisma "acik"
    [IO.Compression.ZipFile]::ExtractToDirectory($zip, $acik)
    # Release zip'inde klasör "KuyumcuEkran", dal zip'inde "<kullanıcı>-<depo>-<kod>" olur: programı içereni bul
    $kaynak = Get-ChildItem -LiteralPath $acik -Directory | Where-Object {
        (Test-Path -LiteralPath (Join-Path $_.FullName "VERSION")) -and
        (Test-Path -LiteralPath (Join-Path $_.FullName "backend\app\main.py"))
    } | Select-Object -First 1 -ExpandProperty FullName
    if (-not $kaynak) { throw "İndirilen zip'te program dosyaları bulunamadı" }
    $paketSurum = (Get-Content -LiteralPath (Join-Path $kaynak "VERSION") -Raw).Trim()
    if ($paketSurum -ne $Surum) { throw "Paketteki sürüm ($paketSurum) beklenen sürümle ($Surum) aynı değil" }
    Get-ChildItem -LiteralPath $kaynak -Recurse -File | Unblock-File -ErrorAction SilentlyContinue
    if ($Kontrol) { Log "KONTROL: paket indirildi ve doğrulandı ($paketSurum); kurulum yapılmadı."; return }

    Log "Kuruluyor (yedek alınır, ayarlar korunur)..."
    $cikti = & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $kaynak "scripts\guncelle.ps1") `
        -Kaynak $kaynak -Hedef $Hedef -Sessiz 2>&1
    $kod = $LASTEXITCODE
    $cikti | ForEach-Object { Log "   $_" }
    if ($kod -ne 0) { throw "Güncelleyici hata koduyla bitti ($kod)" }
    Log "Güncelleme tamamlandı: $Surum"
} catch {
    Log "HATA: $($_.Exception.Message)"
    Log "   (satır $($_.InvocationInfo.ScriptLineNumber): $($_.InvocationInfo.Line.Trim()))"
} finally {
    if (-not $Kontrol -and -not (Ekran-Acik)) {
        Log "Sunucu kapalı kaldı; ekran yeniden açılıyor."
        Start-Process cmd.exe -ArgumentList "/c", "`"$(Join-Path $Hedef 'scripts\baslat.bat')`"" -WindowStyle Minimized
    }
    Remove-Item -LiteralPath $calisma -Recurse -Force -ErrorAction SilentlyContinue
    $kilitAkisi.Dispose()
}
