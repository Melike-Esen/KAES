# Laptoptan yönetim: kasadaki programı dükkânın ağına açar. Aynı Wi-Fi / modeme bağlı laptop,
# tarayıcıdan yönetim paneline girer; Kaydet'e basınca TV'deki fiyatlar anında güncellenir.
#   -Islem ac    : ağa aç (HOST=0.0.0.0 + güvenlik duvarı kuralı, yalnızca yerel ağ)
#   -Islem kapat : eski hâline döndür (sadece bu bilgisayardan erişim)
#   (boşsa sorar)   -Deneme: sadece .env'yi değiştirir ve adresleri yazar (test için; -Kok ile klasör verilir)
param([ValidateSet("", "ac", "kapat")][string]$Islem = "", [switch]$Deneme, [string]$Kok)

$ErrorActionPreference = "Stop"
$root = if ($Kok) { $Kok } else { Split-Path -Parent $PSScriptRoot }
$envPath = Join-Path $root ".env"
$KURAL = "Kuyumcu Ekran - yonetim paneli"
$KURAL_AD = "Kuyumcu Ekran - bilgisayar adi"
$SABIT_AD = "KUYUMCU-KASA"   # laptoptaki sabit adres: http://kuyumcu-kasa:8000/admin
$utf8 = New-Object System.Text.UTF8Encoding($false)

function Env-Oku([string]$anahtar, [string]$varsayilan) {
    if (Test-Path -LiteralPath $envPath) {
        foreach ($l in [IO.File]::ReadAllLines($envPath, $utf8)) {
            if ($l -match "^\s*$anahtar\s*=(.*)$") { return $Matches[1].Trim() }
        }
    }
    return $varsayilan
}
function Env-Yaz([string]$anahtar, [string]$deger) {
    if (-not (Test-Path -LiteralPath $envPath)) { Copy-Item -LiteralPath (Join-Path $root ".env.example") $envPath }
    $lines = [IO.File]::ReadAllLines($envPath, $utf8)
    $bulundu = $false
    $out = foreach ($l in $lines) {
        if ($l -match "^\s*$anahtar\s*=") { $bulundu = $true; "$anahtar=$deger" } else { $l }
    }
    if (-not $bulundu) { $out = @($out) + "$anahtar=$deger" }
    [IO.File]::WriteAllLines($envPath, [string[]]$out, $utf8)
}
# Windows "erişime izin verilsin mi?" penceresi iptal edilince python için gizli bir ENGELLE kuralı ekler;
# engelleme kuralı izin kuralını ezer ve port "kapanır" (özellikle ağ 'Ortak' sayılınca). Bunları kaldırır.
function Engelleri-Kaldir {
    $engeller = Get-NetFirewallApplicationFilter -ErrorAction SilentlyContinue |
        Where-Object { $_.Program -like "*\python*.exe" } | Get-NetFirewallRule -ErrorAction SilentlyContinue |
        Where-Object { $_.Direction -eq "Inbound" -and $_.Action -eq "Block" }
    foreach ($k in @($engeller)) {
        if (-not $k) { continue }
        Remove-NetFirewallRule -Name $k.Name -ErrorAction SilentlyContinue
        Write-Host "[OK] Programı engelleyen güvenlik duvarı kuralı kaldırıldı: $($k.DisplayName)" -ForegroundColor Green
    }
}
function Ad-Uygun([string]$ad) { return $ad -cmatch '^[A-Za-z][A-Za-z0-9-]{0,14}$' }
function Adresler([string]$port, [string]$ad) {
    $liste = @()
    # Sabit adres: bilgisayarın adı (modem yeniden başlasa da değişmez)
    if (Ad-Uygun $ad) { $liste += "http://$($ad.ToLowerInvariant()):$port/admin" }
    # Yedek: modeme bağlı gerçek ağ kartının IP'si (sanal kartlar hariç); modem yeniden başlayınca değişebilir
    $ipler = Get-NetIPConfiguration -ErrorAction SilentlyContinue | Where-Object { $_.IPv4DefaultGateway } |
        ForEach-Object { $_.IPv4Address.IPAddress } | Where-Object { $_ -and $_ -notlike "169.254.*" }
    foreach ($ip in $ipler) { $liste += "http://${ip}:$port/admin" }
    return $liste
}

$port = Env-Oku "PORT" "8000"
$acik = (Env-Oku "HOST" "127.0.0.1") -eq "0.0.0.0"

Write-Host ""
Write-Host "=== Laptoptan yönetim (aynı Wi-Fi / modem) ===" -ForegroundColor Yellow
Write-Host ("Şu anki durum: " + $(if ($acik) { "AÇIK (laptoptan girilebilir)" } else { "KAPALI (sadece bu bilgisayardan)" }))
if (-not $Islem) {
    Write-Host ""
    Write-Host "  A = Aç   (laptoptan fiyat ayarı yapılabilsin)"
    Write-Host "  K = Kapat (sadece bu bilgisayardan)"
    Write-Host "  Başka bir tuş = hiçbir şey yapma"
    $c = Read-Host "Seçiminiz"
    if ($c -match '^[Aa]') { $Islem = "ac" } elseif ($c -match '^[Kk]') { $Islem = "kapat" } else { exit 0 }
}

