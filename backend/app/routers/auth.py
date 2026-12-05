"""Administrator authentication."""

from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import get_db, get_settings, require_principal
from ..models import Admin
from ..schemas import AdminOut, LoginIn, PasswordChangeIn, TokenOut
from ..security import (
    Principal,
    admin_expiry,
    create_token,
    hash_password,
    verify_password,
)
from ..timeutil import iso, utcnow
from ..services import audit

router = APIRouter(prefix="/auth", tags=["auth"])

_attempts: dict[str, deque[float]] = defaultdict(deque)
WINDOW = 60.0
MAX_ATTEMPTS = 10


def _check_throttle(ip: str) -> None:
    now = time.monotonic()
    bucket = _attempts[ip]
    while bucket and now - bucket[0] > WINDOW:
        bucket.popleft()
    if len(bucket) >= MAX_ATTEMPTS:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "too many login attempts")


def _record_failure(ip: str) -> None:
    _attempts[ip].append(time.monotonic())


def _clear(ip: str) -> None:
    _attempts.pop(ip, None)


@router.post("/login", response_model=TokenOut)
def login(
    body: LoginIn,
    request: Request,
    db: Session = Depends(get_db),
    settings=Depends(get_settings),
) -> TokenOut:
    client = request.client.host if request.client else "unknown"
    _check_throttle(client)

    admin = db.scalar(select(Admin).where(Admin.username == body.username.strip()))
    if admin is None or not admin.active or not verify_password(body.password, admin.password_hash):
        # Same message for unknown user and wrong password.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid credentials")

    admin.last_login_at = utcnow()
    audit.record(db, Principal("admin", admin.id, admin.role, admin.display_name, admin.token_version),
                 "auth.login", target_type="admin", target_id=str(admin.id))
    db.commit()

    token = create_token(
        secret=settings.resolve_secret(),
        kind="admin",
        subject_id=admin.id,
        role=admin.role,
        token_version=admin.token_version,
        expires_delta=admin_expiry(settings.admin_token_minutes),
    )
    return TokenOut(
        token=token,
        expires_in=settings.admin_token_minutes * 60,
        role=admin.role,
        display_name=admin.display_name or admin.username,
        server_time=iso(utcnow()),
    )


@router.get("/me", response_model=AdminOut)
def me(principal: Principal = Depends(require_principal), db: Session = Depends(get_db)) -> AdminOut:
    if principal.kind != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "administrator token required")
    admin = db.get(Admin, principal.id)
    if admin is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "admin not found")
    return AdminOut(
        id=admin.id,
        username=admin.username,
        display_name=admin.display_name,
        email=admin.email,
        role=admin.role,
        active=admin.active,
        created_at=iso(admin.created_at),
        last_login_at=iso(admin.last_login_at),
    )


@router.post("/password", response_model=dict)
def change_password(
    body: PasswordChangeIn,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
) -> dict:
    if principal.kind != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "administrator token required")
    admin = db.get(Admin, principal.id)
    if admin is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "admin not found")
    if not verify_password(body.current_password, admin.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "current password is wrong")
    admin.password_hash = hash_password(body.new_password)
    admin.token_version += 1  # revoke every other session
    audit.record(db, principal, "auth.password_changed", target_type="admin", target_id=str(admin.id))
    db.commit()
    return {"ok": True}
