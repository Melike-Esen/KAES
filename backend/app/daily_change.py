"""Günlük değişim: her sabah 08:00'deki has fiyatı "baz" alınır, ekranda o andan beri % kaç değiştiği yazar.

Gün 08:00'de başlar: 07:30'da hâlâ dünkü 08:00 fiyatı baz alınır. Program 08:00'den sonra açılırsa
o günün ilk görülen has fiyatı baz olur. Baz, program yeniden başlasa da kaybolmasın diye dosyada tutulur.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

log = logging.getLogger("kuyumcu")
BASE_HOUR = 8


@dataclass(frozen=True)
class DailyBase:
    day: date      # baz gününün tarihi (o günün 08:00'i)
    price: float   # o günün 08:00'deki has satış fiyatı


def period_day(now: datetime, hour: int = BASE_HOUR) -> date:
    """Şu an hangi günün değişim dönemindeyiz: 08:00'den önceyse dünkü dönem."""
    return now.date() if now.hour >= hour else (now - timedelta(days=1)).date()


def next_base(base: Optional[DailyBase], now: datetime, price: Optional[float]) -> Optional[DailyBase]:
    """Yeni dönem başladıysa (veya hiç baz yoksa) gelen fiyat yeni baz olur; yoksa eski baz aynen kalır."""
    if price is None or price <= 0:
        return base
    day = period_day(now)
    if base is None or base.day != day:
        return DailyBase(day=day, price=price)
    return base


def change_percent(base: Optional[DailyBase], price: Optional[float]) -> Optional[float]:
    if base is None or price is None or base.price <= 0:
        return None
    return round((price - base.price) / base.price * 100, 2)


def load_base(path: Path) -> Optional[DailyBase]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return DailyBase(day=date.fromisoformat(data["day"]), price=float(data["price"]))
    except FileNotFoundError:
        return None
    except (ValueError, KeyError, TypeError, OSError) as exc:
        log.warning("Günlük baz dosyası okunamadı (%s): %s", path.name, exc)
        return None


def save_base(path: Path, base: DailyBase) -> None:
    try:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"day": base.day.isoformat(), "price": base.price}), encoding="utf-8")
        tmp.replace(path)
    except OSError as exc:
        log.error("Günlük baz kaydedilemedi: %s", exc)
