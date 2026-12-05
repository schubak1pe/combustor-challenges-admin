"""Player registration and profile.

Player identity is device-bound: the mod generates an install id once and
keeps the token.  This is enough to separate players and enforce attempt limits,
but it is *not* an anti-cheat identity; documented in docs/SECURITY.md.
"""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import get_db, get_settings, require_player
from ..models import Player
from ..schemas import PlayerOut, PlayerRegisterIn, TokenOut
from ..security import Principal, create_token, player_expiry
from ..timeutil import iso, utcnow

router = APIRouter(prefix="/players", tags=["players"])

INSTALL_RE = re.compile(r"^[A-Za-z0-9_.:-]{8,80}$")


@router.post("/register", response_model=TokenOut)
def register(
    body: PlayerRegisterIn,
    db: Session = Depends(get_db),
    settings=Depends(get_settings),
) -> TokenOut:
    install_id = body.install_id.strip()
    if not INSTALL_RE.match(install_id):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid install_id")

    player = db.scalar(select(Player).where(Player.install_id == install_id))
    if player is None:
        player = Player(
            install_id=install_id,
            display_name=body.display_name.strip()[:80],
            created_at=utcnow(),
        )
        db.add(player)
    else:
        if body.display_name.strip():
            player.display_name = body.display_name.strip()[:80]
    player.last_seen_at = utcnow()
    db.commit()
    db.refresh(player)

    token = create_token(
        secret=settings.resolve_secret(),
        kind="player",
        subject_id=player.id,
        role="player",
        token_version=player.token_version,
        expires_delta=player_expiry(settings.player_token_days),
    )
    return TokenOut(
        token=token,
        expires_in=settings.player_token_days * 86400,
        role="player",
        display_name=player.display_name,
        server_time=iso(utcnow()),
    )


@router.get("/me", response_model=PlayerOut)
def me(principal: Principal = Depends(require_player), db: Session = Depends(get_db)) -> PlayerOut:
    player = db.get(Player, principal.id)
    if player is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "player not found")
    return PlayerOut(
        id=player.id,
        install_id=player.install_id,
        display_name=player.display_name,
        created_at=iso(player.created_at),
        last_seen_at=iso(player.last_seen_at),
    )
