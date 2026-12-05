"""Model -> API serialisation helpers (single place for formatting)."""

from __future__ import annotations

from .models import Admin, Attempt, AuditLog, Challenge, Submission
from .schemas import (
    ChallengeAdminOut,
    ChallengeOut,
    ChallengeRules,
    Objective,
    SubmissionListItem,
    SubmissionOut,
    SubmissionPlayerOut,
    ValidationReportIn,
)
from .timeutil import iso, local_iso


def challenge_out(challenge: Challenge) -> ChallengeOut:
    rules = ChallengeRules.model_validate(challenge.rules or {})
    objectives = [Objective.model_validate(item) for item in (challenge.objectives or [])]
    return ChallengeOut(
        id=challenge.id,
        title=challenge.title,
        description=challenge.description,
        instructions=challenge.instructions,
        difficulty=challenge.difficulty,
        status=challenge.status,
        image_url=f"/api/v1/campaign/{challenge.id}/image" if challenge.image_path else None,
        starts_at=iso(challenge.starts_at),
        ends_at=iso(challenge.ends_at),
        starts_at_local=local_iso(challenge.starts_at) if challenge.starts_at else None,
        ends_at_local=local_iso(challenge.ends_at) if challenge.ends_at else None,
        queue_position=challenge.queue_position,
        rules=rules,
        objectives=objectives,
        created_at=iso(challenge.created_at),
        updated_at=iso(challenge.updated_at),
        published_at=iso(challenge.published_at),
    )


def challenge_admin_out(
    challenge: Challenge,
    *,
    created_by: Admin | None = None,
    stats: dict[str, int] | None = None,
) -> ChallengeAdminOut:
    base = challenge_out(challenge)
    return ChallengeAdminOut(
        **base.model_dump(),
        created_by=created_by.display_name or created_by.username if created_by else "",
        catalog_version_id=challenge.catalog_version_id,
        stats=stats or {},
    )


def submission_out(submission: Submission) -> SubmissionOut:
    report = ValidationReportIn.model_validate(submission.report or {})
    return SubmissionOut(
        id=submission.id,
        challenge_id=submission.challenge_id,
        challenge_title=submission.challenge.title if submission.challenge else "",
        player=SubmissionPlayerOut(
            id=submission.player.id,
            display_name=submission.player.display_name or f"player-{submission.player.id}",
            install_id=submission.player.install_id,
        ),
        attempt_id=submission.attempt_id,
        status=submission.status,
        submitted_at=iso(submission.submitted_at),
        reviewed_at=iso(submission.reviewed_at),
        reviewed_by=(
            (submission.reviewed_by.display_name or submission.reviewed_by.username)
            if submission.reviewed_by
            else None
        ),
        review_comment=submission.review_comment,
        screenshot_url=f"/api/v1/admin/submissions/{submission.id}/screenshot"
        if submission.screenshot_path
        else None,
        mod_version=submission.mod_version,
        game_version=submission.game_version,
        game_hash=submission.game_hash,
        report=report,
        metrics=submission.metrics or {},
        engine=submission.payload.get("engine", {}) if submission.payload else {},
        payload=submission.payload or {},
    )


def submission_list_item(submission: Submission, *, violations: int = 0) -> SubmissionListItem:
    return SubmissionListItem(
        id=submission.id,
        challenge_id=submission.challenge_id,
        challenge_title=submission.challenge.title if submission.challenge else "",
        player_name=submission.player.display_name or f"player-{submission.player.id}",
        player_id=submission.player_id,
        status=submission.status,
        submitted_at=iso(submission.submitted_at),
        reviewed_at=iso(submission.reviewed_at),
        violations=violations,
        screenshot_url=f"/api/v1/admin/submissions/{submission.id}/screenshot"
        if submission.screenshot_path
        else None,
        difficulty=submission.challenge.difficulty if submission.challenge else "",
    )


def attempt_out(attempt: Attempt) -> dict:
    return {
        "id": attempt.id,
        "challenge_id": attempt.challenge_id,
        "status": attempt.status,
        "ordinal": attempt.ordinal,
        "opened_at": iso(attempt.opened_at),
        "closed_at": iso(attempt.closed_at),
        "submission_id": attempt.submission.id if attempt.submission else None,
        "submission_status": attempt.submission.status if attempt.submission else None,
    }


def audit_out(entry: AuditLog) -> dict:
    return {
        "id": entry.id,
        "created_at": iso(entry.created_at),
        "actor_type": entry.actor_type,
        "actor_name": entry.actor_name,
        "action": entry.action,
        "target_type": entry.target_type,
        "target_id": entry.target_id,
        "detail": entry.detail or {},
    }
