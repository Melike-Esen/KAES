"""Başlıktaki "HAS · BUGÜN ▲ %0,85": sabah 08:00 has fiyatına göre günlük değişim."""

from datetime import date, datetime

from backend.app.daily_change import DailyBase, change_percent, load_base, next_base, period_day, save_base


def test_period_starts_at_eight():
    assert period_day(datetime(2026, 12, 4, 7, 59)) == date(2026, 12, 3)
    assert period_day(datetime(2026, 12, 4, 8, 0)) == date(2026, 12, 4)


def test_base_is_set_once_per_day_and_renews_next_morning():
    base = next_base(None, datetime(2026, 12, 4, 8, 1), 6000.0)
    assert base == DailyBase(date(2026, 12, 4), 6000.0)
    assert next_base(base, datetime(2026, 12, 4, 15, 0), 6100.0) is base      # gün içinde değişmez
    assert next_base(base, datetime(2026, 12, 5, 7, 30), 6200.0) is base      # 08:00'den önce dünkü baz
    assert next_base(base, datetime(2026, 12, 5, 8, 0), 6200.0) == DailyBase(date(2026, 12, 5), 6200.0)
    assert next_base(base, datetime(2026, 12, 5, 9, 0), None) is base         # fiyat yoksa dokunma


def test_change_percent():
    base = DailyBase(date(2026, 12, 4), 6000.0)
    assert change_percent(base, 6051.0) == 0.85
    assert change_percent(base, 5974.8) == -0.42
    assert change_percent(None, 6000.0) is None and change_percent(base, None) is None


def test_base_survives_restart(tmp_path):
    path = tmp_path / "gunluk_baz.json"
    assert load_base(path) is None
    save_base(path, DailyBase(date(2026, 12, 4), 6000.5))
    assert load_base(path) == DailyBase(date(2026, 12, 4), 6000.5)
    path.write_text("bozuk", encoding="utf-8")
    assert load_base(path) is None


def test_display_payload_has_daily_change(client):
    payload = client.get("/api/display").json()
    data = payload.get("data", payload)
    assert "daily_change" in data


from tests.test_api import client  # noqa: E402,F401  (ortak fixture)
