# Kurulu programı yeni sürüme günceller. Müşteri verisine (şifre, ürün/kâr ayarları,
# ekran ayarı, son fiyatlar, kayıtlar) dokunmaz; güncellemeden önce tam yedek alır.
#   -Kaynak : yeni sürümün klasörü (güncelleme paketindeki KuyumcuEkran klasörü)
#   -Hedef  : kurulu programın klasörü (boşsa masaüstü kısayolundan bulunur)
#   -Zorla  : kurulu sürüm aynı/daha yeni olsa da kur (normalde "zaten güncel" deyip durur)
param([Parameter(Mandatory = $true)][string]$Kaynak, [string]$Hedef, [switch]$Sessiz, [switch]$Zorla)

$ErrorActionPreference = "Stop"
# Kullanıcı verisi: güncellemede asla üzerine yazılmaz
$KORUNAN_DOSYALAR = @(".env", "products.json", "settings.json", "ekran.json", "last_prices.json", "fiyat_gecmisi.json", "gunluk_baz.json")
$KORUNAN_KLASORLER = @(".venv", "logs", "yedekler", "__pycache__")

function Yaz([string]$m, [string]$renk = "Gray") { Write-Host $m -ForegroundColor $renk }
function Dur([string]$m) {
    Yaz ""; Yaz "[!] $m" "Red"; Yaz ""
    if (-not $Sessiz) { Read-Host "Kapatmak için Enter'a basın" | Out-Null }   # sessiz modda (otomatik) beklemeden çık
    exit 1
}
function Program-Mi([string]$yol) {
    return $yol -and (Test-Path -LiteralPath (Join-Path $yol "backend\app\main.py")) -and
        (Test-Path -LiteralPath (Join-Path $yol "scripts\baslat.bat"))
}
function Surum([string]$yol) {
    $f = Join-Path $yol "VERSION"
    if (Test-Path -LiteralPath $f) { return (Get-Content -LiteralPath $f -Raw).Trim() }
    return "1.0"
}

Yaz "================================================================" "Yellow"
Yaz "   KUYUMCU FİYAT EKRANI - GÜNCELLEME" "Yellow"
Yaz "================================================================" "Yellow"

if (-not (Program-Mi $Kaynak)) {
    Dur "Yeni sürüm dosyaları bulunamadı. ZIP dosyasını önce sağ tık > 'Tümünü ayıkla' ile açın, sonra ayıklanan klasördeki GUNCELLE dosyasını çalıştırın."
}
$Kaynak = (Resolve-Path -LiteralPath $Kaynak).Path

# 1) Kurulu programı bul: önce masaüstü kısayolu, sonra olası klasörler, en son kullanıcıya sor
#    Sessiz (otomatik) modda tahmin yapılmaz: verilen klasör geçerli değilse durulur
if ($Sessiz -and -not (Program-Mi $Hedef)) { Dur "Otomatik güncelleme: kurulu program klasörü geçersiz ($Hedef)." }
if (-not (Program-Mi $Hedef)) {
    $Hedef = $null
    $masaustu = [Environment]::GetFolderPath("Desktop")
    $lnk = Join-Path $masaustu "Kuyumcu Ekran.lnk"
    if (Test-Path -LiteralPath $lnk) {
        $hedefBat = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk).TargetPath
        $aday = Split-Path -Parent (Split-Path -Parent $hedefBat)
        if (Program-Mi $aday) { $Hedef = $aday }
    }
    if (-not $Hedef) {
        foreach ($ad in "KuyumcuEkran", "kuyumcu-ekran", "Kuyumcu Ekran") {
            $aday = Join-Path $masaustu $ad
            if ((Program-Mi $aday) -and ((Resolve-Path -LiteralPath $aday).Path -ne $Kaynak)) { $Hedef = $aday; break }
        }
    }
    if (-not $Hedef) {
        Yaz "Kurulu program otomatik bulunamadı. Açılan pencerede programın klasörünü seçin" "Yellow"
        Yaz "(içinde 'BURADAN BAŞLA' dosyası olan klasör)." "Yellow"
        Add-Type -AssemblyName System.Windows.Forms
        $dlg = New-Object System.Windows.Forms.FolderBrowserDialog
        $dlg.Description = "Kurulu Kuyumcu Ekran klasörünü seçin (içinde 'BURADAN BAŞLA' var)"
        if ($dlg.ShowDialog() -eq "OK" -and (Program-Mi $dlg.SelectedPath)) { $Hedef = $dlg.SelectedPath }
        else { Dur "Geçerli bir program klasörü seçilmedi. Güncelleme yapılmadı." }
    }
}
$Hedef = (Resolve-Path -LiteralPath $Hedef).Path
if ($Hedef -eq $Kaynak) { Dur "Güncelleme paketi ile kurulu program aynı klasör olamaz." }

$eski = Surum $Hedef; $yeni = Surum $Kaynak
function Surum-No([string]$m) { try { return [version]$m } catch { return [version]"0.0" } }
if (-not $Zorla -and (Surum-No $yeni) -le (Surum-No $eski)) {
    Yaz ""
    Yaz "Program zaten güncel (kurulu sürüm: $eski, bu paket: $yeni). Yapılacak bir şey yok." "Green"
    if (-not $Sessiz) { Read-Host "Kapatmak için Enter'a basın" | Out-Null }
    exit 0
}
Yaz ""
Yaz "Kurulu program : $Hedef"
Yaz "Sürüm          : $eski  ->  $yeni" "Cyan"
Yaz "Korunacaklar   : yönetim şifresi, ürün/kâr ayarları, çalışma saatleri ve diğer ayarlar, fiyat geçmişi, son fiyatlar, kayıtlar"
Yaz ""
$yenilikler = Join-Path $Kaynak "YENILIKLER.txt"
if (Test-Path -LiteralPath $yenilikler) {
    Yaz "Bu sürümdeki yenilikler:" "Cyan"
    Get-Content -LiteralPath $yenilikler -Encoding UTF8 | Select-Object -First 15 | ForEach-Object { Yaz "  $_" }
    Yaz ""
}
if (-not $Sessiz) {
    $c = Read-Host "Güncelleme yapılsın mı? (E/H)"
    if ($c -notmatch '^[EeYy]') { Yaz "İptal edildi."; exit 0 }
}

