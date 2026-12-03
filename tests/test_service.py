"""Zamanlama + eşik + çalışma saati: servis düzeyinde, sahte saat ve sahte kaynakla."""

import asyncio
import json
from datetime import datetime, timedelta

import pytest

from backend.app.config_store import ConfigStore
from backend.app.fetcher import FetchError
from backend.app.schedule import TZ
from backend.app.schemas import Quote, WorkSettings
from backend.app.service import PriceService

WEEK = [{"open": True, "start": "09:30", "end": "19:30"}] * 6 + [{"open": False, "start": "00:00", "end": "00:00"}]


class Clock:
    def __init__(self, moment):
        self.now = moment

    def __call__(self):
        return self.now

    def advance(self, **kw):
        self.now += timedelta(**kw)


class Source:
    """Sahte kaynak: has altın fiyatını sırayla döndürür, çağrı sayısını tutar."""

    def __init__(self):
        self.calls = 0
        self.has = 6000.0
        self.fail = False

    async def fetch(self, settings):
        self.calls += 1
        if self.fail:
            raise FetchError("ağ yok")
        return {
            "ALTIN": Quote(code="ALTIN", alis=self.has - 30, satis=self.has),
            "CEYREK_YENI": Quote(code="CEYREK_YENI", alis=self.has * 1.6, satis=self.has * 1.63),
        }


def make_service(tmp_path, monkeypatch, start, **settings):
    monkeypatch.delenv("MOCK", raising=False)
    data = {"mock": False, "working_hours": WEEK, "socket": {"url": "https://kaynak.example"}, **settings}
    (tmp_path / "settings.json").write_text(json.dumps(data), encoding="utf-8")
    products = {"products": [
        {"label": "ÇEYREK", "source_code": "CEYREK_YENI", "round_to": 1},
        {"label": "SABİT", "source_code": "CEYREK_YENI", "manual_price": 12345},
    ]}
    (tmp_path / "products.json").write_text(json.dumps(products), encoding="utf-8")
    clock = Clock(start)
    service = PriceService(ConfigStore(tmp_path), client=None, now=clock)
    source = Source()
    service._live = source
    service.reload_config()
    return service, clock, source


def run(coro):
    return asyncio.run(coro)


WED_NOON = datetime(2026, 11, 25, 12, 0, tzinfo=TZ)
SUNDAY = datetime(2026, 11, 29, 12, 0, tzinfo=TZ)


def test_closed_shop_sends_no_requests(tmp_path, monkeypatch):
    service, clock, source = make_service(tmp_path, monkeypatch, SUNDAY)
    for _ in range(5):
        run(service.tick())
        clock.advance(minutes=10)
    assert source.calls == 0
    payload = service.display_payload()
    assert payload["closed"] is True and payload["closed_display"] == "prices_banner"
    assert payload["next_open"].startswith("2026-11-30T09:30")


def test_fetches_immediately_at_opening(tmp_path, monkeypatch):
    service, clock, source = make_service(tmp_path, monkeypatch, datetime(2026, 11, 25, 9, 29, tzinfo=TZ))
    run(service.tick())
    assert source.calls == 0
    clock.advance(minutes=1)  # 09:30 açılış
    run(service.tick())
    assert source.calls == 1 and service.display_payload()["closed"] is False


def test_fetch_interval(tmp_path, monkeypatch):
    service, clock, source = make_service(tmp_path, monkeypatch, WED_NOON, fetch_interval_minutes=5)
    run(service.tick())
    for _ in range(9):  # 4 dk 30 sn boyunca tekrar çekilmez
        clock.advance(seconds=30)
        run(service.tick())
    assert source.calls == 1
    clock.advance(seconds=30)  # 5. dakika doldu
    run(service.tick())
    assert source.calls == 2


