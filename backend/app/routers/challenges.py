"""Administrator challenge CRUD, scheduling and queue operations."""

from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..deps import get_db, get_settings, require_admin
from ..models import Admin, Attempt, Challenge, Player, Submission
from ..schemas import (
    ChallengeAdminOut,
    ChallengeDraftIn,
    ChallengePatchIn,
    ChallengeOut,
)
from ..serializers import challenge_admin_out, challenge_out
from ..services import audit
from ..services.campaign import window_for_date
from ..services.storage import save_image
from ..timeutil import iso, utcnow
from ..security import Principal

router = APIRouter(prefix="/admin/challenges", tags=["admin:challenges"])

EDITABLE = {"draft", "scheduled"}
FINAL = {"completed", "cancelled"}


def _get(db: Session, challenge_id: str) -> Challenge:
    challenge = db.get(Challenge, challenge_id)
    if challenge is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "challenge not found")
    return challenge


def _stats(db: Session, challenge_id: str) -> dict[str, int]:
    attempts = db.scalar(select(func.count()).select_from(Attempt).where(Attempt.challenge_id == challenge_id)) or 0
    players = db.scalar(
        select(func.count(func.distinct(Attempt.player_id))).where(Attempt.challenge_id == challenge_id)
    ) or 0
    submissions = db.scalar(
        select(func.count()).select_from(Submission).where(Submission.challenge_id == challenge_id)
    ) or 0
    pending = db.scalar(
        select(func.count()).select_from(Submission).where(
            Submission.challenge_id == challenge_id, Submission.status == "pending_review"
        )
    ) or 0
    approved = db.scalar(
        select(func.count()).select_from(Submission).where(
            Submission.challenge_id == challenge_id, Submission.status == "approved"
        )
    ) or 0
    rejected = db.scalar(
        select(func.count()).select_from(Submission).where(
            Submission.challenge_id == challenge_id, Submission.status == "rejected"
        )
    ) or 0
    return {
        "attempts": attempts,
        "participants": players,
        "submissions": submissions,
        "pending": pending,
        "approved": approved,
        "rejected": rejected,
    }


def _assert_window_free(db: Session, starts_at: datetime, ends_at: datetime, *, exclude: str | None) -> None:
    statement = select(Challenge).where(
        Challenge.status.in_(["scheduled", "active"]),
        Challenge.starts_at.is_not(None),
        Challenge.ends_at.is_not(None),
        Challenge.starts_at < ends_at,
        Challenge.ends_at > starts_at,
    )
    if exclude:
        statement = statement.where(Challenge.id != exclude)
    conflict = db.scalar(statement.limit(1))
    if conflict is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"that week is already used by '{conflict.title}' ({conflict.status})",
        )


def _next_queue_position(db: Session) -> int:
    current = db.scalar(select(func.max(Challenge.queue_position)))
    return int(current or 0) + 1


def _apply_dates(challenge: Challenge, starts_on: date | None) -> None:
    if starts_on is None:
        challenge.starts_at = None
        challenge.ends_at = None
        return
    start, end = window_for_date(starts_on)
    challenge.starts_at = start
    challenge.ends_at = end


@router.get("", response_model=list[ChallengeAdminOut])
def list_challenges(
    state: str | None = Query(default=None),
    _: Principal = Depends(require_admin("challenges:read")),
    db: Session = Depends(get_db),
) -> list[ChallengeAdminOut]:
    statement = select(Challenge).order_by(Challenge.queue_position, Challenge.starts_at)
    if state:
        statement = statement.where(Challenge.status == state)
    rows = list(db.scalars(statement))
    admins = {a.id: a for a in db.scalars(select(Admin))}
    return [
        challenge_admin_out(row, created_by=admins.get(row.created_by_id), stats=_stats(db, row.id))
        for row in rows
    ]


