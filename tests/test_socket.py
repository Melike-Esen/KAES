"""Soket kaynağı testleri. Gerçek ağa bağlanmaz; sahte Socket.IO istemcisi kullanılır.

Mesaj örnekleri 18.11.2026'da hrmsocketonly.haremaltin.com'dan alınan gerçek yayından kısaltılmıştır.
"""

import asyncio

import pytest

from backend.app.fetcher import FetchError, LiveFetcher, SocketFetcher, parse_payload
from backend.app.schemas import EndpointConfig, Quote, Settings, SocketConfig

FIRST_MESSAGE = {
    "meta": {"time": 1795007606021},
    "data": {
        "CEYREK_YENI": {"code": "CEYREK_YENI", "alis": 10070, "satis": 10162, "tarih": "18-11-2026 16:13:26",
                        "dir": {"alis_dir": "", "satis_dir": "down"}, "dusuk": 10093, "yuksek": 10371},
        "ALTIN": {"code": "ALTIN", "alis": "6185.480", "satis": "6216.480"},
        "USDKG": {"code": "USDKG", "alis": "121950.0", "satis": "122400.0"},
        "OMRUSD": {"alis": 0, "satis": 0, "tarih": "", "dusuk": None, "kapanis": 2.591},
    },
}
UPDATE_MESSAGE = {"meta": {"time": 1795007607272}, "data": {"ALTIN": {"code": "ALTIN", "alis": "6185.560", "satis": "6216.560"}}}


def test_real_message_format_is_parsed():
    quotes = parse_payload(FIRST_MESSAGE)
    assert quotes["CEYREK_YENI"].satis == 10162
    assert quotes["ALTIN"].alis == pytest.approx(6185.48)  # "6185.480" ondalık nokta
    assert quotes["USDKG"].satis == 122400
    assert "OMRUSD" not in quotes  # 0 = fiyat yok


class FakeClient:
    """socketio.AsyncClient yerine: connect'te verilen mesajları yayınlar."""

    def __init__(self, messages, fail=False, calls=None):
        self.messages = messages
        self.fail = fail
        self.calls = calls if calls is not None else []
        self.handlers = {}
        self.disconnected = False

    def on(self, event, handler):
        self.handlers[event] = handler

    async def connect(self, url, transports=None, headers=None):
        self.calls.append((url, headers))
        if self.fail:
            raise ConnectionError("ağ yok")
        for message in self.messages:
            self.handlers["price_changed"](message)

    async def disconnect(self):
        self.disconnected = True


def _settings(**socket_kw):
    return Settings(socket=SocketConfig(first_data_timeout=0.3, **socket_kw))


@pytest.fixture(autouse=True)
def fast_collect(monkeypatch):
    monkeypatch.setattr(SocketFetcher, "COLLECT_SECONDS", 0)


def test_one_shot_fetch_merges_and_disconnects():
    clients = []

    def factory():
        clients.append(FakeClient([FIRST_MESSAGE, UPDATE_MESSAGE]))
        return clients[-1]

    fetcher = SocketFetcher(factory)
    quotes = asyncio.run(fetcher.fetch(_settings()))
    assert quotes["ALTIN"].satis == pytest.approx(6216.56)  # güncellenen
    assert quotes["CEYREK_YENI"].satis == 10162  # ilk mesajdan
    assert clients[0].disconnected  # bağlantı açık bırakılmaz
    url, headers = clients[0].calls[0]
    assert url == "https://hrmsocketonly.haremaltin.com" and headers["Origin"] == "https://www.haremaltin.com"


def test_each_fetch_opens_a_new_connection():
    calls = []
    fetcher = SocketFetcher(lambda: FakeClient([FIRST_MESSAGE], calls=calls))
    asyncio.run(fetcher.fetch(_settings()))
    asyncio.run(fetcher.fetch(_settings()))
    assert len(calls) == 2


def test_connection_error_is_reported():
    fetcher = SocketFetcher(lambda: FakeClient([], fail=True))
    with pytest.raises(FetchError, match="bağlanılamadı"):
        asyncio.run(fetcher.fetch(_settings()))


def test_no_message_times_out():
    fetcher = SocketFetcher(lambda: FakeClient([]))
    with pytest.raises(FetchError, match="zamanında"):
        asyncio.run(fetcher.fetch(_settings()))


def test_data_age_after_success():
    now = [100.0]
    fetcher = SocketFetcher(lambda: FakeClient([FIRST_MESSAGE]), clock=lambda: now[0])
    assert fetcher.data_age() is None
    asyncio.run(fetcher.fetch(_settings()))
    now[0] += 42
    assert fetcher.data_age() == 42


def test_socket_disabled():
    with pytest.raises(FetchError, match="kapalı"):
        asyncio.run(SocketFetcher(lambda: FakeClient([])).fetch(_settings(enabled=False)))


class StubSource:
    def __init__(self, result=None, error=None):
        self.result, self.error, self.called = result, error, False

    async def fetch(self, settings):
        self.called = True
        if self.error:
            raise FetchError(self.error)
        return self.result


def test_live_fetcher_prefers_socket():
    quotes = {"A": Quote(code="A", satis=1)}
    socket, http = StubSource(result=quotes), StubSource(result={})
    assert asyncio.run(LiveFetcher(socket, http).fetch(Settings())) == quotes
    assert http.called is False


def test_live_fetcher_falls_back_to_http_endpoints():
    quotes = {"B": Quote(code="B", satis=2)}
    socket, http = StubSource(error="soket yok"), StubSource(result=quotes)
    settings = Settings(endpoints=(EndpointConfig(url="https://x.example"),))
    assert asyncio.run(LiveFetcher(socket, http).fetch(settings)) == quotes


def test_live_fetcher_skips_http_without_endpoints():
    socket, http = StubSource(error="soket yok"), StubSource(result={})
    with pytest.raises(FetchError, match="soket yok"):
        asyncio.run(LiveFetcher(socket, http).fetch(Settings()))
    assert http.called is False
