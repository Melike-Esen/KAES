# Müşterinin kendi kendine güncellemesi: indirilen güncelleme ZIP'ini bulur, açar ve kurar.
# Masaüstündeki "Kuyumcu Güncelle" kısayolu veya menüdeki G seçeneği bunu çalıştırır.
#   -Arama  : aranacak klasörler (boşsa İndirilenler, Masaüstü, Belgeler)
#   -Sessiz : soru sormadan (test/otomasyon için)
param([string[]]$Arama, [switch]$Sessiz)

$ErrorActionPreference = "Stop"
$Hedef = Split-Path -Parent $PSScriptRoot
$DESEN = "KuyumcuEkran-Guncelleme-*.zip"
$host.UI.RawUI.WindowTitle = "Kuyumcu Ekran - Güncelleme"

function Yaz([string]$m, [string]$renk = "Gray") { Write-Host $m -ForegroundColor $renk }
function Bitir([int]$kod) { if (-not $Sessiz) { Read-Host "Kapatmak için Enter'a basın" | Out-Null }; exit $kod }
function Surum-Oku([string]$metin) { try { return [version]($metin.Trim()) } catch { return [version]"0.0" } }

Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem

# ZIP'in içindeki sürüm (dosya adına güvenilmez: "(1)" eki vb. olabilir)
function Paket-Surumu([string]$zipYolu) {
    try {
        $z = [System.IO.Compression.ZipFile]::OpenRead($zipYolu)
        try {
            $ver = $z.Entries | Where-Object { $_.FullName -eq "KuyumcuEkran/VERSION" } | Select-Object -First 1
            $ps1 = $z.Entries | Where-Object { $_.FullName -eq "KuyumcuEkran/scripts/guncelle.ps1" } | Select-Object -First 1
            if (-not $ver -or -not $ps1) { return $null }
            $r = New-Object System.IO.StreamReader($ver.Open())
            try { return Surum-Oku $r.ReadToEnd() } finally { $r.Dispose() }
        } finally { $z.Dispose() }
    } catch { return $null }
}

Yaz "================================================================" "Yellow"
Yaz "   KUYUMCU FİYAT EKRANI - GÜNCELLEME YÜKLE" "Yellow"
Yaz "================================================================" "Yellow"
$kurulu = Surum-Oku ($(if (Test-Path -LiteralPath "$Hedef\VERSION") { Get-Content -LiteralPath "$Hedef\VERSION" -Raw } else { "1.0" }))
Yaz "Kurulu sürüm: $kurulu"

# 1) Güncelleme dosyasını ara
if (-not $Arama) {
    $indirilenler = (New-Object -ComObject Shell.Application).NameSpace("shell:Downloads").Self.Path
    $Arama = @($indirilenler, [Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("MyDocuments"))
}
$adaylar = foreach ($klasor in $Arama) {
    if ($klasor -and (Test-Path -LiteralPath $klasor)) {
        Get-ChildItem -LiteralPath $klasor -Filter $DESEN -File -ErrorAction SilentlyContinue
    }
}
$paketler = foreach ($f in $adaylar) {
    $v = Paket-Surumu $f.FullName
    if ($v) { [pscustomobject]@{ Yol = $f.FullName; Surum = $v } }
}
$enYeni = $paketler | Sort-Object Surum -Descending | Select-Object -First 1

# Bulunamadıysa dosyayı kullanıcıya seçtir
if (-not $enYeni -and -not $Sessiz) {
    Yaz ""
    Yaz "İndirilenler / Masaüstü klasöründe güncelleme dosyası bulunamadı." "Yellow"
    Yaz "Açılan pencerede size gönderilen güncelleme dosyasını seçin" "Yellow"
    Yaz "(adı 'KuyumcuEkran-Guncelleme-...' ile başlar)." "Yellow"
    Add-Type -AssemblyName System.Windows.Forms
    $dlg = New-Object System.Windows.Forms.OpenFileDialog
    $dlg.Title = "Güncelleme dosyasını seçin"
    $dlg.Filter = "Güncelleme dosyası (*.zip)|*.zip"
    if ($dlg.ShowDialog() -eq "OK") {
        $v = Paket-Surumu $dlg.FileName
        if ($v) { $enYeni = [pscustomobject]@{ Yol = $dlg.FileName; Surum = $v } }
        else { Yaz "Seçilen dosya bir Kuyumcu Ekran güncelleme dosyası değil." "Red"; Bitir 1 }
    }
}
if (-not $enYeni) {
    Yaz "Güncelleme dosyası bulunamadı. Size gönderilen dosyayı İndirilenler klasörüne kaydedip tekrar deneyin." "Red"
    Bitir 1
}
Yaz "Bulunan güncelleme: $($enYeni.Surum)  ($([IO.Path]::GetFileName($enYeni.Yol)))"
if ($enYeni.Surum -le $kurulu) {
    Yaz ""
    Yaz "Program zaten güncel (kurulu: $kurulu). Yapılacak bir şey yok." "Green"
    Bitir 0
}

# 2) Geçici klasöre aç ve paketin kendi güncelleyicisini çalıştır
$gecici = Join-Path $env:TEMP "KuyumcuGuncelleme-$($enYeni.Surum)"
if (Test-Path -LiteralPath $gecici) { Remove-Item -LiteralPath $gecici -Recurse -Force }
Yaz "Güncelleme dosyası açılıyor..."
[System.IO.Compression.ZipFile]::ExtractToDirectory($enYeni.Yol, $gecici)
Get-ChildItem -LiteralPath $gecici -Recurse -File | Unblock-File -ErrorAction SilentlyContinue
$kaynak = Join-Path $gecici "KuyumcuEkran"
$args2 = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", (Join-Path $kaynak "scripts\guncelle.ps1"),
           "-Kaynak", $kaynak, "-Hedef", $Hedef)
if ($Sessiz) { $args2 += "-Sessiz" }
& powershell @args2
$kod = $LASTEXITCODE
Remove-Item -LiteralPath $gecici -Recurse -Force -ErrorAction SilentlyContinue
exit $kod
