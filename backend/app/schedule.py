"""Çalışma saatleri: dükkân şu an açık mı, bir sonraki açılış ne zaman?

Kurallar:
- Özel gün (bayram, yılbaşı...) o tarihte haftalık saatlerin önüne geçer: kapalı ya da özel saatli.
- Kapanış açılıştan önce/eşitse çalışma ertesi güne taşar (ör. 18:00-02:00); 00:00-00:00 = 24 saat.
- Bir önceki günün gece yarısını geçen çalışması da hesaba katılır.
Saat dilimi Europe/Istanbul (Windows'ta tz veritabanı yoksa sabit UTC+3; Türkiye'de yaz saati yok).
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Optional, Sequence

from .schemas import DayHours, Settings, SpecialDay


def istanbul_tz() -> tzinfo:
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo("Europe/Istanbul")
    except Exception:  # tzdata yoksa
        return timezone(timedelta(hours=3), "TRT")


TZ = istanbul_tz()
SEARCH_DAYS = 400  # bir sonraki açılış en fazla bu kadar gün ileride aranır


def now_istanbul() -> datetime:
    return datetime.now(TZ)


def _hm(text: str) -> time:
    hour, minute = text.split(":")
    return time(int(hour), int(minute))


def _in_range(day: date, special: SpecialDay) -> bool:
    end = special.end or special.start
    if not special.yearly:
        return special.start <= day <= end
    # Her yıl: ay-gün karşılaştırılır; 30.12-02.01 gibi yıl sonunu aşan aralıklar da olur
    key = (day.month, day.day)
    first, last = (special.start.month, special.start.day), (end.month, end.day)
    if first <= last:
        return first <= key <= last
    return key >= first or key <= last


def special_for(day: date, specials: Sequence[SpecialDay]) -> Optional[SpecialDay]:
    """O güne denk gelen özel gün (listede ilk eşleşen)."""
    return next((s for s in specials if _in_range(day, s)), None)


def hours_for(day: date, settings: Settings) -> Optional[tuple[time, time]]:
    """O günün açılış-kapanış saati; kapalıysa None."""
    special = special_for(day, settings.special_days)
    if special is not None:
        return None if special.closed else (_hm(special.open_time), _hm(special.close_time))
    rule: DayHours = settings.working_hours[day.weekday()]
    return (_hm(rule.start), _hm(rule.end)) if rule.open else None


def interval_for(day: date, settings: Settings) -> Optional[tuple[datetime, datetime]]:
    """O gün başlayan çalışma aralığı (bitiş ertesi güne taşabilir)."""
    hours = hours_for(day, settings)
    if hours is None:
        return None
    start = datetime.combine(day, hours[0], TZ)
    end = datetime.combine(day, hours[1], TZ)
    if end <= start:
        end += timedelta(days=1)
    return start, end


def _local(moment: datetime) -> datetime:
    return moment.replace(tzinfo=TZ) if moment.tzinfo is None else moment.astimezone(TZ)


def is_open(moment: datetime, settings: Settings) -> bool:
    now = _local(moment)
    for day in (now.date() - timedelta(days=1), now.date()):
        span = interval_for(day, settings)
        if span and span[0] <= now < span[1]:
            return True
    return False


def next_opening(moment: datetime, settings: Settings) -> Optional[datetime]:
    """Kapalıyken bir sonraki açılış anı; açıksa veya hiç açılış yoksa None."""
    now = _local(moment)
    if is_open(now, settings):
        return None
    for offset in range(SEARCH_DAYS):
        span = interval_for(now.date() + timedelta(days=offset), settings)
        if span and span[0] > now:
            return span[0]
    return None


def closing_time(moment: datetime, settings: Settings) -> Optional[datetime]:
    """Açıkken bugünkü kapanış anı (panelde göstermek için)."""
    now = _local(moment)
    for day in (now.date() - timedelta(days=1), now.date()):
        span = interval_for(day, settings)
        if span and span[0] <= now < span[1]:
            return span[1]
    return None
