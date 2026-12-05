"""Dashboard, audit trail and runtime settings endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..deps import get_db, get_settings, require_admin
from ..models import Attempt, AuditLog, Challenge, Player, Submission
from ..schemas import AuditEntryOut, DashboardOut, SettingsIn, SettingsOut
from ..security import Principal
from ..serializers import audit_out, challenge_out, submission_list_item
from ..services import audit
from ..services import campaign as campaign_service
from ..services import settings_service
from ..timeutil import iso, utcnow

router = APIRouter(prefix="/admin", tags=["admin:dashboard"])


def _count(db: Session, model, *where) -> int:
    statement = select(func.count()).select_from(model)
    if where:
        statement = statement.where(*where)
    return int(db.scalar(statement) or 0)


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(
    _: Principal = Depends(require_admin("dashboard:read")),
    db: Session = Depends(get_db),
) -> DashboardOut:
    campaign_service.ensure_campaign_state(db)
    active = campaign_service.active_challenge(db)
    upcoming = campaign_service.next_challenge(db)

    counts = {
        "players": _count(db, Player),
        "challenges": _count(db, Challenge),
        "scheduled": _count(db, Challenge, Challenge.status == "scheduled"),
        "completed": _count(db, Challenge, Challenge.status == "completed"),
        "attempts": _count(db, Attempt),
        "open_attempts": _count(db, Attempt, Attempt.status == "open"),
        "submissions": _count(db, Submission),
        "pending": _count(db, Submission, Submission.status == "pending_review"),
        "approved": _count(db, Submission, Submission.status == "approved"),
        "rejected": _count(db, Submission, Submission.status == "rejected"),
    }

    recent = list(
        db.scalars(select(Submission).order_by(Submission.submitted_at.desc()).limit(10))
    )
    recent_items = [
        submission_list_item(row, violations=len((row.report or {}).get("violations", [])))
        for row in recent
    ]

    activity = list(db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(15)))

    return DashboardOut(
        server_time=iso(utcnow()),
        timezone="America/New_York",
        active=challenge_out(active) if active else None,
        next=challenge_out(upcoming) if upcoming else None,
        counts=counts,
        recent_submissions=recent_items,
        recent_activity=[audit_out(row) for row in activity],
    )


@router.get("/audit", response_model=list[AuditEntryOut])
def audit_log(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require_admin("audit:read")),
    db: Session = Depends(get_db),
) -> list[AuditEntryOut]:
    rows = list(
        db.scalars(
            select(AuditLog).order_by(AuditLog.created_at.desc()).offset(offset).limit(limit)
        )
    )
    return [AuditEntryOut(**audit_out(row)) for row in rows]


@router.get("/settings", response_model=SettingsOut)
def read_settings(
    _: Principal = Depends(require_admin("settings:read")),
    db: Session = Depends(get_db),
    settings=Depends(get_settings),
) -> SettingsOut:
    return settings_service.get_settings(db, max_screenshot_bytes=settings.max_screenshot_bytes)


@router.put("/settings", response_model=SettingsOut)
def write_settings(
    body: SettingsIn,
    principal: Principal = Depends(require_admin("settings:write")),
    db: Session = Depends(get_db),
    settings=Depends(get_settings),
) -> SettingsOut:
    settings_service.update_settings(db, body)
    audit.record(db, principal, "settings.updated", target_type="settings",
                 detail=body.model_dump(exclude_none=True))
    db.commit()
    return settings_service.get_settings(db, max_screenshot_bytes=settings.max_screenshot_bytes)
