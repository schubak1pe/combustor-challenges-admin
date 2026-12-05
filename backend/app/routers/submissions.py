"""Player submission pipeline (upload, storage, duplicate protection)."""

from __future__ import annotations

import json
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..deps import get_db, get_settings, require_player
from ..models import Attempt, Challenge, Player, Submission
from ..schemas import SubmissionOut, SubmissionPayloadIn
from ..security import Principal
from ..serializers import submission_out
from ..services import audit
from ..services import campaign as campaign_service
from ..services.settings_service import get_bool, get_int
from ..services.storage import save_image
from ..timeutil import iso, utcnow

router = APIRouter(prefix="/submissions", tags=["submissions"])


def _open_attempt(db: Session, player_id: int, challenge_id: str) -> Attempt | None:
    return db.scalar(
        select(Attempt)
        .where(
            Attempt.player_id == player_id,
            Attempt.challenge_id == challenge_id,
            Attempt.status == "open",
        )
        .order_by(Attempt.ordinal.desc())
        .limit(1)
    )


def _create_attempt(db: Session, player_id: int, challenge_id: str) -> Attempt:
    total = db.scalar(
        select(func.count()).select_from(Attempt).where(
            Attempt.player_id == player_id, Attempt.challenge_id == challenge_id
        )
    ) or 0
    blocking = db.scalar(
        select(func.count()).select_from(Attempt).where(
            Attempt.player_id == player_id,
            Attempt.challenge_id == challenge_id,
            Attempt.status.in_(["submitted", "approved"]),
        )
    ) or 0
    if blocking:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "a submission for this challenge is already pending or approved",
        )

    if not get_bool(db, "allow_new_attempt_after_reject"):
        rejected = db.scalar(
            select(func.count()).select_from(Attempt).where(
                Attempt.player_id == player_id,
                Attempt.challenge_id == challenge_id,
                Attempt.status == "rejected",
            )
        ) or 0
        if rejected:
            raise HTTPException(status.HTTP_409_CONFLICT, "a rejected attempt cannot be retried")

    limit = max(1, get_int(db, "open_attempts_per_challenge"))
    open_count = db.scalar(
        select(func.count()).select_from(Attempt).where(
            Attempt.player_id == player_id,
            Attempt.challenge_id == challenge_id,
            Attempt.status == "open",
        )
    ) or 0
    if open_count >= limit:
        raise HTTPException(status.HTTP_409_CONFLICT, "open attempt limit reached")

    attempt = Attempt(
        challenge_id=challenge_id,
        player_id=player_id,
        ordinal=int(total) + 1,
        status="open",
        opened_at=utcnow(),
    )
    db.add(attempt)
    db.flush()
    return attempt


@router.post("", response_model=SubmissionOut, status_code=status.HTTP_201_CREATED)
async def submit(
    payload: str = Form(...),
    screenshot: UploadFile | None = File(default=None),
    principal: Principal = Depends(require_player),
    db: Session = Depends(get_db),
    settings=Depends(get_settings),
) -> SubmissionOut:
    if len(payload.encode("utf-8")) > settings.max_payload_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "payload too large")

    try:
        body = SubmissionPayloadIn.model_validate_json(payload)
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, json.loads(exc.json())) from exc

    campaign_service.ensure_campaign_state(db)
    now = utcnow()

    challenge = db.scalar(
        select(Challenge).where(Challenge.id == body.challenge_id).with_for_update()
    )
    if challenge is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "challenge not found")
    if challenge.status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "challenge is not active")
    if challenge.ends_at is None or now >= challenge.ends_at:
        raise HTTPException(status.HTTP_409_CONFLICT, "challenge has ended")

    player = db.get(Player, principal.id)
    if player is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "unknown player")

    attempt = _open_attempt(db, player.id, challenge.id)
    if attempt is None:
        attempt = _create_attempt(db, player.id, challenge.id)

    existing = db.scalar(select(Submission).where(Submission.attempt_id == attempt.id))
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "this attempt was already submitted")

    if get_bool(db, "require_screenshot") and screenshot is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "screenshot is required")

    screenshot_path: str | None = None
    digest = ""
    if screenshot is not None:
        data = await screenshot.read(settings.max_screenshot_bytes + 1)
        try:
            screenshot_path, digest = save_image(
                settings.screenshot_dir,
                data,
                limit=settings.max_screenshot_bytes,
                prefix=f"sub_{challenge.id}_{player.id}",
            )
        except ValueError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc

    submission = Submission(
        challenge_id=challenge.id,
        player_id=player.id,
        attempt_id=attempt.id,
        status="pending_review",
        screenshot_path=screenshot_path,
        screenshot_sha256=digest,
        payload=body.model_dump(),
        report=body.report.model_dump(),
        metrics=body.metrics,
        engine=body.engine.model_dump(),
        mod_version=body.mod_version[:40],
        game_version=body.game_version[:80],
        game_hash=body.game_hash[:80],
        submitted_at=now,
    )
    attempt.status = "submitted"
    attempt.closed_at = now
    # One submission per player per challenge at a time.
    others = list(
        db.scalars(
            select(Attempt).where(
                Attempt.player_id == player.id,
                Attempt.challenge_id == challenge.id,
                Attempt.status == "open",
                Attempt.id != attempt.id,
            )
        )
    )
    for other in others:
        other.status = "closed"
        other.closed_at = now
    db.add(submission)

    player.last_seen_at = now
    audit.record(
        db,
        principal,
        "submission.received",
        target_type="submission",
        target_id=submission.id,
        detail={"challenge_id": challenge.id, "violations": len(body.report.violations)},
        actor_name=player.display_name or f"player-{player.id}",
    )
    db.commit()
    db.refresh(submission)
    return submission_out(submission)


@router.get("/mine", response_model=list[dict])
def mine(
    principal: Principal = Depends(require_player),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = list(
        db.scalars(
            select(Submission)
            .where(Submission.player_id == principal.id)
            .order_by(Submission.submitted_at.desc())
            .limit(100)
        )
    )
    return [
        {
            "id": row.id,
            "challenge_id": row.challenge_id,
            "challenge_title": row.challenge.title if row.challenge else "",
            "status": row.status,
            "submitted_at": iso(row.submitted_at),
            "reviewed_at": iso(row.reviewed_at),
            "review_comment": row.review_comment,
        }
        for row in rows
    ]
