"""Değişim eşiği: ekrandaki fiyatlar has altının gram fiyatı yeterince oynayınca yenilenir.

Karşılaştırma bir önceki çekimle değil, EKRANDA ŞU AN KULLANILAN has fiyatıyla (referans) yapılır.
Böylece küçük artışlar birikip eşiği geçince ekran güncellenir.
"""

from __future__ import annotations

from typing import Mapping, Optional

from .schemas import Quote


def has_price(quotes: Mapping[str, Quote], code: str) -> Optional[float]:
    """Has altının gram satış fiyatı (TL); yoksa None."""
    quote = quotes.get(code)
    return quote.satis if quote is not None else None


def should_update(reference: Optional[float], live: Optional[float], threshold: float) -> bool:
    """Ekrandaki fiyatlar yeni fiyatlarla yenilenmeli mi?

    - Eşik kapalıysa (0) her yeni veride güncellenir.
    - Ekranda henüz referans yoksa veya has fiyatı okunamıyorsa güncellenir (eski fiyatta takılı kalmasın).
    - Aksi halde |canlı - referans| >= eşik ise güncellenir.
    """
    if threshold <= 0 or reference is None or live is None:
        return True
    return abs(live - reference) >= threshold - 1e-9
