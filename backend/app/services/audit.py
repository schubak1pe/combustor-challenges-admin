"""Administrative audit trail."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from ..models import AuditLog
from ..security import Principal
from ..timeutil import utcnow


def record(
    db: Session,
    principal: Principal | None,
    action: str,
    *,
    target_type: str = "",
    target_id: str = "",
    detail: dict[str, Any] | None = None,
    actor_name: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        created_at=utcnow(),
        actor_type=principal.kind if principal else "system",
        actor_id=str(principal.id) if principal else "",
        actor_name=actor_name or (principal.name if principal else "system"),
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        detail=detail or {},
    )
    db.add(entry)
    return entry
