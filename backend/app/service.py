"""Fiyat servisi: çalışma saatine göre zamanlanmış veri çekme, değişim eşiği ve ekrana yayın.

Akış (her TICK_SECONDS'ta bir tur):
- Dükkân kapalı  → kaynağa istek atılmaz; ekran "kapalı" görünümüne geçer.
- Açık + sırası geldi (aralık doldu / yeni açıldı) → veri çekilir.
    Başarılı  → ekrandaki fiyatlar sadece has altın farkı eşiği geçtiyse yenilenir.
    Başarısız → retry_seconds sonra en fazla max_retries kez tekrar, sonra normal aralık.
- "Şimdi güncelle" saat ve eşik beklemeden çeker ve ekranı günceller.
"""

from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Any, Callable, Optional

import httpx
from fastapi import WebSocket

from .config_store import ConfigError, ConfigStore
from .daily_change import DailyBase, change_percent, load_base, next_base, save_base
from .fetcher import FetchError, HttpFetcher, LiveFetcher, MockFetcher, SocketFetcher
from .history import PriceHistory
from .pricing import build_display_rows
from .schedule import TZ, closing_time, is_open, next_opening, now_istanbul
from .schemas import Product, Quote, Settings, WorkSettings
from .threshold import has_price, should_update

log = logging.getLogger("kuyumcu")
TICK_SECONDS = 5  # ekran bu aralıkla yayın alır (bağlantı kontrolü için); veri çekme ayrı zamanlanır


def env_flag(name: str) -> Optional[bool]:
    value = os.getenv(name, "").strip().lower()
    if value in {"1", "true", "evet", "yes"}:
        return True
    if value in {"0", "false", "hayir", "no"}:
        return False
    return None


def iso(moment: Optional[datetime]) -> Optional[str]:
    return moment.isoformat(timespec="seconds") if moment else None


@dataclass(frozen=True)
class PriceState:
    settings: Settings = field(default_factory=Settings)
    products: tuple[Product, ...] = ()
    quotes: dict[str, Quote] = field(default_factory=dict)        # son çekilen (canlı) fiyatlar
    online: bool = False                                           # son çekim başarılı mı
    last_fetch: Optional[datetime] = None                          # son başarılı çekim
    last_error: Optional[str] = None
    shown_quotes: dict[str, Quote] = field(default_factory=dict)  # ekrandaki fiyatların kaynağı (referans)
    shown_at: Optional[datetime] = None                            # ekrandaki fiyatların saati
    is_open: bool = True
    next_fetch: Optional[datetime] = None
    retries: int = 0
    live_has: Optional[Quote] = None          # sürekli bağlantıdan gelen son has alış/satış
    live_has_at: Optional[datetime] = None
    daily_base: Optional[DailyBase] = None    # günün 08:00 has fiyatı: ekrandaki % değişimin bazı


class Hub:
    """Bağlı ekranlara (WebSocket) mesaj yayar."""

    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()

    def add(self, ws: WebSocket) -> None:
        self._clients = self._clients | {ws}

    def remove(self, ws: WebSocket) -> None:
        self._clients = self._clients - {ws}

    async def broadcast(self, message: dict[str, Any]) -> None:
        for ws in tuple(self._clients):
            try:
                await ws.send_json(message)
            except Exception:  # kopmuş istemci; listeden çıkar
                self.remove(ws)


