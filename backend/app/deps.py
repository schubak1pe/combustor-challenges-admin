"""FastAPI dependencies: database session, authentication, permissions."""

from __future__ import annotations

from collections.abc import Iterator

import jwt
from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from .config import Settings
from .models import Admin, Player
from .security import Principal, decode_token


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_db(request: Request) -> Iterator[Session]:
    factory = request.app.state.session_factory
    db = factory()
    try:
        yield db
    finally:
        db.close()


def _principal_from_token(db: Session, secret: str, token: str) -> Principal:
    try:
        claims = decode_token(secret, token)
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "token expired") from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token") from exc

    kind = claims.get("typ")
    sub = str(claims.get("sub", ""))
    try:
        subject_id = int(sub.split(":", 1)[1])
    except (IndexError, ValueError) as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid subject") from exc

    if kind == "admin":
        admin = db.get(Admin, subject_id)
        if admin is None or not admin.active:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "admin disabled")
        if admin.token_version != claims.get("ver"):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "token revoked")
        return Principal("admin", admin.id, admin.role, admin.display_name or admin.username, admin.token_version)

    if kind == "player":
        player = db.get(Player, subject_id)
        if player is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "unknown player")
        if player.token_version != claims.get("ver"):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "token revoked")
        return Principal("player", player.id, "player", player.display_name, player.token_version)

    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token type")


def optional_principal(
    request: Request,
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None),
) -> Principal | None:
    if not authorization:
        return None
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "expected bearer token")
    token = authorization.split(" ", 1)[1].strip()
    return _principal_from_token(db, request.app.state.settings.resolve_secret(), token)


def require_principal(principal: Principal | None = Depends(optional_principal)) -> Principal:
    if principal is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "authentication required")
    return principal


def require_player(principal: Principal = Depends(require_principal)) -> Principal:
    if principal.kind != "player":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "player token required")
    return principal


def require_admin(permission: str):
    def dependency(principal: Principal = Depends(require_principal)) -> Principal:
        if principal.kind != "admin":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "administrator token required")
        if not principal.can(permission):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"missing permission: {permission}")
        return principal

    return dependency


def require_admin_any(*permissions: str):
    def dependency(principal: Principal = Depends(require_principal)) -> Principal:
        if principal.kind != "admin":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "administrator token required")
        if not any(principal.can(item) for item in permissions):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "missing permission")
        return principal

    return dependency
