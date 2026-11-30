"""Sadece fiyat hesaplama: sayı ayrıştırma, kâr uygulama, yuvarlama.

Hesap: fiyat = round_to'ya yuvarla(ham_fiyat * multiplier + add)
ham_fiyat: milyem doluysa gram has × milyem, değilse kaynak koddaki fiyat.
manual_price doluysa otomatik fiyat yerine o kullanılır.
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Mapping, Optional, Sequence

from .schemas import DEFAULT_HAS_CODE, DisplayRow, PreviewRow, Product, Quote, label_key

# Ürüne ikon seçilmemişse ada göre kullanılacak görsel (frontend/assets/photos)
DEFAULT_ICON = "coin.png"
ICONS_BY_LABEL = {
    label_key(name): icon
    for name, icon in (
        ("ÇEYREK", "ceyrek.png"),
        ("YARIM", "yarim.png"),
        ("TEK ATA", "tek-ata.png"),
        ("CUMHURİYET ATA", "cumhuriyet-ata.png"),
        ("SARI LİRA", "sari-lira.png"),
        ("2.5 ATA", "ata-2-5.png"),
        ("5'İ BİRYERDE", "bes-bir-yerde.png"),
        ("22 AYAR GRAM", "gram-22.png"),
        ("24 AYAR GRAM", "gram-24.png"),
        ("HAS ALTIN", "bar.png"),
    )
}


def resolve_icon(product: Product) -> str:
    """Seçilen ikon; yoksa ürün adına göre varsayılan."""
    return product.icon or ICONS_BY_LABEL.get(label_key(product.label), DEFAULT_ICON)

_ALLOWED = re.compile(r"^[+-]?[0-9.,]+$")


def parse_number(value: Any) -> Optional[float]:
    """Kaynaktan gelen sayıyı float'a çevirir; anlaşılamazsa None döner.

    Desteklenenler: 10187, 10187.5, "10187.50", "10.187,50" (TR), "10,187.50" (EN),
    "1.234.567" (TR binlik), "10187,5" (TR ondalık), " 10 187 ".
    Tek nokta ve virgülsüz ("6265.123") ondalık kabul edilir.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if not isinstance(value, str):
        return None

    text = value.strip().replace(" ", "").replace(" ", "")
    if not text or not _ALLOWED.match(text):
        return None

    has_dot, has_comma = "." in text, "," in text
    if has_dot and has_comma:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")  # 10.187,50
        else:
            text = text.replace(",", "")  # 10,187.50
    elif has_comma:
        text = text.replace(",", "") if text.count(",") > 1 else text.replace(",", ".")
    elif has_dot and text.count(".") > 1:
        text = text.replace(".", "")  # 1.234.567

    try:
        return float(Decimal(text))
    except InvalidOperation:
        return None


def round_to_step(value: Decimal | float, step: float) -> float:
    """En yakın step katına yuvarlar (yarım yukarı). step <= 0 ise tam sayıya."""
    amount = Decimal(str(value))
    unit = Decimal(str(step)) if step > 0 else Decimal(1)
    steps = (amount / unit).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return float(steps * unit)


def raw_price(product: Product, quotes: Mapping[str, Quote],
              has_code: str = DEFAULT_HAS_CODE) -> Optional[float]:
    """Kâr eklenmeden önceki fiyat: milyem varsa gram has × milyem, yoksa kaynak koddaki fiyat."""
    code = has_code if product.milyem is not None else product.source_code
    quote = quotes.get(code)
    value = getattr(quote, product.field) if quote is not None else None
    if value is None or product.milyem is None:
        return value
    return float(Decimal(str(value)) * Decimal(str(product.milyem)))


def compute_price(product: Product, quotes: Mapping[str, Quote],
                  has_code: str = DEFAULT_HAS_CODE) -> Optional[float]:
    if product.manual_price is not None:
        return product.manual_price
    raw = raw_price(product, quotes, has_code)
    if raw is None:
        return None
    adjusted = Decimal(str(raw)) * Decimal(str(product.multiplier)) + Decimal(str(product.add))
    return round_to_step(adjusted, product.round_to)


def build_display_rows(
    products: Sequence[Product], quotes: Mapping[str, Quote], has_code: str = DEFAULT_HAS_CODE
) -> list[DisplayRow]:
    return [
        DisplayRow(
            label=p.label,
            price=compute_price(p, quotes, has_code),
            manual=p.manual_price is not None,
            icon=resolve_icon(p),
        )
        for p in products
        if p.visible
    ]


def build_preview_rows(
    products: Sequence[Product], quotes: Mapping[str, Quote], has_code: str = DEFAULT_HAS_CODE
) -> list[PreviewRow]:
    return [
        PreviewRow(
            label=p.label,
            source_code=p.source_code,
            raw=raw_price(p, quotes, has_code),
            price=compute_price(p, quotes, has_code),
            visible=p.visible,
            icon=resolve_icon(p),
        )
        for p in products
    ]