class PriceService:
    def __init__(
        self, store: ConfigStore, client: httpx.AsyncClient, now: Callable[[], datetime] = now_istanbul
    ) -> None:
        self.store = store
        self._now = now
        self.hub = Hub()
        self.state = PriceState()
        self._socket = SocketFetcher()
        self._live = LiveFetcher(self._socket, HttpFetcher(client))
        self._mock = MockFetcher()
        self._lock = asyncio.Lock()
        self.history = PriceHistory(store.history_path)  # günlük ortalama net fiyatlar  # zamanlayıcı ile "Şimdi güncelle" aynı anda çekmesin

    # ---------- Ayarlar ----------

    def is_mock(self) -> bool:
        override = env_flag("MOCK")
        return self.state.settings.mock if override is None else override

    def reload_config(self) -> None:
        """Dosyaları okur; bozuksa son geçerli ayarlar kullanılmaya devam eder."""
        settings, products = self.state.settings, self.state.products
        try:
            settings = self.store.load_settings()
        except ConfigError as exc:
            log.error("%s", exc)
        try:
            products = self.store.load_products()
        except ConfigError as exc:
            log.error("%s", exc)
        self.state = replace(self.state, settings=settings, products=products)

    async def update_products(self, products: tuple[Product, ...]) -> None:
        self.store.save_products(products)
        self.state = replace(self.state, products=products)
        await self.broadcast()

    async def update_work_settings(self, work: WorkSettings) -> None:
        """Panel ayarları: kaydedilir ve yeniden başlatmadan hemen uygulanır."""
        old = self.state.settings
        settings = self.store.save_work_settings(work)
        self.state = replace(self.state, settings=settings)
        if settings.fetch_interval_minutes != old.fetch_interval_minutes and self.state.next_fetch:
            base = self.state.last_fetch or self._now()
            self.state = replace(self.state, next_fetch=base + timedelta(minutes=settings.fetch_interval_minutes))
        if settings.threshold_tl != old.threshold_tl:
            self._apply_threshold(force=False)  # yeni eşik eldeki canlı veriyle hemen değerlendirilir
        self._update_open_state(self._now())
        await self.broadcast()

    # ---------- Veri çekme ----------

    async def fetch(self, force_publish: bool = False) -> bool:
        """Kaynaktan bir kez çeker. Başarılıysa ekran eşiğe göre (force ise her durumda) güncellenir."""
        async with self._lock:
            fetcher = self._mock if self.is_mock() else self._live
            try:
                fresh = await fetcher.fetch(self.state.settings)
            except FetchError as exc:
                self.state = replace(self.state, online=False, last_error=str(exc))
                log.warning("Fiyat alınamadı: %s", exc)
                return False
            now = self._now()
            # Kısmi gelse bile bilinen diğer kodlar korunur
            quotes = {**self.state.quotes, **fresh}
            self.state = replace(self.state, quotes=quotes, online=True, last_fetch=now, last_error=None)
            self._touch_daily_base()
            self._apply_threshold(force=force_publish)
            if not self.is_mock():  # sahte veriyi önbelleğe ve geçmişe yazma
                self._save_cache(quotes, now)
                self.history.record(now, self.state.products, quotes, self.state.settings.has_code)
            return True

    def _apply_threshold(self, force: bool) -> None:
        s = self.state
        if not s.quotes:
            return
        code = s.settings.has_code
        if force or should_update(has_price(s.shown_quotes, code), has_price(s.quotes, code), s.settings.threshold_tl):
            self.state = replace(s, shown_quotes=s.quotes, shown_at=s.last_fetch or self._now())

    async def refresh_once(self) -> None:
        """Bir çekim yapıp ekrana yayınlar (testler ve elle tetikleme için)."""
        self.reload_config()
        await self.fetch()
        await self.broadcast()

    async def fetch_now(self) -> bool:
        """"Şimdi güncelle": saat ve eşik beklemeden çeker, ekranı günceller; aralık yeniden başlar."""
        ok = await self.fetch(force_publish=True)
        if ok:
            interval = timedelta(minutes=self.state.settings.fetch_interval_minutes)
            self.state = replace(self.state, retries=0, next_fetch=self._now() + interval)
        await self.broadcast()
        return ok

    # ---------- Zamanlama ----------

    def _update_open_state(self, now: datetime) -> bool:
        open_now = is_open(now, self.state.settings)
        if not open_now:
            # Kapanınca sıradaki çekim unutulur: açılışta hemen çekilsin
            self.state = replace(self.state, is_open=False, next_fetch=None, retries=0)
        else:
            self.state = replace(self.state, is_open=True)
        return open_now

    async def tick(self) -> None:
        self.reload_config()
        now = self._now()
        if self._update_open_state(now):
            due = self.state.next_fetch is None or now >= self.state.next_fetch
            if due:
                await self._scheduled_fetch()
        await self.broadcast()

    async def _scheduled_fetch(self) -> None:
        settings = self.state.settings
        started = self._now()  # aralık çekimin başladığı andan sayılır: çekim süresi kaymaya yol açmasın
        ok = await self.fetch()
        if ok:
            retries, wait = 0, timedelta(minutes=settings.fetch_interval_minutes)
        elif self.state.retries < settings.max_retries:
            retries, wait = self.state.retries + 1, timedelta(seconds=settings.retry_seconds)
            log.info("Tekrar denenecek (%d/%d) %d sn sonra", retries, settings.max_retries, settings.retry_seconds)
        else:
            retries, wait = 0, timedelta(minutes=settings.fetch_interval_minutes)
        self.state = replace(self.state, retries=retries, next_fetch=started + wait)

    async def run_forever(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:
                log.exception("Fiyat döngüsünde beklenmeyen hata")
            await asyncio.sleep(TICK_SECONDS)

    # ---------- Önbellek ----------

    def load_cache(self) -> None:
        if self.is_mock():
            return
        self.state = replace(self.state, daily_base=load_base(self.store.daily_base_path))
        try:
            quotes, saved_at = self.store.load_last_quotes()
        except ConfigError as exc:
            log.error("%s", exc)
            return
        if quotes:
            when = saved_at.replace(tzinfo=TZ) if saved_at and saved_at.tzinfo is None else saved_at
            self.state = replace(self.state, quotes=quotes, last_fetch=when, shown_quotes=quotes, shown_at=when)
            log.info("Son kaydedilen fiyatlar yüklendi (%s)", when)

    def _save_cache(self, quotes: dict[str, Quote], when: datetime) -> None:
        try:
            self.store.save_last_quotes(quotes, when)
        except ConfigError as exc:
            log.error("%s", exc)

    async def close(self) -> None:
        await self._socket.close()

    # ---------- Bilgi / yayın ----------

    def data_age(self) -> Optional[float]:
        """Son başarılı çekimden bu yana geçen saniye; MOCK modunda None."""
        if self.is_mock() or self.state.last_fetch is None:
            return None
        return (self._now() - self.state.last_fetch).total_seconds()

    def status_info(self) -> dict[str, Any]:
        """Yönetim paneli için: açık/kapalı, son/sonraki çekim, has altın karşılaştırması."""
        s = self.state
        now = self._now()
        closes = closing_time(now, s.settings) if s.is_open else None
        if closes is not None and is_open(closes, s.settings):
            closes = None  # kesintisiz açık (ör. 24 saat): kapanış yok
        live = has_price(s.quotes, s.settings.has_code)
        ref = has_price(s.shown_quotes, s.settings.has_code)
        return {
            "is_open": s.is_open,
            "next_open": iso(next_opening(now, s.settings)) if not s.is_open else None,
            "closes_at": iso(closes),
            "online": s.online,
            "last_error": s.last_error,
            "last_fetch": iso(s.last_fetch),
            "next_fetch": iso(s.next_fetch),
            "retries": s.retries,
            "shown_at": iso(s.shown_at),
            "live_has": live,
            "reference_has": ref,
            "difference": None if live is None or ref is None else round(live - ref, 2),
            "threshold_tl": s.settings.threshold_tl,
            "fetch_interval_minutes": s.settings.fetch_interval_minutes,
            "mock": self.is_mock(),
        }

    def display_payload(self) -> dict[str, Any]:
        s = self.state
        now = self._now()
        return {
            "type": "prices",
            "rows": [r.model_dump() for r in build_display_rows(s.products, s.shown_quotes, s.settings.has_code)],
            "online": s.online,
            "has_data": bool(s.shown_quotes),
            "last_update": iso(s.shown_at),  # ekrandaki fiyatların saati
            "source": "Test verisi" if self.is_mock() else "Haremaltın",
            "closed": not s.is_open,
            "closed_display": s.settings.closed_display,
            "next_open": iso(next_opening(now, s.settings)) if not s.is_open else None,
            "price_title": s.settings.price_title,
            "flash_seconds": s.settings.flash_seconds,
            "mock": self.is_mock(),
            # Sol üstteki küçük has alış/satış: eşikten bağımsız, her çekimdeki canlı değer
            "has_live": self._has_live(),
            # Ürün ile fiyat arasındaki "▲ %0,85": has fiyatının bu sabah 08:00'den beri değişimi (anlık)
            "daily_change": self._daily_change(),
        }

    async def on_live_has(self, quote: Quote) -> None:
        """Sürekli bağlantıdan yeni has alış/satış: saklanır ve ekranlara hemen gönderilir."""
        self.state = replace(self.state, live_has=quote, live_has_at=self._now())
        self._touch_daily_base()
        await self.hub.broadcast({"type": "has_live", "alis": quote.alis, "satis": quote.satis,
                                  "daily_change": self._daily_change()})

    def _live_has_satis(self) -> Optional[float]:
        has = self._has_live()
        return has["satis"] if has else None

    def _touch_daily_base(self) -> None:
        """Yeni gün dönemi (08:00) başladıysa o anki has fiyatını baz yapar ve kaydeder."""
        base = next_base(self.state.daily_base, self._now(), self._live_has_satis())
        if base == self.state.daily_base or base is None:
            return
        self.state = replace(self.state, daily_base=base)
        log.info("Günlük baz has fiyatı: %s (%s)", base.price, base.day)
        if not self.is_mock():
            save_base(self.store.daily_base_path, base)

    def _daily_change(self) -> Optional[float]:
        return change_percent(self.state.daily_base, self._live_has_satis())

    def _has_live(self) -> Optional[dict[str, Optional[float]]]:
        s = self.state
        newer_stream = s.live_has is not None and (s.last_fetch is None or (s.live_has_at or s.last_fetch) >= s.last_fetch)
        quote = s.live_has if newer_stream else s.quotes.get(s.settings.has_code)
        if quote is None or (quote.alis is None and quote.satis is None):
            return None
        return {"alis": quote.alis, "satis": quote.satis}

    async def broadcast(self) -> None:
        await self.hub.broadcast(self.display_payload())