@router.post("", response_model=ChallengeAdminOut, status_code=status.HTTP_201_CREATED)
def create_challenge(
    body: ChallengeDraftIn,
    principal: Principal = Depends(require_admin("challenges:write")),
    db: Session = Depends(get_db),
) -> ChallengeAdminOut:
    challenge = Challenge(
        title=body.title.strip(),
        description=body.description,
        instructions=body.instructions,
        difficulty=body.difficulty,
        rules=body.rules.model_dump(),
        objectives=[item.model_dump() for item in body.objectives],
        status="draft",
        queue_position=_next_queue_position(db),
        created_by_id=principal.id,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    if body.starts_on is not None:
        _apply_dates(challenge, body.starts_on)
        _assert_window_free(db, challenge.starts_at, challenge.ends_at, exclude=None)
    db.add(challenge)
    audit.record(db, principal, "challenge.created", target_type="challenge", target_id=challenge.id,
                 detail={"title": challenge.title})
    db.commit()
    db.refresh(challenge)
    return challenge_admin_out(challenge, created_by=db.get(Admin, principal.id), stats=_stats(db, challenge.id))


@router.get("/{challenge_id}", response_model=ChallengeAdminOut)
def get_challenge(
    challenge_id: str,
    _: Principal = Depends(require_admin("challenges:read")),
    db: Session = Depends(get_db),
) -> ChallengeAdminOut:
    challenge = _get(db, challenge_id)
    admins = {a.id: a for a in db.scalars(select(Admin))}
    return challenge_admin_out(challenge, created_by=admins.get(challenge.created_by_id), stats=_stats(db, challenge.id))


@router.patch("/{challenge_id}", response_model=ChallengeAdminOut)
def update_challenge(
    challenge_id: str,
    body: ChallengePatchIn,
    principal: Principal = Depends(require_admin("challenges:write")),
    db: Session = Depends(get_db),
) -> ChallengeAdminOut:
    challenge = _get(db, challenge_id)
    if challenge.status not in EDITABLE:
        raise HTTPException(status.HTTP_409_CONFLICT, "only drafts and scheduled challenges can be edited")

    data = body.model_dump(exclude_unset=True)
    if "starts_on" in data:
        _apply_dates(challenge, data.pop("starts_on"))
        if challenge.starts_at and challenge.ends_at:
            _assert_window_free(db, challenge.starts_at, challenge.ends_at, exclude=challenge.id)
    if "rules" in data and data["rules"] is not None:
        challenge.rules = body.rules.model_dump()
        data.pop("rules")
    if "objectives" in data and data["objectives"] is not None:
        challenge.objectives = [item.model_dump() for item in body.objectives]
        data.pop("objectives")
    for key, value in data.items():
        setattr(challenge, key, value)
    challenge.updated_at = utcnow()

    audit.record(db, principal, "challenge.updated", target_type="challenge", target_id=challenge.id,
                 detail={"fields": sorted(data)})
    db.commit()
    db.refresh(challenge)
    return challenge_admin_out(challenge, created_by=db.get(Admin, challenge.created_by_id), stats=_stats(db, challenge.id))


@router.post("/{challenge_id}/publish", response_model=ChallengeAdminOut)
def publish_challenge(
    challenge_id: str,
    principal: Principal = Depends(require_admin("challenges:publish")),
    db: Session = Depends(get_db),
) -> ChallengeAdminOut:
    challenge = _get(db, challenge_id)
    if challenge.status not in EDITABLE:
        raise HTTPException(status.HTTP_409_CONFLICT, "challenge cannot be published from its current state")
    if challenge.starts_at is None or challenge.ends_at is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "set a start week before publishing")
    _assert_window_free(db, challenge.starts_at, challenge.ends_at, exclude=challenge.id)

    challenge.status = "scheduled"
    challenge.published_at = utcnow()
    challenge.updated_at = utcnow()
    audit.record(db, principal, "challenge.published", target_type="challenge", target_id=challenge.id,
                 detail={"starts_at": iso(challenge.starts_at), "ends_at": iso(challenge.ends_at)})
    db.commit()
    db.refresh(challenge)
    return challenge_admin_out(challenge, created_by=db.get(Admin, challenge.created_by_id), stats=_stats(db, challenge.id))


@router.post("/{challenge_id}/cancel", response_model=ChallengeAdminOut)
def cancel_challenge(
    challenge_id: str,
    principal: Principal = Depends(require_admin("challenges:publish")),
    db: Session = Depends(get_db),
) -> ChallengeAdminOut:
    challenge = _get(db, challenge_id)
    if challenge.status in FINAL:
        raise HTTPException(status.HTTP_409_CONFLICT, "challenge already finished")
    if challenge.status == "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "active challenges cannot be cancelled; wait for the week to end")
    challenge.status = "cancelled"
    challenge.cancelled_at = utcnow()
    challenge.updated_at = utcnow()
    audit.record(db, principal, "challenge.cancelled", target_type="challenge", target_id=challenge.id)
    db.commit()
    db.refresh(challenge)
    return challenge_admin_out(challenge, created_by=db.get(Admin, challenge.created_by_id), stats=_stats(db, challenge.id))


