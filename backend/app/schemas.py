"""Pydantic modelleri: ürün ayarları, uygulama ayarları, ham kur ve ekran verisi."""

from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PriceField = Literal["satis", "alis"]
MAX_PRODUCTS = 16       # ekranda okunaklı kalabilecek en fazla satır
MAX_LABEL_LENGTH = 28   # ekrandaki ad sütununa sığacak uzunluk
DEFAULT_HAS_CODE = "ALTIN"  # gram has fiyatının okunduğu kaynak kodu


class Product(BaseModel):
    """products.json içindeki tek bir ürün satırı."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str = Field(min_length=1, max_length=MAX_LABEL_LENGTH)
    source_code: str = Field(default="", max_length=60)
    field: PriceField = "satis"
    multiplier: float = Field(default=1.0, gt=0, le=10)
    add: float = Field(default=0.0, ge=-1_000_000, le=1_000_000)
    round_to: float = Field(default=1.0, ge=0, le=100_000)
    manual_price: Optional[float] = Field(default=None, gt=0, le=100_000_000)
    # Doluysa ham fiyat = gram has × milyem (kaynak koddaki fiyat yerine). Boş = kaynak fiyat.
    milyem: Optional[float] = Field(default=None, gt=0, le=100)
    visible: bool = True
    # Ekrandaki ikon: frontend/assets/photos içindeki dosya adı (boşsa ada göre otomatik seçilir)
    icon: Optional[str] = Field(default=None, pattern=r"^[a-z0-9][a-z0-9-]*\.png$")

    @field_validator("icon", mode="before")
    @classmethod
    def _empty_icon_is_none(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return None
        return value

    @field_validator("label")
    @classmethod
    def _strip_label(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Ürün adı boş olamaz")
        return cleaned

    @field_validator("source_code")
    @classmethod
    def _normalize_code(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("manual_price", "milyem", mode="before")
    @classmethod
    def _empty_number_is_none(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return None
        return value


class ProductList(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    products: tuple[Product, ...] = Field(default=(), max_length=MAX_PRODUCTS)


class EndpointConfig(BaseModel):
    """Sırayla denenecek bir veri kaynağı adresi."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    url: str = Field(pattern=r"^https?://")
    method: Literal["GET", "POST"] = "POST"
    form: dict[str, str] = Field(default_factory=dict)
    headers: dict[str, str] = Field(default_factory=dict)


DEFAULT_LABELS: tuple[str, ...] = (
    "ÇEYREK",
    "YARIM",
    "TEK ATA",
    "CUMHURİYET ATA",
    "SARI LİRA",
    "2.5 ATA",
    "5'İ BİRYERDE",
    "22 AYAR GRAM",
    "24 AYAR GRAM",
    "HAS ALTIN",
)


def label_key(label: str) -> str:
    """Türkçe harflere duyarlı karşılaştırma anahtarı ('Çeyrek' == 'ÇEYREK', 'İ'/'i' ve 'I'/'ı')."""
    return " ".join(label.replace("İ", "i").replace("I", "ı").lower().split())


def label_errors(products: tuple["Product", ...]) -> list[str]:
    """Ürün adı serbesttir ama aynı ad iki kez kullanılamaz."""
    errors: list[str] = []
    seen: set[str] = set()
    for index, product in enumerate(products, start=1):
        key = label_key(product.label)
        if key in seen:
            errors.append(f"{index}. satır: '{product.label}' iki kez kullanılmış")
        seen.add(key)
    return errors


class SocketConfig(BaseModel):
    """Haremaltın canlı fiyat yayını (Socket.IO). Doğrulanmış biçim:
    olay 'price_changed' -> {"meta": {"time": ..}, "data": {KOD: {"alis", "satis", ..}}}.
    Bağlanınca gelen ilk mesaj tüm kodları içerir; her çekimde bağlanılır, ilk mesaj alınır, kapatılır."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    enabled: bool = True
    url: str = Field(default="https://hrmsocketonly.haremaltin.com", pattern=r"^(https?|wss?)://")
    event: str = Field(default="price_changed", min_length=1)
    headers: dict[str, str] = Field(default_factory=lambda: {"Origin": "https://www.haremaltin.com"})
    first_data_timeout: float = Field(default=10, ge=0, le=60)


TIME_PATTERN = r"^([01][0-9]|2[0-3]):[0-5][0-9]$"
WEEKDAY_NAMES: tuple[str, ...] = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")
ClosedDisplay = Literal["prices", "prices_banner", "logo"]


class DayHours(BaseModel):
    """Haftanın bir günü. Kapanış açılıştan önceyse ertesi güne taşar (gece yarısını geçen çalışma);
    00:00-00:00 = 24 saat açık."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    open: bool = True
    start: str = Field(default="00:00", pattern=TIME_PATTERN)
    end: str = Field(default="00:00", pattern=TIME_PATTERN)


