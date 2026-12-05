"""Passwords, tokens and the role/permission matrix."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt

ROLES: dict[str, set[str]] = {
    "owner": {"*"},
    "admin": {
        "dashboard:read",
        "challenges:read",
        "challenges:write",
        "challenges:publish",
        "submissions:read",
        "submissions:review",
        "admins:read",
        "settings:read",
        "settings:write",
        "catalog:read",
        "catalog:write",
        "audit:read",
    },
    "reviewer": {
        "dashboard:read",
        "challenges:read",
        "submissions:read",
        "submissions:review",
        "catalog:read",
        "settings:read",
    },
    "viewer": {
        "dashboard:read",
        "challenges:read",
        "submissions:read",
        "catalog:read",
        "settings:read",
    },
}

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
KEY_LEN = 64


def hash_password(password: str) -> str:
    if not password or len(password) < 8:
        raise ValueError("password must have at least 8 characters")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=KEY_LEN,
    )
    return "scrypt${}${}${}${}${}".format(
        SCRYPT_N,
        SCRYPT_R,
        SCRYPT_P,
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(digest).decode("ascii"),
    )


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, n, r, p, salt_b64, digest_b64 = encoded.split("$")
        if scheme != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(expected),
        )
        return hmac.compare_digest(digest, expected)
    except (ValueError, TypeError):
        return False


@dataclass(frozen=True)
class Principal:
    kind: str              # "admin" | "player"
    id: int
    role: str
    name: str
    token_version: int

    @property
    def is_admin(self) -> bool:
        return self.kind == "admin"

    def can(self, permission: str) -> bool:
        if self.kind != "admin":
            return False
        granted = ROLES.get(self.role, set())
        return "*" in granted or permission in granted


def create_token(
    *,
    secret: str,
    kind: str,
    subject_id: int,
    role: str,
    token_version: int,
    expires_delta: timedelta,
    extra: dict[str, Any] | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": f"{kind}:{subject_id}",
        "typ": kind,
        "role": role,
        "ver": token_version,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
        "jti": secrets.token_hex(8),
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, secret, algorithm="HS256")


def decode_token(secret: str, token: str) -> dict[str, Any]:
    return jwt.decode(
        token,
        secret,
        algorithms=["HS256"],
        options={"require": ["exp", "sub", "iat"]},
    )


def admin_expiry(minutes: int) -> timedelta:
    return timedelta(minutes=minutes)


def player_expiry(days: int) -> timedelta:
    return timedelta(days=days)
