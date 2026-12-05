"""Automatic game-catalog synchronization.

The mod posts the catalog it exported.  The backend hashes the stable content,
stores a new version only when something actually changed, and computes a
human-readable diff for the administrators.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import get_db, require_admin, require_principal
from ..models import CatalogVersion
from ..schemas import CatalogDiffOut, CatalogPayloadIn, CatalogVersionOut
from ..security import Principal
from ..services import audit, catalog as catalog_service
from ..timeutil import iso, utcnow

router = APIRouter(prefix="/catalog", tags=["catalog"])


def _version_out(row: CatalogVersion) -> CatalogVersionOut:
    return CatalogVersionOut(
        id=row.id,
        game_version=row.game_version,
        game_hash=row.game_hash,
        content_hash=row.content_hash,
        created_at=iso(row.created_at),
        summary=row.summary or {},
    )


@router.post("", response_model=dict)
def upload_catalog(
    body: CatalogPayloadIn,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
) -> dict:
    if len(body.model_dump_json()) > 8 * 1024 * 1024:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "catalog too large")
    total = sum(len(getattr(body, section)) for section in catalog_service.SECTIONS)
    if total > 20000:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "catalog has too many entries")

    digest = catalog_service.content_hash(body)
    existing = db.scalar(select(CatalogVersion).where(CatalogVersion.content_hash == digest))
    if existing is not None:
        return {
            "created": False,
            "id": existing.id,
            "content_hash": digest,
            "summary": existing.summary or {},
            "server_time": iso(utcnow()),
        }

    previous = db.scalar(select(CatalogVersion).order_by(CatalogVersion.id.desc()).limit(1))
    normalized = catalog_service.normalized(body)
    delta = catalog_service.diff(previous.payload if previous else None, normalized)
    summary = catalog_service.summary_for(delta)

    row = CatalogVersion(
        game_version=body.game_version[:80],
        game_hash=body.game_hash[:80],
        content_hash=digest,
        payload=body.model_dump(),
        summary=summary,
        uploaded_by_type=principal.kind,
        uploaded_by_id=str(principal.id),
        created_at=utcnow(),
    )
    db.add(row)
    if principal.kind == "admin":
        audit.record(db, principal, "catalog.uploaded", target_type="catalog", target_id=digest,
                     detail={"game_version": row.game_version})
    db.commit()
    db.refresh(row)
    return {
        "created": True,
        "id": row.id,
        "content_hash": digest,
        "summary": summary,
        "server_time": iso(utcnow()),
    }


@router.get("/latest", response_model=CatalogVersionOut)
def latest(
    _: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
) -> CatalogVersionOut:
    row = db.scalar(select(CatalogVersion).order_by(CatalogVersion.id.desc()).limit(1))
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no catalog uploaded yet")
    return _version_out(row)


@router.get("/versions", response_model=list[CatalogVersionOut])
def versions(
    _: Principal = Depends(require_admin("catalog:read")),
    db: Session = Depends(get_db),
) -> list[CatalogVersionOut]:
    rows = list(db.scalars(select(CatalogVersion).order_by(CatalogVersion.id.desc()).limit(200)))
    return [_version_out(row) for row in rows]


@router.get("/{version_id}", response_model=dict)
def get_version(
    version_id: int,
    _: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
) -> dict:
    row = db.get(CatalogVersion, version_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "catalog version not found")
    return {
        **_version_out(row).model_dump(),
        "payload": row.payload,
    }


@router.get("/{version_id}/diff", response_model=CatalogDiffOut)
def diff(
    version_id: int,
    from_id: int | None = None,
    _: Principal = Depends(require_admin("catalog:read")),
    db: Session = Depends(get_db),
) -> CatalogDiffOut:
    current = db.get(CatalogVersion, version_id)
    if current is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "catalog version not found")
    if from_id is None:
        previous = db.scalar(
            select(CatalogVersion).where(CatalogVersion.id < version_id).order_by(CatalogVersion.id.desc()).limit(1)
        )
    else:
        previous = db.get(CatalogVersion, from_id)
        if previous is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "previous catalog version not found")

    delta = catalog_service.diff(
        previous.payload if previous else None,
        catalog_service.normalized(CatalogPayloadIn.model_validate(current.payload)),
    )
    return CatalogDiffOut(
        from_version=previous.id if previous else None,
        to_version=current.id,
        added=delta["added"],
        removed=delta["removed"],
        changed=delta["changed"],
    )
