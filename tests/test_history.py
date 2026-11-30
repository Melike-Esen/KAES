"""Günlük fiyat geçmişi: ortalama net fiyat, gün değişimi, saklama süresi, CSV."""

import asyncio
import json
from datetime import date, datetime, timedelta, timezone

from backend.app.history import KEEP_DAYS, PriceHistory
from backend.app.schedule import TZ
from backend.app.schemas import Product, Quote

PRODUCTS = (
    Product(label="ÇEYREK", source_code="CEYREK_YENI", multiplier=1.01, round_to=5),
    Product(label="SABİT", source_code="CEYREK_YENI", manual_price=12345),
    Product(label="GİZLİ", source_code="CEYREK_YENI", visible=False),
    Product(label="YOK", source_code="OLMAYAN_KOD"),
)


def quotes(ceyrek, has):
    return {"CEYREK_YENI": Quote(code="CEYREK_YENI", alis=ceyrek - 100, satis=ceyrek),
            "ALTIN": Quote(code="ALTIN", alis=has - 30, satis=has)}


def at(d, h, m=0):
    return datetime(2026, 11, d, h, m, tzinfo=TZ)


def test_daily_average_of_net_prices(tmp_path):
    hist = PriceHistory(tmp_path / "g.json")
    for hour, (c, h) in zip((10, 12, 14, 16), ((10000, 6000), (10100, 6050), (9900, 5980), (10050, 6020))):
        hist.record(at(25, hour), PRODUCTS, quotes(c, h), "ALTIN")
    day = hist.days(7, date(2026, 11, 25))[0]
    assert day["date"] == "2026-11-25"
    c = day["products"]["ÇEYREK"]
    # net fiyatlar: 10100, 10200, 9999→10000, 10150.5→10150
    assert (c["first"], c["last"], c["low"], c["high"], c["count"]) == (10100, 10150, 10000, 10200, 4)
    assert c["average"] == 10112.5
    assert day["products"]["SABİT"]["average"] == 12345        # elle fiyat sabit
    assert "GİZLİ" not in day["products"] and "YOK" not in day["products"]
    assert day["has"]["average"] == 6012.5 and day["has"]["count"] == 4


def test_new_day_starts_at_istanbul_midnight(tmp_path):
    hist = PriceHistory(tmp_path / "g.json")
    hist.record(at(25, 23, 59), PRODUCTS, quotes(10000, 6000), "ALTIN")
    hist.record(datetime(2026, 11, 25, 21, 1, tzinfo=timezone.utc), PRODUCTS, quotes(10200, 6100), "ALTIN")  # = 26.11 00:01 TR
    days = hist.days(7, date(2026, 11, 26))
    assert [d["date"] for d in days] == ["2026-11-26", "2026-11-25"]


def test_persists_and_reloads(tmp_path):
    path = tmp_path / "g.json"
    PriceHistory(path).record(at(25, 10), PRODUCTS, quotes(10000, 6000), "ALTIN")
    again = PriceHistory(path)
    again.record(at(25, 11), PRODUCTS, quotes(10200, 6000), "ALTIN")
    assert again.days(1, date(2026, 11, 25))[0]["products"]["ÇEYREK"]["count"] == 2


def test_old_days_are_dropped(tmp_path):
    hist = PriceHistory(tmp_path / "g.json")
    hist.record(at(1, 10), PRODUCTS, quotes(10000, 6000), "ALTIN")
    later = at(1, 10) + timedelta(days=KEEP_DAYS + 1)
    hist.record(later, PRODUCTS, quotes(10000, 6000), "ALTIN")
    saved = json.loads((tmp_path / "g.json").read_text(encoding="utf-8"))
    assert list(saved) == [later.date().isoformat()]


def test_corrupt_file_does_not_crash(tmp_path):
    path = tmp_path / "g.json"
    path.write_text("{bozuk", encoding="utf-8")
    hist = PriceHistory(path)
    hist.record(at(25, 10), PRODUCTS, quotes(10000, 6000), "ALTIN")
    assert hist.days(1, date(2026, 11, 25))


def test_csv_for_turkish_excel(tmp_path):
    hist = PriceHistory(tmp_path / "g.json")
    hist.record(at(25, 10), PRODUCTS, quotes(10000, 6000.5), "ALTIN")
    text = hist.to_csv(7, date(2026, 11, 25), ["ÇEYREK", "SABİT"])
    assert text.startswith("﻿Tarih;Ürün;Ortalama")
    assert "25.11.2026;ÇEYREK;10100,00;" in text
    assert "25.11.2026;Gram has (kaynak);6000,50;" in text


def test_api_history_and_csv(client):
    service = client.app.state.service
    service.history.record(datetime.now(TZ), service.state.products, service.state.quotes, "ALTIN")
    assert client.get("/api/admin/history").status_code == 401
    data = client.get("/api/admin/history?days=7", auth=AUTH).json()["data"]
    assert data["labels"][0] and data["days"][0]["products"]
    assert client.get("/api/admin/history?days=0", auth=AUTH).status_code == 422
    res = client.get("/api/admin/history.csv?days=7", auth=AUTH)
    assert res.status_code == 200 and "attachment" in res.headers["content-disposition"]
    assert res.content.startswith("﻿".encode("utf-8"))


def test_mock_data_is_not_recorded(client):
    # Test (MOCK) verisi geçmişe yazılmaz
    client.portal.call(client.app.state.service.refresh_once)
    assert not (client.config_dir / "fiyat_gecmisi.json").exists()


def test_live_fetch_is_recorded(tmp_path, monkeypatch):
    from tests.test_service import WED_NOON, make_service

    service, clock, source = make_service(tmp_path, monkeypatch, WED_NOON)
    asyncio.run(service.tick())
    days = service.history.days(1, WED_NOON.date())
    assert days and days[0]["has"]["average"] == 6000


from tests.test_api import AUTH, client  # noqa: E402,F401  (ortak fixture)
