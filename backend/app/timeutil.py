"""UTC helpers and the weekly campaign calendar.

The campaign is defined in America/New_York: a week starts Monday 00:00 local
time and ends the following Monday 00:00 local time.  Because the week is
computed in local time and converted to UTC *after* the edge is known, the
EST/EDT transitions are handled by tzdata (a DST week has 167 or 169 hours).
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
UTC = timezone.utc


def utcnow() -> datetime:
    """Naive UTC, the storage format used by every table."""
    return datetime.now(UTC).replace(tzinfo=None, microsecond=0)


def ensure_naive_utc(value: datetime) -> datetime:
    if value.tzinfo is not None:
        value = value.astimezone(UTC).replace(tzinfo=None)
    return value.replace(microsecond=0)


def as_utc(value: datetime) -> datetime:
    return ensure_naive_utc(value).replace(tzinfo=UTC)


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return as_utc(value).isoformat().replace("+00:00", "Z")


def ny_now(now: datetime | None = None) -> datetime:
    return as_utc(now or utcnow()).astimezone(NY)


def week_start_for(local_date: date) -> datetime:
    """Monday 00:00 New York for the week containing ``local_date``."""
    monday = local_date - timedelta(days=local_date.weekday())
    naive = datetime.combine(monday, time(0, 0))
    return naive.replace(tzinfo=NY)


def week_bounds_for(local_date: date) -> tuple[datetime, datetime]:
    """Aware NY datetimes for [start, end) of the week containing the date."""
    start = week_start_for(local_date)
    end = (start + timedelta(days=7)).replace(tzinfo=NY)
    return start, end


def week_window_utc(local_date: date) -> tuple[datetime, datetime]:
    """Naive UTC instants for the weekly window."""
    start, end = week_bounds_for(local_date)
    return (
        start.astimezone(UTC).replace(tzinfo=None),
        end.astimezone(UTC).replace(tzinfo=None),
    )


def is_monday(local_date: date) -> bool:
    return local_date.weekday() == 0


def snap_to_week_start(local_date: date) -> date:
    return local_date - timedelta(days=local_date.weekday())


def current_week_start_local(now: datetime | None = None) -> date:
    return snap_to_week_start(ny_now(now).date())


def next_week_start_local(now: datetime | None = None) -> date:
    return current_week_start_local(now) + timedelta(days=7)


def local_iso(value: datetime) -> str:
    return as_utc(value).astimezone(NY).isoformat()


def human_window(start: datetime, end: datetime) -> str:
    a = as_utc(start).astimezone(NY)
    b = as_utc(end).astimezone(NY)
    return f"{a:%a %d %b %Y %H:%M %Z} -> {b:%a %d %b %Y %H:%M %Z}"
