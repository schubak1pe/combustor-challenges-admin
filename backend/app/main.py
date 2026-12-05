"""Application factory and HTTP wiring."""

from __future__ import annotations

import logging
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .config import Settings, load_settings
from .database import build_session_factory, create_db_engine, init_db
from .models import Admin, CampaignLock
from .routers import (
    admins,
    admin_submissions,
    auth,
    campaign,
    catalog,
    challenges,
    dashboard,
    players,
    submissions,
)
from .security import hash_password
from .timeutil import iso, utcnow

log = logging.getLogger("combustor")


def _seed(db: Session, settings: Settings) -> None:
    if db.get(CampaignLock, 1) is None:
        db.add(CampaignLock(id=1, version=0))

    has_admin = db.scalar(select(Admin.id).limit(1))
    if not has_admin:
        password = settings.seed_admin_password
        generated = False
        if not password:
            password = secrets.token_urlsafe(12)
            generated = True
        db.add(
            Admin(
                username=settings.seed_admin_username,
                display_name="Owner",
                email=settings.seed_admin_email,
                password_hash=hash_password(password),
                role="owner",
                active=True,
            )
        )
        db.flush()
        if generated:
            target = settings.storage_dir / "INITIAL_ADMIN.txt"
            target.write_text(
                "Combustor Challenges - initial administrator\n"
                f"username: {settings.seed_admin_username}\n"
                f"password: {password}\n"
                "Change it after the first login.\n",
                encoding="utf-8",
            )
            log.warning("created initial admin; credentials written to %s", target)
    db.commit()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    engine = create_db_engine(settings)
    session_factory = build_session_factory(engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_db(engine)
        with session_factory() as session:
            _seed(session, settings)
        app.state.settings = settings
        app.state.engine = engine
        app.state.session_factory = session_factory
        app.state.secret = settings.resolve_secret()
        yield
        engine.dispose()

    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description=(
            "Backend for the Combustor Challenges weekly campaign. "
            "Administrator application and player mod consume this API."
        ),
        lifespan=lifespan,
        docs_url="/docs",
        openapi_url="/openapi.json",
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.middleware("http")
    async def hardening(request: Request, call_next):
        if settings.enforce_https:
            proto = request.headers.get("x-forwarded-proto", request.url.scheme)
            if proto != "https":
                url = request.url.replace(scheme="https")
                return RedirectResponse(str(url), status_code=307)
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if request.url.path.startswith(settings.api_prefix + "/campaign"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    prefix = settings.api_prefix
    app.include_router(auth.router, prefix=prefix)
    app.include_router(players.router, prefix=prefix)
    app.include_router(campaign.router, prefix=prefix)
    app.include_router(submissions.router, prefix=prefix)
    app.include_router(catalog.router, prefix=prefix)
    app.include_router(challenges.router, prefix=prefix)
    app.include_router(admin_submissions.router, prefix=prefix)
    app.include_router(admins.router, prefix=prefix)
    app.include_router(dashboard.router, prefix=prefix)

    @app.get(f"{prefix}/health", tags=["system"])
    def health(request: Request):
        try:
            with request.app.state.session_factory() as db:
                db.execute(text("SELECT 1"))
            db_ok = True
        except Exception:  # pragma: no cover - health probe
            db_ok = False
        return {
            "ok": db_ok,
            "server_time": iso(utcnow()),
            "version": "1.0.0",
        }

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/docs")

    return app


app = create_app()