def test_retry_after_failure_then_normal_interval(tmp_path, monkeypatch):
    service, clock, source = make_service(tmp_path, monkeypatch, WED_NOON, fetch_interval_minutes=5)
    source.fail = True
    run(service.tick())                          # 1. deneme başarısız
    attempts = [source.calls]
    for _ in range(3):                           # 30'ar sn sonra 3 tekrar
        clock.advance(seconds=30)
        run(service.tick())
        attempts.append(source.calls)
    assert attempts == [1, 2, 3, 4]
    clock.advance(seconds=30)
    run(service.tick())
    assert source.calls == 4                     # artık normal aralık (5 dk) beklenir
    assert service.display_payload()["online"] is False
    clock.advance(minutes=5)
    source.fail = False
    run(service.tick())
    assert source.calls == 5 and service.state.online and service.state.retries == 0


def test_threshold_keeps_screen_until_accumulated_change(tmp_path, monkeypatch):
    service, clock, source = make_service(tmp_path, monkeypatch, WED_NOON, threshold_tl=10, fetch_interval_minutes=5)
    run(service.tick())
    first = {r["label"]: r["price"] for r in service.display_payload()["rows"]}
    for has in (6004, 6008):                     # referansa göre farklar 4 ve 8: ekran değişmez
        source.has = has
        clock.advance(minutes=5)
        run(service.tick())
        assert {r["label"]: r["price"] for r in service.display_payload()["rows"]} == first
    info = service.status_info()
    assert info["live_has"] == 6008 and info["reference_has"] == 6000 and info["difference"] == 8
    source.has = 6011                            # birikerek eşiği (10 ₺) geçti
    clock.advance(minutes=5)
    run(service.tick())
    after = {r["label"]: r["price"] for r in service.display_payload()["rows"]}
    assert after["ÇEYREK"] != first["ÇEYREK"]
    assert after["SABİT"] == first["SABİT"] == 12345   # elle fiyatlı ürün etkilenmez
    assert service.status_info()["reference_has"] == 6011


def test_fetch_now_works_when_closed_and_ignores_threshold(tmp_path, monkeypatch):
    service, clock, source = make_service(tmp_path, monkeypatch, SUNDAY, threshold_tl=50)
    run(service.fetch_now())
    assert source.calls == 1 and service.state.shown_quotes  # kapalıyken de çekti
    source.has = 6001                                         # eşiğin çok altında
    run(service.fetch_now())
    assert service.status_info()["reference_has"] == 6001    # yine de ekran güncellendi


def test_saving_settings_applies_immediately_and_keeps_other_fields(tmp_path, monkeypatch):
    service, clock, source = make_service(tmp_path, monkeypatch, WED_NOON)
    run(service.tick())
    assert service.display_payload()["closed"] is False
    closed_week = [{"open": False, "start": "00:00", "end": "00:00"}] * 7
    work = WorkSettings(working_hours=closed_week, closed_display="logo", threshold_tl=20, fetch_interval_minutes=3)
    run(service.update_work_settings(work))
    payload = service.display_payload()
    assert payload["closed"] is True and payload["closed_display"] == "logo"
    saved = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    assert saved["socket"]["url"] == "https://kaynak.example"   # geliştirici alanı korundu
    assert saved["threshold_tl"] == 20 and saved["fetch_interval_minutes"] == 3


def test_footer_source_and_time(tmp_path, monkeypatch):
    service, clock, source = make_service(tmp_path, monkeypatch, WED_NOON)
    run(service.tick())
    payload = service.display_payload()
    assert payload["source"] == "Haremaltın" and payload["last_update"] == "2026-11-25T12:00:00+03:00"


def test_has_live_follows_every_fetch_even_below_threshold(tmp_path, monkeypatch):
    service, clock, source = make_service(tmp_path, monkeypatch, WED_NOON, threshold_tl=50)
    assert service.display_payload()["has_live"] is None        # henüz veri yok
    run(service.tick())
    assert service.display_payload()["has_live"] == {"alis": 5970, "satis": 6000}
    source.has = 6005                                            # eşiğin altında: fiyatlar değişmez
    clock.advance(minutes=5)
    run(service.tick())
    payload = service.display_payload()
    assert payload["has_live"] == {"alis": 5975, "satis": 6005}  # ama has alış/satış güncel
    assert payload["last_update"] == "2026-11-25T12:00:00+03:00"
