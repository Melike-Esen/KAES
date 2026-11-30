"""KULLANIM KILAVUZU.html dosyasını docs/kilavuz/sablon.html şablonundan üretir.

Şablondaki işaretler:
  {{IMG:ad}}   → docs/kilavuz/ad.jpg dosyası, sayfaya gömülü olarak
  {{ICON}}     → altın KE simgesi
  {{VERSION}}  → VERSION dosyasındaki sürüm
Kılavuz tek dosyadır; internetsiz, hem çift tıklayınca hem /kilavuz adresinden açılır.
Çalıştırma:  .venv\\Scripts\\python scripts\\kilavuz_olustur.py
"""

from __future__ import annotations

import base64
import io
import re
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs" / "kilavuz"
IMG_MARK = re.compile(r"\{\{IMG:([a-z0-9_]+)\}\}")


def b64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode()


def icon_png() -> str:
    ico = Image.open(ROOT / "frontend" / "assets" / "kuyumcu.ico")
    ico.size = (256, 256)
    buf = io.BytesIO()
    ico.convert("RGBA").resize((128, 128), Image.LANCZOS).save(buf, "PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


def embed_image(match: re.Match[str]) -> str:
    path = DOCS / f"{match.group(1)}.jpg"
    if not path.exists():
        raise SystemExit(f"Görsel bulunamadı: {path}")
    return "data:image/jpeg;base64," + b64(path)


def main() -> None:
    html = (DOCS / "sablon.html").read_text(encoding="utf-8")
    html = IMG_MARK.sub(embed_image, html)
    html = (html.replace("{{ICON}}", icon_png())
                .replace("{{VERSION}}", (ROOT / "VERSION").read_text(encoding="utf-8").strip()))
    if "{{" in html:
        raise SystemExit("Şablonda doldurulmamış alan kaldı: " + html[html.index("{{"):html.index("{{") + 40])
    out = ROOT / "KULLANIM KILAVUZU.html"
    out.write_text(html, encoding="utf-8")
    print(f"Kılavuz oluşturuldu: {out} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