class SpecialDay(BaseModel):
    """Bayram, yılbaşı gibi özel gün (veya aralık): kapalı ya da özel saatli. Haftalık saatlerin önüne geçer."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    start: date
    end: Optional[date] = None           # boşsa tek gün
    yearly: bool = False                 # her yıl aynı tarihlerde (ör. 31.12 yılbaşı)
    note: str = Field(default="", max_length=60)
    closed: bool = True
    open_time: str = Field(default="09:30", pattern=TIME_PATTERN)
    close_time: str = Field(default="19:30", pattern=TIME_PATTERN)

    @model_validator(mode="after")
    def _end_after_start(self) -> "SpecialDay":
        if self.end is not None and self.end < self.start:
            raise ValueError("Özel günün bitiş tarihi başlangıçtan önce olamaz")
        return self


def _always_open() -> tuple[DayHours, ...]:
    return tuple(DayHours() for _ in WEEKDAY_NAMES)


class WorkSettings(BaseModel):
    """Yönetim panelinden değiştirilen ayarlar (config/settings.json içine yazılır)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    working_hours: tuple[DayHours, ...] = Field(default_factory=_always_open, min_length=7, max_length=7)
    special_days: tuple[SpecialDay, ...] = Field(default=(), max_length=100)
    closed_display: ClosedDisplay = "prices_banner"
    threshold_tl: float = Field(default=0, ge=0, le=100_000)          # 0 = eşik kapalı
    fetch_interval_minutes: float = Field(default=5, ge=1, le=240)


class Settings(BaseModel):
    """config/settings.json."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    # Panelde öneri olarak gösterilen adlar (serbest ad da yazılabilir)
    allowed_labels: tuple[str, ...] = Field(default=DEFAULT_LABELS)
    socket: SocketConfig = Field(default_factory=SocketConfig)
    mock: bool = False
    request_timeout: float = Field(default=8, ge=1, le=60)
    price_title: str = Field(default="SATIŞ", max_length=20)
    flash_seconds: float = Field(default=2.5, ge=0, le=30)
    endpoints: tuple[EndpointConfig, ...] = ()
    # Yönetim panelinden değişenler
    working_hours: tuple[DayHours, ...] = Field(default_factory=_always_open, min_length=7, max_length=7)
    special_days: tuple[SpecialDay, ...] = Field(default=(), max_length=100)
    closed_display: ClosedDisplay = "prices_banner"
    threshold_tl: float = Field(default=0, ge=0, le=100_000)
    fetch_interval_minutes: float = Field(default=5, ge=1, le=240)
    # Eşik ve paneldeki "gram has" bilgisi bu kodun satış fiyatından okunur
    has_code: str = DEFAULT_HAS_CODE
    retry_seconds: float = Field(default=30, ge=5, le=600)   # başarısız çekimden sonra tekrar deneme
    max_retries: int = Field(default=3, ge=0, le=10)
    # Otomatik güncelleme: GitHub'daki deploy dalında sürüm (VERSION) artınca kendini günceller
    auto_update: bool = True
    update_repo: str = Field(default="Melike-Esen/KAES", pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
    update_branch: str = Field(default="deploy", pattern=r"^[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*$")
    update_check_minutes: float = Field(default=15, ge=5, le=1440)


class Quote(BaseModel):
    """Kaynaktan gelen tek bir kodun ham alış/satış fiyatı."""

    model_config = ConfigDict(frozen=True)

    code: str
    alis: Optional[float] = None
    satis: Optional[float] = None


class DisplayRow(BaseModel):
    model_config = ConfigDict(frozen=True)

    label: str
    price: Optional[float]
    manual: bool = False
    icon: Optional[str] = None


class PreviewRow(BaseModel):
    model_config = ConfigDict(frozen=True)

    label: str
    source_code: str
    raw: Optional[float]
    price: Optional[float]
    visible: bool
    icon: str = ""
