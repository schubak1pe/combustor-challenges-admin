"""Formatting helpers shared by the pages."""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        text = value.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except ValueError:
        return None


def local(value: str | None, fmt: str = "%a %d %b %H:%M") -> str:
    parsed = parse_iso(value)
    if parsed is None:
        return "—"
    return parsed.astimezone().strftime(fmt)


def ny(value: str | None, fmt: str = "%Y-%m-%d %H:%M %Z") -> str:
    parsed = parse_iso(value)
    if parsed is None:
        return "—"
    return parsed.astimezone(NY).strftime(fmt)


def utc(value: str | None, fmt: str = "%Y-%m-%d %H:%M UTC") -> str:
    parsed = parse_iso(value)
    if parsed is None:
        return "—"
    return parsed.astimezone(timezone.utc).strftime(fmt)


def countdown(seconds: float | None) -> str:
    if seconds is None or seconds < 0:
        return "—"
    total = int(seconds)
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hours:02d}h {minutes:02d}m"
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def num(value, digits: int = 3) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    if number != number or number in (float("inf"), float("-inf")):
        return "—"
    if abs(number) >= 1000:
        return f"{number:,.0f}"
    return f"{number:,.{digits}f}".rstrip("0").rstrip(".") if number % 1 else f"{number:,.0f}"


def title_case(value: str | None) -> str:
    return (value or "").replace("_", " ").title()
