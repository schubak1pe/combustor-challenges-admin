from __future__ import annotations

import base64
import os
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.models import Challenge
from app.timeutil import utcnow

PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


@pytest.fixture()
def app(tmp_path):
    database_url = os.environ.get("TEST_DATABASE_URL") or (
        f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    )
    settings = Settings(
        database_url=database_url,
        storage_dir=tmp_path / "var",
        seed_admin_username="owner",
        seed_admin_password="owner-password",
        seed_admin_email="owner@example.test",
        secret_key="test-secret-key-0123456789-abcdefghijklmnop",
    )
    application = create_app(settings)
    # Isolate the schema per test, on SQLite and on PostgreSQL alike.
    from app.models import Base
    Base.metadata.drop_all(application.state.engine)
    with TestClient(application) as client:
        application.state.client = client
        yield application


@pytest.fixture()
def client(app):
    return app.state.client


def login(client: TestClient, username: str = "owner", password: str = "owner-password") -> str:
    response = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["token"]


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def register_player(client: TestClient, install_id: str = "install-abcdef123456", name: str = "Tester") -> str:
    response = client.post(
        "/api/v1/players/register",
        json={"install_id": install_id, "display_name": name},
    )
    assert response.status_code == 200, response.text
    return response.json()["token"]


def active_challenge(app, *, hours_left: float = 24.0, show_id: str = "ch-test-active") -> Challenge:
    """Insert an active challenge directly (bypasses the weekly API validation)."""
    now = utcnow()
    with app.state.session_factory() as db:
        challenge = Challenge(
            id=show_id,
            title="Test challenge",
            description="desc",
            instructions="build",
            difficulty="normal",
            status="active",
            starts_at=now - timedelta(hours=1),
            ends_at=now + timedelta(hours=hours_left),
            queue_position=1,
            rules={
                "allowed_tools": ["Generator", "Valve"],
                "forbidden_tools": ["BlackHole"],
                "allowed_materials": ["Steel"],
                "forbidden_materials": ["Uranium"],
                "allowed_gases": ["Fuel"],
                "forbidden_gases": ["Riftfire"],
                "required_components": [],
                "limits": {},
            },
            objectives=[],
        )
        db.add(challenge)
        db.commit()
        db.refresh(challenge)
        db.expunge(challenge)
        return challenge


def payload_for(challenge_id: str, *, violations: int = 0) -> dict:
    return {
        "challenge_id": challenge_id,
        "mod_version": "1.0.0",
        "game_version": "1.0",
        "game_hash": "abc",
        "engine": {
            "grid": {"width": 256, "height": 160},
            "components": [{"kind": "Generator", "gas": "Fuel", "x": 10, "y": 10}],
            "counts": {"Generator": 1},
            "wall_cells": {"Steel": 12},
        },
        "metrics": {"Thrust": 123.4},
        "report": {
            "passed": ["tools"],
            "violations": [
                {"rule_id": "forbidden_gas", "severity": "warning", "message": "bad gas"}
                for _ in range(violations)
            ],
            "objectives": [],
            "summary": "ok",
        },
    }
