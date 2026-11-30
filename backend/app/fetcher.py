"""Sadece veri çekme: Haremaltın canlı soketi, yedek HTTP endpoint'leri ve MOCK üretici."""

from __future__ import annotations

import asyncio
import logging
import random
import time
from contextlib import suppress
from typing import Any, Callable, Mapping, Optional, Protocol

import httpx
import socketio

from .pricing import parse_number
from .schemas import EndpointConfig, Quote, Settings, SocketConfig

log = logging.getLogger(__name__)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    ),
    "Accept": "application/json, text/javascript, */*; q=0.01",
}


class FetchError(Exception):
    """Hiçbir kaynaktan geçerli fiyat alınamadı."""


class Fetcher(Protocol):
    async def fetch(self, settings: Settings) -> dict[str, Quote]: ...


def parse_payload(payload: Any) -> dict[str, Quote]:
    """{"data": {KOD: {"alis": .., "satis": ..}}} veya {"data": [{"code": ..}]} biçimini çözer."""
    data = payload.get("data") if isinstance(payload, Mapping) else None
    if isinstance(data, Mapping):
        items = list(data.items())
    elif isinstance(data, list):
        items = [(item.get("code"), item) for item in data if isinstance(item, Mapping)]
    else:
        raise FetchError("Yanıtta 'data' alanı yok")

    quotes: dict[str, Quote] = {}
    for key, item in items:
        if not isinstance(item, Mapping):
            continue
        code = str(item.get("code") or key or "").strip().upper()
        alis, satis = _positive(item.get("alis")), _positive(item.get("satis"))
        if code and (alis is not None or satis is not None):
            quotes[code] = Quote(code=code, alis=alis, satis=satis)

    if not quotes:
        raise FetchError("Yanıtta geçerli fiyat bulunamadı")
    return quotes


def _positive(value: Any) -> Optional[float]:
    """İşlem görmeyen kodlarda kaynak 0 gönderir; bu 'fiyat yok' demektir."""
    number = parse_number(value)
    return number if number is not None and number > 0 else None


