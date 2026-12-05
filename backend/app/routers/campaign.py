"""Public / player campaign reads.

The backend decides what is active; the response always carries
``server_time`` so the mod can run a countdown without trusting the PC clock.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import get_db, get_settings, optional_principal
from ..models import Attempt, Challenge, Submission
from ..schemas import CampaignOut, ChallengeOut, PublicHistoryOut
from ..security import Principal
from ..serializers import attempt_out, challenge_out
from ..services import campaign as campaign_service
from ..services.storage import resolve_within
from ..timeutil import iso, utcnow

router = APIRouter(prefix="/campaign", tags=["campaign"])


@router.get("/current", response_model=CampaignOut)
def current(
    principal: Principal | None = Depends(optional_principal),
    db: Session = Depends(get_db),
) -> CampaignOut:
    campaign_service.ensure_campaign_state(db)
    active = campaign_service.active_challenge(db)
    upcoming = campaign_service.next_challenge(db)

    attempts: list[Attempt] = []
    participation = "none"
    if principal is not None and principal.kind == "player" and active is not None:
        attempts = list(
            db.scalars(
                select(Attempt)
                .where(Attempt.player_id == principal.id, Attempt.challenge_id == active.id)
                .order_by(Attempt.ordinal)
            )
        )
        participation = campaign_service.participation_state(db, principal.id, active.id)

    return CampaignOut(
        server_time=iso(utcnow()),
        active=challenge_out(active) if active else None,
        # Players only see when the next one starts; the title stays hidden.
        next=None,
        next_starts_at=iso(upcoming.starts_at) if upcoming else None,
        attempts=[attempt_out(a) for a in attempts],
        participation=participation,
    )


@router.get("/history", response_model=PublicHistoryOut)
def history(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PublicHistoryOut:
    campaign_service.ensure_campaign_state(db)
    rows = list(
        db.scalars(
            select(Challenge)
            .where(Challenge.status == "completed")
            .order_by(Challenge.starts_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )
    return PublicHistoryOut(items=[challenge_out(row) for row in rows])


@router.get("/{challenge_id}", response_model=ChallengeOut)
def challenge(challenge_id: str, db: Session = Depends(get_db)) -> ChallengeOut:
    campaign_service.ensure_campaign_state(db)
    row = db.get(Challenge, challenge_id)
    if row is None or row.status not in {"active", "completed"}:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "challenge not available")
    return challenge_out(row)


@router.get("/{challenge_id}/image")
def image(
    challenge_id: str,
    db: Session = Depends(get_db),
    settings=Depends(get_settings),
):
    row = db.get(Challenge, challenge_id)
    if row is None or not row.image_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no image")
    path = resolve_within(settings.image_dir, row.image_path)
    if path is None or not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "image missing")
    return FileResponse(path)


@router.get("/{challenge_id}/submissions/me")
def my_submissions(
    challenge_id: str,
    principal: Principal = Depends(optional_principal),
    db: Session = Depends(get_db),
) -> list[dict]:
    if principal is None or principal.kind != "player":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "player token required")
    rows = list(
        db.scalars(
            select(Submission)
            .where(Submission.challenge_id == challenge_id, Submission.player_id == principal.id)
            .order_by(Submission.submitted_at.desc())
        )
    )
    return [
        {
            "id": row.id,
            "status": row.status,
            "submitted_at": iso(row.submitted_at),
            "reviewed_at": iso(row.reviewed_at),
            "review_comment": row.review_comment,
        }
        for row in rows
    ]
