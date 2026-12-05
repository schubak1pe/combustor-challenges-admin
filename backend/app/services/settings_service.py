"""Typed, database-backed runtime settings.

Keeping these in the database (instead of a config file) means every
administrator sees the same attempt limits, as required by the spec.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from ..models import Setting
from ..schemas import SettingsIn, SettingsOut

DEFAULTS: dict[str, Any] = {
    "open_attempts_per_challenge": 1,
    "allow_new_attempt_after_reject": True,
    "require_screenshot": True,
}


def get_value(db: Session, key: str, default: Any = None) -> Any:
    row = db.get(Setting, key)
    if row is None:
        return DEFAULTS.get(key, default)
    return row.value


def get_int(db: Session, key: str) -> int:
    try:
        return int(get_value(db, key))
    except (TypeError, ValueError):
        return int(DEFAULTS[key])


def get_bool(db: Session, key: str) -> bool:
    return bool(get_value(db, key))


def get_settings(db: Session, *, max_screenshot_bytes: int) -> SettingsOut:
    return SettingsOut(
        open_attempts_per_challenge=get_int(db, "open_attempts_per_challenge"),
        allow_new_attempt_after_reject=get_bool(db, "allow_new_attempt_after_reject"),
        require_screenshot=get_bool(db, "require_screenshot"),
        max_screenshot_bytes=max_screenshot_bytes,
    )


def update_settings(db: Session, body: SettingsIn) -> None:
    data = body.model_dump(exclude_none=True)
    for key, value in data.items():
        row = db.get(Setting, key)
        if row is None:
            db.add(Setting(key=key, value=value))
        else:
            row.value = value
    db.commit()