# 2) Ekranı ve sunucuyu kapat (dosyalar kullanımdayken kopyalanamaz)
Yaz "[1/6] Fiyat ekranı ve sunucu kapatılıyor..."
Get-CimInstance Win32_Process | Where-Object {
    ($_.Name -in 'chrome.exe', 'msedge.exe' -and $_.CommandLine -like '*KuyumcuEkranChrome*') -or
    ($_.Name -eq 'cmd.exe' -and $_.CommandLine -like '*sunucu.bat*') -or
    ($_.Name -eq 'python.exe' -and $_.CommandLine -like '*backend.app.main*')
} | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 2

# 3) Tam yedek (geri dönmek gerekirse): yedekler\yedek-<sürüm>-<tarih>.zip, en yeni 5 yedek tutulur
Yaz "[2/6] Yedek alınıyor..."
Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
$yedekDir = Join-Path $Hedef "yedekler"
New-Item -ItemType Directory -Force -Path $yedekDir | Out-Null
$yedek = Join-Path $yedekDir ("yedek-{0}-{1}.zip" -f $eski, (Get-Date -Format "yyyyMMdd-HHmmss"))
$zip = [System.IO.Compression.ZipFile]::Open($yedek, "Create")
try {
    Get-ChildItem -LiteralPath $Hedef -Recurse -File | Where-Object {
        $rel = $_.FullName.Substring($Hedef.Length + 1)
        -not ($rel -match '^(\.venv|yedekler|logs)\\' -or $rel -match '\\__pycache__\\')
    } | ForEach-Object {
        $rel = $_.FullName.Substring($Hedef.Length + 1)
        [void][System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $_.FullName, $rel)
    }
} finally { $zip.Dispose() }
Get-ChildItem -LiteralPath $yedekDir -Filter "yedek-*.zip" | Sort-Object LastWriteTime -Descending |
    Select-Object -Skip 5 | Remove-Item -Force
Yaz "       Yedek: $yedek" "DarkGray"

# 4) Yeni dosyaları kopyala (korunan dosya/klasörler hariç, eski dosyalar silinmez)
Yaz "[3/6] Yeni dosyalar kopyalanıyor..."
$rc = Start-Process robocopy -ArgumentList (@("`"$Kaynak`"", "`"$Hedef`"", "/E", "/NFL", "/NDL", "/NJH", "/NJS", "/NP",
        "/XF") + $KORUNAN_DOSYALAR + @("/XD") + $KORUNAN_KLASORLER) -NoNewWindow -Wait -PassThru
if ($rc.ExitCode -ge 8) { Dur "Dosyalar kopyalanamadı (robocopy kodu $($rc.ExitCode)). Yedek: $yedek" }
Get-ChildItem -LiteralPath $Hedef -Recurse -File | Unblock-File -ErrorAction SilentlyContinue

# 5) Gerekli paketler (yeni sürüm yeni bir paket istiyorsa internetten iner)
Yaz "[4/6] Program bileşenleri kontrol ediliyor (internet gerekebilir)..."
$py = Join-Path $Hedef ".venv\Scripts\python.exe"
if (Test-Path -LiteralPath $py) {
    & $py -m pip install --disable-pip-version-check -q -r (Join-Path $Hedef "requirements.txt")
    if ($LASTEXITCODE -ne 0) { Dur "Bileşenler yüklenemedi; internet bağlantısını kontrol edip GUNCELLE'yi tekrar çalıştırın." }
} else {
    Yaz "       Program ortamı yok; kurulum başlatılıyor..." "Yellow"
    Start-Process cmd.exe -ArgumentList "/c", "`"$(Join-Path $Hedef 'scripts\kurulum.bat')`"" -Wait
}

# 6) Kısayolları tazele ve ekranı aç
Yaz "[5/6] Masaüstü kısayolları yenileniyor..."
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Hedef "scripts\kisayol.ps1") | Out-Null
Yaz "[6/6] Fiyat ekranı açılıyor..."
Start-Process cmd.exe -ArgumentList "/c", "`"$(Join-Path $Hedef 'scripts\baslat.bat')`"" -WindowStyle Minimized
$calisan = $null
for ($i = 0; $i -lt 45 -and -not $calisan; $i++) {
    Start-Sleep -Seconds 1
    try { $calisan = (Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/health" -TimeoutSec 2).data.version } catch {}
}
Yaz ""
if ($calisan -eq $yeni) {
    Yaz "GÜNCELLEME TAMAMLANDI. Çalışan sürüm: $calisan" "Green"
} else {
    Yaz "Dosyalar güncellendi ama sunucu henüz yanıt vermedi (sürüm: $calisan)." "Yellow"
    Yaz "Birkaç saniye sonra masaüstündeki 'Kuyumcu Ekran' kısayolunu açın." "Yellow"
}
Yaz "Sorun olursa geri dönmek için yedek: $yedek" "DarkGray"
if (-not $Sessiz) { Read-Host "Kapatmak için Enter'a basın" | Out-Null }