class SocketFetcher:
    """Haremaltın canlı yayınından TEK SEFERLİK fiyat çeker: bağlan → ilk (tam) mesajı al → kapat.

    Bağlantı sürekli açık tutulmaz; böylece dükkân kapalıyken kaynağa hiç istek gitmez ve
    çekme aralığı (ör. 5 dk) gerçekten uygulanır. İlk mesaj tüm kodları içerir; kısa bir süre
    daha gelen kısmi güncellemeler de birleştirilir.
    """

    COLLECT_SECONDS = 1.0  # ilk mesajdan sonra kısmi güncellemeleri toplama süresi

    def __init__(
        self,
        client_factory: Optional[Callable[[], Any]] = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._factory = client_factory or (lambda: socketio.AsyncClient(reconnection=False))
        self._clock = clock
        self._last_data: Optional[float] = None

    def data_age(self) -> Optional[float]:
        """Son başarılı çekimden bu yana geçen saniye (hiç çekilmediyse None)."""
        return None if self._last_data is None else self._clock() - self._last_data

    async def fetch(self, settings: Settings) -> dict[str, Quote]:
        config = settings.socket
        if not config.enabled:
            raise FetchError("Soket kapalı (settings.json -> socket.enabled)")
        quotes: dict[str, Quote] = {}
        first = asyncio.Event()

        def on_message(payload: Any) -> None:
            try:
                quotes.update(parse_payload(payload))
            except FetchError:
                return  # sadece sıfır değer içeren mesaj vb.
            first.set()

        client = self._factory()
        client.on(config.event, on_message)
        try:
            await asyncio.wait_for(
                client.connect(
                    config.url,
                    transports=["websocket"],
                    headers={"User-Agent": DEFAULT_HEADERS["User-Agent"], **config.headers},
                ),
                timeout=settings.request_timeout,
            )
            await asyncio.wait_for(first.wait(), timeout=max(config.first_data_timeout, 0.1))
            await asyncio.sleep(self.COLLECT_SECONDS)
        except asyncio.TimeoutError as exc:
            raise FetchError(f"Kaynak zamanında yanıt vermedi ({config.url})") from exc
        except FetchError:
            raise
        except Exception as exc:  # ağ hataları
            raise FetchError(f"Kaynağa bağlanılamadı: {type(exc).__name__}: {exc}") from exc
        finally:
            with suppress(Exception):
                await client.disconnect()
        if not quotes:
            raise FetchError("Kaynaktan fiyat gelmedi")
        self._last_data = self._clock()
        return quotes

    async def close(self) -> None:
        """Kalıcı bağlantı yok; uyumluluk için."""


class LiveFetcher:
    """Önce soketi, o olmazsa settings.endpoints içindeki HTTP adreslerini dener."""

    def __init__(self, socket_fetcher: SocketFetcher, http_fetcher: "HttpFetcher") -> None:
        self._socket = socket_fetcher
        self._http = http_fetcher

    async def fetch(self, settings: Settings) -> dict[str, Quote]:
        errors: list[str] = []
        try:
            return await self._socket.fetch(settings)
        except FetchError as exc:
            errors.append(str(exc))
        if settings.endpoints:
            try:
                return await self._http.fetch(settings)
            except FetchError as exc:
                errors.append(str(exc))
        raise FetchError(" | ".join(errors))


class HttpFetcher:
    """settings.endpoints listesini sırayla dener; ilk başarılı yanıtı döner."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def fetch(self, settings: Settings) -> dict[str, Quote]:
        if not settings.endpoints:
            raise FetchError("settings.json içinde endpoint tanımlı değil")
        errors: list[str] = []
        for endpoint in settings.endpoints:
            try:
                return await self._fetch_one(endpoint, settings.request_timeout)
            except (httpx.HTTPError, ValueError, FetchError) as exc:
                message = f"{endpoint.url}: {type(exc).__name__}: {exc}"
                log.warning("Kaynak başarısız -> %s", message)
                errors.append(message)
        raise FetchError(" | ".join(errors))

    async def _fetch_one(self, endpoint: EndpointConfig, timeout: float) -> dict[str, Quote]:
        response = await self._client.request(
            endpoint.method,
            endpoint.url,
            data=endpoint.form or None,
            headers={**DEFAULT_HEADERS, **endpoint.headers},
            timeout=timeout,
        )
        response.raise_for_status()
        return parse_payload(response.json())


MOCK_BASE: dict[str, tuple[float, float]] = {
    "CEYREK_YENI": (9950, 10150),
    "CEYREK_ESKI": (9850, 10100),
    "YARIM_YENI": (19900, 20300),
    "YARIM_ESKI": (19700, 20200),
    "TEK_YENI": (39700, 40600),
    "TEK_ESKI": (39400, 40400),
    "ATA_YENI": (40500, 41300),
    "ATA_ESKI": (40300, 41200),
    "GREMESE_YENI": (99800, 101800),
    "GREMESE_ESKI": (99000, 101300),
    "ATA5_YENI": (203000, 209500),
    "ATA5_ESKI": (202000, 208500),
    "AYAR22": (5640, 5790),
    "AYAR14": (3350, 3700),
    "KULCEALTIN": (6150, 6235),
    "ALTIN": (6120, 6190),
    "USDTRY": (40.85, 40.95),
    "EURTRY": (47.30, 47.55),
}


class MockFetcher:
    """İnternetsiz test: taban fiyatların etrafında küçük rastgele oynamalar üretir."""

    def __init__(self, seed: int | None = None, base: Mapping[str, tuple[float, float]] = MOCK_BASE):
        self._rng = random.Random(seed)
        self._base = dict(base)
        self._drift = {code: 1.0 for code in self._base}

    async def fetch(self, settings: Settings) -> dict[str, Quote]:
        self._drift = {code: self._next_drift(d) for code, d in self._drift.items()}
        return {
            code: Quote(code=code, alis=_scale(alis, self._drift[code]), satis=_scale(satis, self._drift[code]))
            for code, (alis, satis) in self._base.items()
        }

    def _next_drift(self, current: float) -> float:
        if self._rng.random() > 0.4:  # çoğu turda fiyat sabit kalsın
            return current
        step = self._rng.uniform(-0.002, 0.002)
        pull = (1.0 - current) * 0.1  # tabana doğru geri çekme
        return current + step + pull


def _scale(value: float, factor: float) -> float:
    return round(value * factor, 2 if value < 1000 else 0)