@router.delete("/{challenge_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_challenge(
    challenge_id: str,
    principal: Principal = Depends(require_admin("challenges:write")),
    db: Session = Depends(get_db),
) -> None:
    challenge = _get(db, challenge_id)
    if challenge.status not in {"draft", "cancelled"}:
        raise HTTPException(status.HTTP_409_CONFLICT, "only drafts and cancelled challenges can be deleted")
    has_history = db.scalar(select(func.count()).select_from(Attempt).where(Attempt.challenge_id == challenge.id))
    if has_history:
        raise HTTPException(status.HTTP_409_CONFLICT, "challenge has participation history; cancel it instead")
    audit.record(db, principal, "challenge.deleted", target_type="challenge", target_id=challenge.id,
                 detail={"title": challenge.title})
    db.delete(challenge)
    db.commit()


@router.post("/{challenge_id}/reorder", response_model=list[ChallengeAdminOut])
def reorder(
    challenge_id: str,
    position: int = Query(ge=1, le=999),
    principal: Principal = Depends(require_admin("challenges:write")),
    db: Session = Depends(get_db),
) -> list[ChallengeAdminOut]:
    challenge = _get(db, challenge_id)
    if challenge.status in FINAL or challenge.status == "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "only future challenges can be reordered")

    future = list(
        db.scalars(
            select(Challenge)
            .where(Challenge.status.in_(["draft", "scheduled"]))
            .order_by(Challenge.queue_position, Challenge.starts_at)
        )
    )
    if challenge not in future:
        raise HTTPException(status.HTTP_409_CONFLICT, "challenge is not in the future queue")
    future.remove(challenge)
    index = min(max(position - 1, 0), len(future))
    future.insert(index, challenge)
    for offset, item in enumerate(future, start=1):
        item.queue_position = offset
        item.updated_at = utcnow()

    audit.record(db, principal, "challenge.reordered", target_type="challenge", target_id=challenge.id,
                 detail={"position": index + 1})
    db.commit()
    return list_challenges(None, principal, db)


@router.post("/{challenge_id}/image", response_model=ChallengeAdminOut)
async def upload_image(
    challenge_id: str,
    file: UploadFile = File(...),
    principal: Principal = Depends(require_admin("challenges:write")),
    db: Session = Depends(get_db),
    settings=Depends(get_settings),
) -> ChallengeAdminOut:
    challenge = _get(db, challenge_id)
    data = await file.read(settings.max_image_bytes + 1)
    try:
        path, _digest = save_image(settings.image_dir, data, limit=settings.max_image_bytes,
                                   prefix=f"challenge_{challenge.id}")
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    challenge.image_path = path
    challenge.updated_at = utcnow()
    audit.record(db, principal, "challenge.image", target_type="challenge", target_id=challenge.id)
    db.commit()
    db.refresh(challenge)
    return challenge_admin_out(challenge, created_by=db.get(Admin, challenge.created_by_id), stats=_stats(db, challenge.id))


@router.get("/{challenge_id}/participants", response_model=list[dict])
def participants(
    challenge_id: str,
    _: Principal = Depends(require_admin("challenges:read")),
    db: Session = Depends(get_db),
) -> list[dict]:
    _get(db, challenge_id)
    attempts = list(db.scalars(select(Attempt).where(Attempt.challenge_id == challenge_id).order_by(Attempt.opened_at)))
    players = {p.id: p for p in db.scalars(select(Player))}
    submissions = {s.attempt_id: s for s in db.scalars(select(Submission).where(Submission.challenge_id == challenge_id))}
    by_player: dict[int, dict] = {}
    for attempt in attempts:
        entry = by_player.setdefault(
            attempt.player_id,
            {
                "player_id": attempt.player_id,
                "player_name": (players.get(attempt.player_id).display_name if players.get(attempt.player_id) else ""),
                "attempts": 0,
                "status": "none",
                "submission_id": None,
                "submitted_at": None,
            },
        )
        entry["attempts"] += 1
        entry["status"] = attempt.status
        submission = submissions.get(attempt.id)
        if submission is not None:
            entry["submission_id"] = submission.id
            entry["submitted_at"] = iso(submission.submitted_at)
            entry["status"] = submission.status
    return sorted(by_player.values(), key=lambda item: item["player_name"] or "")
