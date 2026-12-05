"""Campaign clock and the atomic weekly transition.

``ensure_campaign_state`` is called at the start of every request that reads or
writes campaign data, so the backend never depends on a player's clock and the
transition also happens if the scheduler process was down for a while.
"""

from __future__ import annotations

import logging
from datetime import date, datetime

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import Attempt, CampaignLock, Challenge
from ..timeutil import (
    snap_to_week_start,
    utcnow,
    week_window_utc,
)
from . import audit

log = logging.getLogger("combustor.campaign")


def window_for_date(local_date: date) -> tuple[datetime, datetime]:
    return week_window_utc(snap_to_week_start(local_date))


def ensure_campaign_state(db: Session, now: datetime | None = None) -> bool:
    """Complete expired challenges and activate the due one. Atomic."""
    now = now or utcnow()

    # Fast path: most requests do not need a transition, so they must not take
    # the write lock or commit.
    current = db.scalar(select(Challenge).where(Challenge.status == "active"))
    if current is not None and current.ends_at is not None and current.ends_at > now:
        due = db.scalar(
            select(Challenge.id).where(
                Challenge.status == "scheduled",
                Challenge.starts_at.is_not(None),
                Challenge.starts_at <= now,
                Challenge.ends_at > now,
            ).limit(1)
        )
        missed = db.scalar(
            select(Challenge.id).where(
                Challenge.status == "scheduled",
                Challenge.ends_at.is_not(None),
                Challenge.ends_at <= now,
            ).limit(1)
        )
        if due is None and missed is None:
            return False

    lock = db.get(CampaignLock, 1)
    if lock is None:
        db.add(CampaignLock(id=1, version=0))
        db.flush()
    # This UPDATE takes a row lock (PostgreSQL) or the write lock (SQLite) and
    # serialises concurrent transitions.
    db.execute(
        update(CampaignLock)
        .where(CampaignLock.id == 1)
        .values(version=CampaignLock.version + 1, updated_at=now)
    )

    changed = False

    for challenge in db.scalars(select(Challenge).where(Challenge.status == "active")):
        if challenge.ends_at is None or challenge.ends_at <= now:
            challenge.status = "completed"
            challenge.updated_at = now
            changed = True
            log.info("challenge %s completed at %s", challenge.id, now)

    # A scheduled challenge whose whole window elapsed while the backend was
    # offline must never activate late.
    for challenge in db.scalars(
        select(Challenge).where(
            Challenge.status == "scheduled",
            Challenge.ends_at.is_not(None),
            Challenge.ends_at <= now,
        )
    ):
        challenge.status = "completed"
        challenge.updated_at = now
        changed = True
        log.warning("scheduled challenge %s missed its window; marked completed", challenge.id)

    ended_ids = select(Challenge.id).where(
        Challenge.ends_at.is_not(None), Challenge.ends_at <= now
    )
    result = db.execute(
        update(Attempt)
        .where(Attempt.status == "open", Attempt.challenge_id.in_(ended_ids))
        .values(status="expired", closed_at=now)
    )
    if result.rowcount:
        log.info("expired %s open attempts at %s", result.rowcount, now)

    db.flush()

    active_count = db.scalar(
        select(func.count()).select_from(Challenge).where(Challenge.status == "active")
    )
    if not active_count:
        candidate = db.scalar(
            select(Challenge)
            .where(
                Challenge.status == "scheduled",
                Challenge.starts_at.is_not(None),
                Challenge.starts_at <= now,
                Challenge.ends_at > now,
            )
            .order_by(Challenge.queue_position, Challenge.starts_at)
            .limit(1)
        )
        if candidate is not None:
            candidate.status = "active"
            candidate.updated_at = now
            changed = True
            log.info("challenge %s activated at %s", candidate.id, now)

    try:
        db.commit()
    except IntegrityError:
        # Another request won the race; the unique partial index kept us honest.
        db.rollback()
        log.warning("campaign transition lost a race; state reloaded")
        return False
    return changed


def active_challenge(db: Session) -> Challenge | None:
    return db.scalar(select(Challenge).where(Challenge.status == "active"))


def next_challenge(db: Session, now: datetime | None = None) -> Challenge | None:
    now = now or utcnow()
    return db.scalar(
        select(Challenge)
        .where(Challenge.status == "scheduled", Challenge.starts_at > now)
        .order_by(Challenge.starts_at, Challenge.queue_position)
        .limit(1)
    )


def participation_state(db: Session, player_id: int, challenge_id: str) -> str:
    attempts = list(
        db.scalars(
            select(Attempt)
            .where(Attempt.player_id == player_id, Attempt.challenge_id == challenge_id)
            .order_by(Attempt.ordinal)
        )
    )
    if not attempts:
        return "none"
    statuses = {a.status for a in attempts}
    if "approved" in statuses:
        return "approved"
    if "open" in statuses:
        return "open"
    if "submitted" in statuses:
        return "submitted"
    if "rejected" in statuses:
        return "rejected"
    if "expired" in statuses:
        return "expired"
    return "none"


def challenge_is_open(challenge: Challenge | None, now: datetime | None = None) -> bool:
    now = now or utcnow()
    return bool(
        challenge
        and challenge.status == "active"
        and challenge.starts_at
        and challenge.ends_at
        and challenge.starts_at <= now < challenge.ends_at
    )
