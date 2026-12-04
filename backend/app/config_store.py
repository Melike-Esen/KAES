"""config/ klasöründeki dosyaları okuma/yazma: ürünler, ayarlar, son fiyatlar."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Mapping, Optional, Sequence

from pydantic import ValidationError

from .schemas import Product, ProductList, Quote, Settings, WorkSettings


class ConfigError(Exception):
    """Yapılandırma dosyası okunamadı veya geçersiz."""


class ConfigStore:
    def __init__(self, config_dir: Path) -> None:
        self._dir = Path(config_dir)
        self.products_path = self._dir / "products.json"
        self.settings_path = self._dir / "settings.json"
        self.cache_path = self._dir / "last_prices.json"
        self.history_path = self._dir / "fiyat_gecmisi.json"
        self.daily_base_path = self._dir / "gunluk_baz.json"  # sabah 08:00 has fiyatı (günlük % için)

    def load_settings(self) -> Settings:
        if not self.settings_path.exists():
            return Settings()
        try:
            return Settings.model_validate(self._read_json(self.settings_path))
        except ValidationError as exc:
            raise ConfigError(f"settings.json geçersiz: {exc}") from exc

    def load_products(self) -> tuple[Product, ...]:
        if not self.products_path.exists():
            return ()
        data = self._read_json(self.products_path)
        payload = {"products": data} if isinstance(data, list) else data
        try:
            return ProductList.model_validate(payload).products
        except ValidationError as exc:
            raise ConfigError(f"products.json geçersiz: {exc}") from exc

    def save_products(self, products: Sequence[Product]) -> None:
        data = {"products": [p.model_dump() for p in products]}
        self._atomic_write(self.products_path, data)

    def save_work_settings(self, work: WorkSettings) -> Settings:
        """Panel ayarlarını settings.json'a yazar; dosyadaki diğer alanlar (kaynak adresi vb.) korunur."""
        current = self._read_json(self.settings_path) if self.settings_path.exists() else {}
        if not isinstance(current, dict):
            raise ConfigError("settings.json beklenmeyen biçimde")
        merged = {**current, **work.model_dump(mode="json")}
        try:
            settings = Settings.model_validate(merged)
        except ValidationError as exc:
            raise ConfigError(f"Ayarlar geçersiz: {exc}") from exc
        self._atomic_write(self.settings_path, merged)
        return settings

    def load_last_quotes(self) -> tuple[dict[str, Quote], Optional[datetime]]:
        """Son başarılı fiyatlar (yeniden başlatmada internet yoksa ekran boş kalmasın)."""
        if not self.cache_path.exists():
            return {}, None
        data = self._read_json(self.cache_path)
        try:
            quotes = {q["code"]: Quote.model_validate(q) for q in data["quotes"]}
            saved_at = datetime.fromisoformat(data["saved_at"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ConfigError(f"{self.cache_path.name} geçersiz: {exc}") from exc
        return quotes, saved_at

    def save_last_quotes(self, quotes: Mapping[str, Quote], saved_at: datetime) -> None:
        data = {
            "saved_at": saved_at.isoformat(timespec="seconds"),
            "quotes": [q.model_dump() for q in quotes.values()],
        }
        self._atomic_write(self.cache_path, data)

    @staticmethod
    def _read_json(path: Path) -> object:
        try:
            with path.open("r", encoding="utf-8-sig") as fh:
                return json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            raise ConfigError(f"{path.name} okunamadı: {exc}") from exc

    @staticmethod
    def _atomic_write(path: Path, data: object) -> None:
        """Önce geçici dosyaya yazar, sonra yerine taşır; yarım kalmış dosya oluşmaz."""
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.stem}-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
                fh.write("\n")
            os.replace(tmp_name, path)
        except OSError as exc:
            Path(tmp_name).unlink(missing_ok=True)
            raise ConfigError(f"{path.name} yazılamadı: {exc}") from exc
