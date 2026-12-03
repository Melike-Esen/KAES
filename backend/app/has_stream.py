"""Gram has alış/satış için Haremaltın yayınına SÜREKLİ bağlantı (TV'nin sol üstündeki küçük A/S).

Ürün fiyatları bundan etkilenmez: onlar yine çekme aralığı ve değişim eşiğine göre güncellenir.
Doğrulanmış davranış (03.12.2026): bağlantı açık kalınca 'price_changed' olayı 1–2 sn'de bir
kısmi veri gönderir; has kodu (ALTIN) alış ve satışıyla birlikte yaklaşık her 1,5 sn'de bir gelir.
Bağlantı koparsa 5 sn'den başlayıp 60 sn'ye kadar artan aralıkla yeniden bağlanılır.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Awaitable, Callable, Mapping, Optional

import socketio

from .fetcher import DEFAULT_HEADERS, _positive
from .schemas import Quote, Settings

log = logging.getLogger(__name__)

RETRY_MIN_SECONDS = 5
RETRY_MAX_SECONDS = 60
DISABLED_CHECK_SECONDS = 10


class HasStream:
    def __init__(
        self,
        on_change: Optional[Callable[[Quote], Awaitable[None]]],
        client_factory: Optional[Callable[[], Any]] = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._on_change = on_change
        self._factory = client_factory or (lambda: socketio.AsyncClient(reconnection=False))
        self._sleep = sleep
        self._last: Optional[Quote] = None

    def handle(self, payload: Any, code: str) -> Optional[Quote]:
        """Mesajda has kodu varsa ve değer değiştiyse yeni Quote; yoksa None."""
        data = payload.get("data") if isinstance(payload, Mapping) else None
        item = data.get(code) if isinstance(data, Mapping) else None
        if not isinstance(item, Mapping):
            return None
        alis, satis = _positive(item.get("alis")), _positive(item.get("satis"))
        if alis is None and satis is None:
            return None
        quote = Quote(code=code, alis=alis, satis=satis)
        if quote == self._last:
            return None
        self._last = quote
        return quote

    async def run(self, get_settings: Callable[[], Settings], is_enabled: Callable[[], bool]) -> None:
        """Sonsuza kadar: bağlan, dinle, koparsa bekleyip yeniden bağlan (iptal edilene kadar)."""
        delay = RETRY_MIN_SECONDS
        while True:
            if not is_enabled():
                await self._sleep(DISABLED_CHECK_SECONDS)
                continue
            if await self._listen_once(get_settings()):
                delay = RETRY_MIN_SECONDS          # bağlantı kurulduysa bekleme sıfırlanır
            await self._sleep(delay)
            delay = min(delay * 2, RETRY_MAX_SECONDS)

    async def _listen_once(self, settings: Settings) -> bool:
        config = settings.socket
        code = settings.has_code
        client = self._factory()
        pending: set[asyncio.Task[None]] = set()

        def on_message(payload: Any) -> None:
            quote = self.handle(payload, code)
            if quote is not None and self._on_change is not None:
                task = asyncio.ensure_future(self._on_change(quote))
                pending.add(task)
                task.add_done_callback(pending.discard)

        client.on(config.event, on_message)
        try:
            await asyncio.wait_for(
                client.connect(config.url, transports=["websocket"],
                               headers={"User-Agent": DEFAULT_HEADERS["User-Agent"], **config.headers}),
                timeout=settings.request_timeout,
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # ağ hatası: sonra tekrar denenir
            log.warning("Canlı has bağlantısı kurulamadı: %s: %s", type(exc).__name__, exc)
            return False
        log.info("Canlı has bağlantısı açık")
        try:
            await client.wait()                    # bağlantı kopana kadar bekler
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("Canlı has bağlantısı koptu: %s", exc)
        finally:
            try:
                await client.disconnect()
            except Exception:  # zaten kopmuş olabilir
                pass
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
        return True
