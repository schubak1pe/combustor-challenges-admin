"""Administrator review of player submissions."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import get_db, get_settings, require_admin
from ..models import Attempt, Submission
from ..schemas import ReviewIn, ReviewOut, SubmissionListItem, SubmissionOut
from ..security import Principal
from ..serializers import submission_list_item, submission_out
from ..services import audit
from ..services import campaign as campaign_service
from ..services.storage import resolve_within
from ..timeutil import iso, utcnow

router = APIRouter(prefix="/admin/submissions", tags=["admin:submissions"])


def _parse_since(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid 'since' timestamp")
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed


def _get(db: Session, submission_id: str) -> Submission:
    submission = db.get(Submission, submission_id)
    if submission is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "submission not found")
    return submission


@router.get("", response_model=list[SubmissionListItem])
def list_submissions(
    state: str | None = Query(default=None),
    challenge_id: str | None = Query(default=None),
    since: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require_admin("submissions:read")),
    db: Session = Depends(get_db),
) -> list[SubmissionListItem]:
    statement = select(Submission).order_by(Submission.submitted_at.desc())
    if state:
        statement = statement.where(Submission.status == state)
    if challenge_id:
        statement = statement.where(Submission.challenge_id == challenge_id)
    since_dt = _parse_since(since)
    if since_dt is not None:
        statement = statement.where(Submission.submitted_at > since_dt)
    rows = list(db.scalars(statement.offset(offset).limit(limit)))
    items: list[SubmissionListItem] = []
    for row in rows:
        violations = len((row.report or {}).get("violations", []))
        items.append(submission_list_item(row, violations=violations))
    return items


@router.get("/{submission_id}", response_model=SubmissionOut)
def get_submission(
    submission_id: str,
    _: Principal = Depends(require_admin("submissions:read")),
    db: Session = Depends(get_db),
) -> SubmissionOut:
    return submission_out(_get(db, submission_id))


@router.get("/{submission_id}/screenshot")
def screenshot(
    submission_id: str,
    _: Principal = Depends(require_admin("submissions:read")),
    db: Session = Depends(get_db),
    settings=Depends(get_settings),
):
    submission = _get(db, submission_id)
    path = resolve_within(settings.screenshot_dir, submission.screenshot_path)
    if path is None or not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "screenshot missing")
    return FileResponse(path)


@router.post("/{submission_id}/review", response_model=ReviewOut)
def review(
    submission_id: str,
    body: ReviewIn,
    principal: Principal = Depends(require_admin("submissions:review")),
    db: Session = Depends(get_db),
) -> ReviewOut:
    submission = _get(db, submission_id)
    if submission.status != "pending_review":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"submission already reviewed ({submission.status})",
        )

    now = utcnow()
    submission.status = body.decision
    submission.review_comment = body.comment.strip()
    submission.reviewed_at = now
    submission.reviewed_by_id = principal.id

    attempt = db.get(Attempt, submission.attempt_id)
    if attempt is not None:
        attempt.status = body.decision
        attempt.closed_at = now
        if body.decision == "approved":
            others = list(
                db.scalars(
                    select(Attempt).where(
                        Attempt.player_id == submission.player_id,
                        Attempt.challenge_id == submission.challenge_id,
                        Attempt.status == "open",
                        Attempt.id != attempt.id,
                    )
                )
            )
            for other in others:
                other.status = "closed"
                other.closed_at = now

    audit.record(
        db,
        principal,
        f"submission.{body.decision}",
        target_type="submission",
        target_id=submission.id,
        detail={"challenge_id": submission.challenge_id, "comment": submission.review_comment[:400]},
    )
    db.commit()

    participation = campaign_service.participation_state(db, submission.player_id, submission.challenge_id)
    return ReviewOut(
        id=submission.id,
        status=submission.status,
        reviewed_at=iso(submission.reviewed_at),
        reviewed_by=principal.name,
        comment=submission.review_comment,
        participation=participation,
    )
