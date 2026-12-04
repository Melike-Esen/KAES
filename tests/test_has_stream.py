"""Sol üstteki canlı has alış/satış: Haremaltın yayınına sürekli bağlantı."""

import asyncio

from backend.app.has_stream import HasStream
from backend.app.schemas import Quote, Settings
from tests.test_service import WED_NOON, make_service, run


def test_handle_reads_only_has_code_and_skips_unchanged():
    stream = HasStream(on_change=None)
    assert stream.handle({"data": {"USDTRY": {"alis": "35", "satis": "36"}}}, "ALTIN") is None
    q = stream.handle({"data": {"ALTIN": {"alis": "6171.280", "satis": "6196.120"}}}, "ALTIN")
    assert q == Quote(code="ALTIN", alis=6171.28, satis=6196.12)
    assert stream.handle({"data": {"ALTIN": {"alis": "6171.280", "satis": "6196.120"}}}, "ALTIN") is None
    assert stream.handle({"data": {"ALTIN": {"alis": "0", "satis": "0"}}}, "ALTIN") is None   # işlem yok
    assert stream.handle("bozuk", "ALTIN") is None


class FakeClient:
    """Bağlanınca birkaç mesaj gönderir, sonra bağlantı kopar."""

    def __init__(self, messages, fail=False):
        self.messages, self.fail, self.handlers = messages, fail, {}

    def on(self, event, handler):
        self.handlers[event] = handler

    async def connect(self, url, **kwargs):
        if self.fail:
            raise ConnectionError("ağ yok")

    async def wait(self):
        for m in self.messages:
            self.handlers["price_changed"](m)
            await asyncio.sleep(0)

    async def disconnect(self):
        pass


def test_run_reconnects_with_backoff_and_reports_changes():
    seen, sleeps = [], []
    clients = iter([
        FakeClient([], fail=True),
        FakeClient([{"data": {"ALTIN": {"alis": "6000", "satis": "6030"}}},
                    {"data": {"ALTIN": {"alis": "6001", "satis": "6031"}}}]),
        FakeClient([], fail=True),
    ])

    async def on_change(q):
        seen.append((q.alis, q.satis))

    async def fake_sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) >= 3:
            raise asyncio.CancelledError

    stream = HasStream(on_change=on_change, client_factory=lambda: next(clients), sleep=fake_sleep)
    try:
        asyncio.run(stream.run(lambda: Settings(), lambda: True))
    except asyncio.CancelledError:
        pass
    assert seen == [(6000, 6030), (6001, 6031)]
    assert sleeps[0] == 5 and sleeps[1] == 5 and sleeps[2] == 10   # başarılı bağlantı beklemeyi sıfırlar


def test_disabled_stream_does_not_connect():
    sleeps = []

    def factory():
        raise AssertionError("bağlanmamalıydı")

    async def fake_sleep(seconds):
        sleeps.append(seconds)
        raise asyncio.CancelledError

    stream = HasStream(on_change=None, client_factory=factory, sleep=fake_sleep)
    try:
        asyncio.run(stream.run(lambda: Settings(), lambda: False))
    except asyncio.CancelledError:
        pass
    assert sleeps == [10]


def test_service_pushes_live_has_and_prefers_newer_value(tmp_path, monkeypatch):
    service, clock, source = make_service(tmp_path, monkeypatch, WED_NOON)
    sent = []

    async def capture(message):
        sent.append(message)

    service.hub.broadcast = capture
    run(service.tick())                                     # normal çekim: 5970 / 6000
    clock.advance(seconds=30)
    run(service.on_live_has(Quote(code="ALTIN", alis=6100.5, satis=6125.25)))
    assert {k: sent[-1][k] for k in ("type", "alis", "satis")} == {"type": "has_live", "alis": 6100.5, "satis": 6125.25}
    assert service.display_payload()["has_live"] == {"alis": 6100.5, "satis": 6125.25}
    clock.advance(minutes=5)                                # sonra gelen normal çekim daha yeni
    source.has = 6200
    run(service.tick())
    assert service.display_payload()["has_live"] == {"alis": 6170, "satis": 6200}