# Güvenlik duvarı yönetici izni ister: gerekirse kendini yönetici olarak yeniden başlatır
$yonetici = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $Deneme -and -not $yonetici) {
    Write-Host "Windows izin isteyecek: EVET deyin." -ForegroundColor Yellow
    try {
        Start-Process powershell -Verb RunAs -Wait -ArgumentList @(
            "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$PSCommandPath`"", "-Islem", $Islem)
    } catch { Write-Host "İzin verilmedi; hiçbir şey değiştirilmedi." -ForegroundColor Red }
    exit 0
}

if ($Islem -eq "ac") {
    Env-Yaz "HOST" "0.0.0.0"
    if (-not $Deneme) {
        Get-NetFirewallRule -DisplayName $KURAL -ErrorAction SilentlyContinue | Remove-NetFirewallRule
        # Sadece aynı yerel ağdan (LocalSubnet) gelen bağlantılar; internetten erişilemez
        New-NetFirewallRule -DisplayName $KURAL -Direction Inbound -Protocol TCP -LocalPort $port `
            -RemoteAddress LocalSubnet -Action Allow -Profile Any | Out-Null
        # Laptop bu bilgisayarı ADIYLA bulabilsin (LLMNR 5355, NetBIOS ad 137); yine sadece yerel ağ
        Get-NetFirewallRule -DisplayName $KURAL_AD -ErrorAction SilentlyContinue | Remove-NetFirewallRule
        New-NetFirewallRule -DisplayName $KURAL_AD -Direction Inbound -Protocol UDP -LocalPort 5355, 137 `
            -RemoteAddress LocalSubnet -Action Allow -Profile Any | Out-Null
        Engelleri-Kaldir
    }
    $ad = $env:COMPUTERNAME
    if (-not $Deneme -and -not (Ad-Uygun $ad)) {
        Write-Host ""
        Write-Host "Bu bilgisayarın adı ($ad) adreste kullanılamıyor (Türkçe harf veya uzun ad)." -ForegroundColor Yellow
        Write-Host "Sabit bir adres için bilgisayarın adı '$SABIT_AD' yapılabilir. Yeni ad, bilgisayar"
        Write-Host "bir sonraki yeniden başlatıldığında geçerli olur (TV ekranı açılışta kendiliğinden gelir)."
        $c = Read-Host "Bilgisayarın adı $SABIT_AD yapılsın mı? (E/H)"
        if ($c -match '^[EeYy]') {
            try {
                Rename-Computer -NewName $SABIT_AD -Force -ErrorAction Stop
                $ad = $SABIT_AD
                Write-Host "[OK] Ad değiştirildi. Dükkân kapanınca bilgisayarı yeniden başlatın." -ForegroundColor Green
            } catch { Write-Host "Ad değiştirilemedi: $($_.Exception.Message)" -ForegroundColor Red }
        }
    }
    Write-Host "[OK] Laptoptan yönetim AÇILDI." -ForegroundColor Green
} else {
    Env-Yaz "HOST" "127.0.0.1"
    if (-not $Deneme) {
        foreach ($k in $KURAL, $KURAL_AD) { Get-NetFirewallRule -DisplayName $k -ErrorAction SilentlyContinue | Remove-NetFirewallRule }
    }
    Write-Host "[OK] Laptoptan yönetim KAPATILDI; panel sadece bu bilgisayardan açılır." -ForegroundColor Green
}

if (-not $Deneme) {
    # Sunucu yeni ayarla yeniden başlasın (bekçi birkaç saniyede açar; TV ekranı kendiliğinden bağlanır)
    Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
        Where-Object { $_.CommandLine -like "*backend.app.main*" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Write-Host "Program yeniden başlatılıyor..."
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 1
        try { Invoke-RestMethod -Uri "http://127.0.0.1:$port/api/health" -TimeoutSec 2 | Out-Null; break } catch {}
    }
}

if ($Islem -eq "ac") {
    $liste = Adresler $port $ad
    Write-Host ""
    if (-not $liste) { Write-Host "Ağ bağlantısı bulunamadı: bu bilgisayar modeme bağlı mı?" -ForegroundColor Red }
    Write-Host "LAPTOPTA tarayıcıyı açıp şu adresi yazın:" -ForegroundColor Cyan
    $ilk = $true
    foreach ($a in $liste) {
        $etiket = if ($ilk -and (Ad-Uygun $ad)) { "  (SABİT adres - hiç değişmez)" } elseif ($ilk) { "" } else { "  (yedek - modem yeniden başlarsa değişebilir)" }
        Write-Host "    $a$etiket" -ForegroundColor White
        $ilk = $false
    }
    Write-Host ""
    Write-Host "Kullanıcı adı: herhangi bir şey   Şifre: yönetim şifresi"
    Write-Host "Laptop ile bu bilgisayar AYNI Wi-Fi / modeme bağlı olmalı."
    Write-Host "Windows 'erişime izin verilsin mi' diye sorarsa 'Erişime izin ver' deyin."
    Write-Host "Sabit adres açılmazsa yedek adresi deneyin; o da değiştiyse bu seçeneği tekrar açıp bakın."
    Write-Host "EN KOLAYI: program klasöründeki 'laptop' klasörünü laptopa kopyalayıp 'LAPTOPA KUR'u çalıştırın." -ForegroundColor Cyan
    Write-Host "Laptopun masaüstüne 'Fiyat Yönetimi' simgesi gelir; adres değişse bile kasayı kendisi bulur." -ForegroundColor Cyan
    if ($liste) { try { Set-Clipboard -Value $liste[0]; Write-Host "(İlk adres panoya kopyalandı.)" -ForegroundColor DarkGray } catch {} }
}
if (-not $Deneme) { Write-Host ""; Read-Host "Kapatmak için Enter'a basın" | Out-Null }
