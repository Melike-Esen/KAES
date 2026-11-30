"""Günlük fiyat geçmişi: her ürünün o günkü NET (kârlı, yuvarlanmış) fiyatının ortalaması.

Her başarılı fiyat çekiminde ekrandaki ürünlerin net fiyatı ve gram has fiyatı o günün özetine eklenir.
Dakika dakika kayıt tutulmaz; gün başına ürün başına sadece toplam, adet, en düşük, en yüksek,
ilk (açılış) ve son (kapanış) fiyat saklanır. Gün değişimi İstanbul saatine göredir.
Dosya: config/fiyat_gecmisi.json (güncellemelerde korunur), en fazla KEEP_DAYS gün.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import os
import tempfile
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Mapping, Sequence

from .pricing import compute_price
from .schedule import TZ
from .schemas import Product, Quote
from .threshold import has_price

log = logging.getLogger("kuyumcu")
KEEP_DAYS = 730
HAS_KEY = "__has__"  # gram has fiyatı, ürünlerden ayrı tutulur


@dataclass(frozen=True)
class Stat:
    """Bir ürünün bir gündeki özeti."""

    total: float
    count: int
    low: float
    high: float
    first: float
    last: float

    @property
    def average(self) -> float:
        return self.total / self.count

    @staticmethod
    def start(price: float) -> "Stat":
        return Stat(price, 1, price, price, price, price)

    def add(self, price: float) -> "Stat":
        return Stat(self.total + price, self.count + 1, min(self.low, price), max(self.high, price),
                    self.first, price)

    def to_json(self) -> dict[str, float]:
        return {"total": round(self.total, 4), "count": self.count, "low": self.low,
                "high": self.high, "first": self.first, "last": self.last}

    @staticmethod
    def from_json(data: Mapping[str, Any]) -> "Stat":
        return Stat(float(data["total"]), int(data["count"]), float(data["low"]), float(data["high"]),
                    float(data["first"]), float(data["last"]))


def _local_day(moment: datetime) -> date:
    return (moment.replace(tzinfo=TZ) if moment.tzinfo is None else moment.astimezone(TZ)).date()


class PriceHistory:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._days: dict[str, dict[str, Stat]] = self._load()

    # ---------- Kayıt ----------

    def record(self, moment: datetime, products: Sequence[Product], quotes: Mapping[str, Quote],
               has_code: str) -> None:
        """Bir çekimdeki net fiyatları o günün özetine ekler ve dosyaya yazar."""
        prices: dict[str, float] = {}
        for product in products:
            if not product.visible:
                continue
            price = compute_price(product, quotes, has_code)
            if price is not None:
                prices[product.label] = float(price)
        gram_has = has_price(quotes, has_code)
        if gram_has is not None:
            prices[HAS_KEY] = float(gram_has)
        if not prices:
            return
        key = _local_day(moment).isoformat()
        day = dict(self._days.get(key, {}))
        for label, price in prices.items():
            day[label] = day[label].add(price) if label in day else Stat.start(price)
        cutoff = (_local_day(moment) - timedelta(days=KEEP_DAYS)).isoformat()
        self._days = {k: v for k, v in {**self._days, key: day}.items() if k > cutoff}
        self._save()

    # ---------- Okuma ----------

    def days(self, count: int, today: date) -> list[dict[str, Any]]:
        """Son `count` gün (yeniden eskiye); kaydı olmayan günler atlanır."""
        start = (today - timedelta(days=count - 1)).isoformat()
        rows = []
        for key in sorted((k for k in self._days if k >= start), reverse=True):
            day = self._days[key]
            has = day.get(HAS_KEY)
            rows.append({
                "date": key,
                "has": _summary(has) if has else None,
                "products": {label: _summary(stat) for label, stat in day.items() if label != HAS_KEY},
            })
        return rows

    def to_csv(self, count: int, today: date, labels: Sequence[str]) -> str:
        """Excel'in Türkçe ayarıyla açılan CSV (; ayraçlı, ondalık virgül, BOM'lu)."""
        rows = self.days(count, today)
        all_labels = list(labels) + sorted({l for r in rows for l in r["products"]} - set(labels))
        out = io.StringIO()
        writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
        writer.writerow(["Tarih", "Ürün", "Ortalama", "En düşük", "En yüksek", "Açılış", "Kapanış", "Ölçüm sayısı"])
        for row in rows:
            day_text = date.fromisoformat(row["date"]).strftime("%d.%m.%Y")
            entries = [("Gram has (kaynak)", row["has"])] + [(l, row["products"].get(l)) for l in all_labels]
            for label, s in entries:
                if s:
                    writer.writerow([day_text, label] + [_tr(s[k]) for k in ("average", "low", "high", "first", "last")]
                                    + [s["count"]])
        return "﻿" + out.getvalue()

    # ---------- Dosya ----------

    def _load(self) -> dict[str, dict[str, Stat]]:
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return {day: {label: Stat.from_json(s) for label, s in items.items()} for day, items in data.items()}
        except (OSError, ValueError, KeyError, TypeError) as exc:
            log.error("Fiyat geçmişi okunamadı (%s); yeni dosya başlatılıyor", exc)
            return {}

    def _save(self) -> None:
        data = {day: {label: s.to_json() for label, s in items.items()} for day, items in self._days.items()}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".gecmis-", suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp, self.path)
        except OSError as exc:
            log.error("Fiyat geçmişi yazılamadı: %s", exc)


def _summary(stat: Stat) -> dict[str, Any]:
    return {"average": round(stat.average, 2), "low": stat.low, "high": stat.high,
            "first": stat.first, "last": stat.last, "count": stat.count}


def _tr(value: float) -> str:
    """10148.5 → '10148,50' (Excel Türkçe)."""
    return f"{value:.2f}".replace(".", ",")
