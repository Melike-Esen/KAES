"""Çalışma saatleri: normal gün, kapalı gün, bayram aralığı, özel saatli gün, gece yarısını geçen saat."""

from datetime import date, datetime

import pytest

from backend.app.schedule import TZ, closing_time, is_open, next_opening
from backend.app.schemas import DayHours, Settings, SpecialDay

# Pzt-Cmt 09:30-19:30, Pazar kapalı
WEEK = tuple([DayHours(start="09:30", end="19:30")] * 6 + [DayHours(open=False)])
BAYRAM = SpecialDay(start=date(2027, 3, 30), end=date(2027, 4, 1), note="Ramazan Bayramı", closed=True)
YILBASI = SpecialDay(start=date(2026, 12, 31), yearly=True, note="Yılbaşı", closed=False,
                     open_time="09:30", close_time="15:00")
SETTINGS = Settings(working_hours=WEEK, special_days=(BAYRAM, YILBASI))


def at(y, mo, d, h, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=TZ)


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (at(2026, 11, 25, 12), True),    # Çarşamba öğlen: açık
        (at(2026, 11, 25, 9, 29), False),  # açılıştan 1 dk önce
        (at(2026, 11, 25, 9, 30), True),   # tam açılış
        (at(2026, 11, 25, 19, 30), False),  # tam kapanış
        (at(2026, 11, 29, 12), False),   # Pazar: kapalı gün
    ],
)
def test_normal_and_closed_days(moment, expected):
    assert is_open(moment, SETTINGS) is expected


def test_holiday_range_closed_every_day():
    for day in (30, 31):
        assert not is_open(at(2027, 3, day, 12), SETTINGS)
    assert not is_open(at(2027, 4, 1, 12), SETTINGS)
    assert is_open(at(2027, 4, 2, 12), SETTINGS)  # bayramdan sonraki gün (Cuma) açık


def test_special_hours_day_and_yearly_repeat():
    assert is_open(at(2026, 12, 31, 14, 59), SETTINGS)
    assert not is_open(at(2026, 12, 31, 15, 0), SETTINGS)     # normalde 19:30'a kadar açık olurdu
    assert not is_open(at(2027, 12, 31, 16, 0), SETTINGS)     # "her yıl": ertesi yıl da geçerli
    assert closing_time(at(2026, 12, 31, 10), SETTINGS) == at(2026, 12, 31, 15)


def test_hours_past_midnight():
    gece = Settings(working_hours=tuple([DayHours(start="18:00", end="02:00")] * 7))
    assert is_open(at(2026, 11, 25, 23, 30), gece)
    assert is_open(at(2026, 11, 26, 1, 59), gece)    # önceki günün çalışması gece yarısını geçiyor
    assert not is_open(at(2026, 11, 26, 2, 0), gece)
    assert not is_open(at(2026, 11, 26, 12), gece)


def test_always_open_default():
    assert is_open(at(2026, 11, 29, 3), Settings())   # varsayılan: her gün 24 saat açık
    assert next_opening(at(2026, 11, 29, 3), Settings()) is None


def test_next_opening():
    assert next_opening(at(2026, 11, 25, 20), SETTINGS) == at(2026, 11, 26, 9, 30)    # yarın sabah
    assert next_opening(at(2026, 11, 28, 20), SETTINGS) == at(2026, 11, 30, 9, 30)    # Cmt akşamı → Pazartesi
    assert next_opening(at(2027, 3, 29, 20), SETTINGS) == at(2027, 4, 2, 9, 30)       # bayramı atlar
    assert next_opening(at(2026, 11, 25, 12), SETTINGS) is None                       # şu an açık


def test_naive_time_is_treated_as_istanbul():
    assert is_open(datetime(2026, 11, 25, 12), SETTINGS)


def test_invalid_special_range_rejected():
    with pytest.raises(ValueError):
        SpecialDay(start=date(2027, 4, 1), end=date(2027, 3, 30))
