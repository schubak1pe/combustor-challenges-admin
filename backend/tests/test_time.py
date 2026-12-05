from datetime import date

from app.timeutil import iso, week_window_utc


def test_week_starts_monday_midnight_new_york():
    start, end = week_window_utc(date(2026, 3, 4))  # Wednesday
    assert iso(start) == "2026-03-02T05:00:00Z"      # EST (UTC-5)
    assert iso(end) == "2026-03-09T04:00:00Z"        # EDT (UTC-4)
    assert (end - start).total_seconds() / 3600 == 167  # spring-forward week


def test_week_across_fall_back_is_169_hours():
    start, end = week_window_utc(date(2026, 10, 28))
    assert iso(start) == "2026-10-26T04:00:00Z"      # EDT (UTC-4)
    assert iso(end) == "2026-11-02T05:00:00Z"        # EST (UTC-5)
    assert (end - start).total_seconds() / 3600 == 169


def test_regular_week_is_168_hours():
    start, end = week_window_utc(date(2026, 6, 3))
    assert (end - start).total_seconds() / 3600 == 168


def test_any_day_snaps_to_the_same_week():
    a = week_window_utc(date(2026, 12, 7))   # Monday
    b = week_window_utc(date(2026, 12, 13))  # Sunday
    assert a == b
