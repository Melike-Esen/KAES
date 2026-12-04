"""Başkasına verilecek temiz ZIP paketini oluşturur.

Pakete GİRMEYENLER: şifre (.env), bu bilgisayara özel Python ortamı (.venv), kayıtlar (logs),
son fiyat önbelleği, testler ve geliştirici dosyaları. Alan kişi "BURADAN BAŞLA" → 1 ile kurar.

Çalıştırma:  .venv\\Scripts\\python scripts\\paket_olustur.py
Çıktı:       proje klasörünün yanında  KuyumcuEkran.zip
"""

from __future__ import annotations

import fnmatch
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT.parent / "KuyumcuEkran.zip"
TOP_FOLDER = "KuyumcuEkran"  # ZIP açılınca çıkacak klasör adı

EXCLUDED_DIRS = {".venv", "logs", "yedekler", "docs", "tests", ".vscode", ".pytest_cache", "__pycache__", ".git"}
EXCLUDED_FILES = {".env", ".coverage", "pytest.ini", ".gitignore"}
EXCLUDED_PATTERNS = ("config/last_prices.json", "config/ekran.json", "config/fiyat_gecmisi.json", "config/gunluk_baz.json",
                     "config/.*.tmp", "*.pyc")
# Güncelleme paketinde ayrıca olmayanlar: müşterinin kendi ayarları
UPDATE_EXCLUDED = {"config/products.json", "config/settings.json"}

# Paketin kökündeki GUNCELLE.bat: hem ayıklanmış hem ZIP içinden açılınca çalışır (scripts/guncelle_paket.bat)
UPDATE_BAT_SOURCE = ROOT / "scripts" / "guncelle_paket.bat"

UPDATE_README = """KUYUMCU FİYAT EKRANI - GÜNCELLEME (sürüm {version})

NASIL GÜNCELLENİR? (yaklaşık 2 dakika, internet bağlı olmalı)
 1. Bu dosyaya çift tıklayın, içindeki GUNCELLE dosyasına çift tıklayın.
    (İsterseniz önce sağ tık > "Tümünü ayıkla" deyip ayıklanan klasördeki GUNCELLE'yi de açabilirsiniz.)
 2. Windows "Bu dosyayı çalıştırmak istiyor musunuz?" veya "Windows bilgisayarınızı korudu"
    derse: "Ek bilgi" > "Yine de çalıştır" / "Çalıştır" deyin.
 3. Yenilikler listelenir. "Güncelleme yapılsın mı?" sorusuna E yazıp Enter'a basın.
 4. "GÜNCELLEME TAMAMLANDI" yazınca Enter'a basın. Fiyat ekranı kendiliğinden açılır.

Şifreniz, kâr/yuvarlama ayarlarınız, ürün listeniz, çalışma saatleriniz ve fiyat geçmişiniz DEĞİŞMEZ. Güncellemeden önce otomatik yedek alınır.
Program zaten güncelse "Program zaten güncel" yazar, hiçbir şey değişmez.
Bu sürümden sonra gelecek güncellemeleri masaüstündeki "Kuyumcu Güncelle" kısayoluyla da kurabilirsiniz.

BU SÜRÜMDE YENİ:
{changes}
"""
REQUIRED = (
    "BURADAN BAŞLA.bat",
    "KULLANIM KILAVUZU.html",
    ".env.example",
    "requirements.txt",
    "scripts/kurulum.bat",
    "scripts/baslat.bat",
    "backend/app/main.py",
    "config/settings.json",
    "config/products.json",
    "frontend/display/index.html",
    "frontend/admin/admin.html",
)


def included(rel: Path) -> bool:
    if any(part in EXCLUDED_DIRS for part in rel.parts):
        return False
    if rel.name in EXCLUDED_FILES:
        return False
    posix = rel.as_posix()
    return not any(fnmatch.fnmatch(posix, pattern) for pattern in EXCLUDED_PATTERNS)


BOM = chr(0xFEFF)  # Not Defteri Türkçe karakterleri doğru göstersin
CR, LF = chr(13), chr(10)


def crlf(text: str) -> str:
    """Windows satır sonu (.bat dosyaları için şart)."""
    return text.replace(CR + LF, LF).replace(LF, CR + LF)


def write_zip(output: Path, files: list[Path], extra: dict[str, str]) -> None:
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in files:
            zf.write(path, f"{TOP_FOLDER}/{path.relative_to(ROOT).as_posix()}")
        for name, text in extra.items():
            zf.writestr(name, text)
    print(f"Hazır: {output}  ({len(files)} dosya, {output.stat().st_size // 1024} KB)")


def main() -> int:
    files = sorted(p for p in ROOT.rglob("*") if p.is_file() and included(p.relative_to(ROOT)))
    names = {p.relative_to(ROOT).as_posix() for p in files}
    missing = [r for r in REQUIRED if r not in names]
    if missing:
        print("HATA: pakette olması gereken dosyalar yok:", ", ".join(missing))
        return 1
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    changes_file = ROOT / "YENILIKLER.txt"
    changes = changes_file.read_text(encoding="utf-8").strip() if changes_file.exists() else "-"

    write_zip(OUTPUT, files, {})
    update_files = [p for p in files if p.relative_to(ROOT).as_posix() not in UPDATE_EXCLUDED]
    write_zip(
        ROOT.parent / f"KuyumcuEkran-Guncelleme-{version}.zip",
        update_files,
        {
            "GUNCELLE.bat": crlf(UPDATE_BAT_SOURCE.read_text(encoding="utf-8")),  # .bat için CRLF şart
            "OKU-BENI.txt": BOM + crlf(UPDATE_README.format(version=version, changes=changes)),
        },
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
