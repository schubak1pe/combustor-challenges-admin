"""Administrator account management (owner-only writes)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..deps import get_db, require_admin
from ..models import Admin
from ..schemas import AdminCreateIn, AdminOut, AdminPatchIn
from ..security import ROLES, Principal, hash_password
from ..services import audit
from ..timeutil import iso, utcnow

router = APIRouter(prefix="/admin/admins", tags=["admin:accounts"])


class AdminPasswordResetIn(BaseModel):
    new_password: str = Field(min_length=8, max_length=200)


def _out(admin: Admin) -> AdminOut:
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


def _owners(db: Session) -> int:
    return int(
        db.scalar(
            select(func.count()).select_from(Admin).where(Admin.role == "owner", Admin.active.is_(True))
        )
        or 0
    )


@router.get("", response_model=list[AdminOut])
def list_admins(
    _: Principal = Depends(require_admin("admins:read")),
    db: Session = Depends(get_db),
) -> list[AdminOut]:
    return [_out(admin) for admin in db.scalars(select(Admin).order_by(Admin.username))]


@router.post("", response_model=AdminOut, status_code=status.HTTP_201_CREATED)
def create_admin(
    body: AdminCreateIn,
    principal: Principal = Depends(require_admin("admins:write")),
    db: Session = Depends(get_db),
) -> AdminOut:
    if body.role not in ROLES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"unknown role: {body.role}")
    if db.scalar(select(Admin).where(Admin.username == body.username)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "username already exists")
    admin = Admin(
        username=body.username,
        display_name=body.display_name or body.username,
        email=body.email,
        password_hash=hash_password(body.password),
        role=body.role,
        active=True,
        created_at=utcnow(),
    )
    db.add(admin)
    audit.record(db, principal, "admin.created", target_type="admin", target_id=admin.username,
                 detail={"role": body.role})
    db.commit()
    db.refresh(admin)
    return _out(admin)


@router.patch("/{admin_id}", response_model=AdminOut)
def patch_admin(
    admin_id: int,
    body: AdminPatchIn,
    principal: Principal = Depends(require_admin("admins:write")),
    db: Session = Depends(get_db),
) -> AdminOut:
    admin = db.get(Admin, admin_id)
    if admin is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "admin not found")
    data = body.model_dump(exclude_unset=True)

    if data.get("role") and data["role"] not in ROLES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "unknown role")
    if admin.role == "owner" and data.get("role") and data["role"] != "owner" and _owners(db) <= 1:
        raise HTTPException(status.HTTP_409_CONFLICT, "cannot demote the last owner")
    if admin.id == principal.id and data.get("active") is False:
        raise HTTPException(status.HTTP_409_CONFLICT, "you cannot deactivate your own account")

    changed_role = data.get("role") is not None and data["role"] != admin.role
    disabled = data.get("active") is False
    for key, value in data.items():
        setattr(admin, key, value)
    if changed_role or disabled:
        admin.token_version += 1  # permissions take effect immediately

    audit.record(db, principal, "admin.updated", target_type="admin", target_id=str(admin.id),
                 detail={"fields": sorted(data)})
    db.commit()
    db.refresh(admin)
    return _out(admin)


@router.post("/{admin_id}/password", response_model=AdminOut)
def reset_password(
    admin_id: int,
    body: AdminPasswordResetIn,
    principal: Principal = Depends(require_admin("admins:write")),
    db: Session = Depends(get_db),
) -> AdminOut:
    admin = db.get(Admin, admin_id)
    if admin is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "admin not found")
    admin.password_hash = hash_password(body.new_password)
    admin.token_version += 1
    audit.record(db, principal, "admin.password_reset", target_type="admin", target_id=str(admin.id))
    db.commit()
    db.refresh(admin)
    return _out(admin)
