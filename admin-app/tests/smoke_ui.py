"""Offscreen smoke test: builds every page without a real backend."""

from __future__ import annotations

import os
import sys
import time
from datetime import datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE not in sys.path:
    sys.path.insert(0, BASE)

from PySide6.QtWidgets import QApplication  # noqa: E402

from app.context import AppContext  # noqa: E402
from services.api import ApiError  # noqa: E402
from ui.login import LoginWindow  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402
from ui.theme import apply_theme  # noqa: E402


class FakeApi:
    base_url = "http://127.0.0.1:8000"

    def dashboard(self):
        now = datetime.now(timezone.utc)
        return {
            "server_time": now.isoformat().replace("+00:00", "Z"),
            "counts": {
                "players": 12, "pending": 3, "approved": 4, "rejected": 1,
                "open_attempts": 2, "scheduled": 1,
            },
            "active": {
                "id": "demo",
                "title": "Week 12 — Thrust under pressure",
                "difficulty": "hard",
                "status": "active",
                "starts_at": (now - timedelta(days=2)).isoformat().replace("+00:00", "Z"),
                "ends_at": (now + timedelta(days=5)).isoformat().replace("+00:00", "Z"),
                "starts_at_local": "Mon",
                "ends_at_local": "Mon",
                "rules": {"allowed_tools": ["Generator", "Valve"], "forbidden_gases": ["Riftfire"]},
            },
            "next": {
                "id": "next",
                "title": "Week 13 — Cold start",
                "difficulty": "expert",
                "starts_at": (now + timedelta(days=5)).isoformat().replace("+00:00", "Z"),
            },
            "recent_submissions": [
                {
                    "id": "s1", "player_name": "ada", "challenge_title": "Week 12",
                    "status": "pending_review", "submitted_at": now.isoformat().replace("+00:00", "Z"),
                    "violations": 2,
                }
            ],
            "recent_activity": [
                {"created_at": now.isoformat().replace("+00:00", "Z"),
                 "actor_name": "owner", "action": "challenge.published"},
            ],
        }

    def challenges(self, state=None):
        return []

    def submissions(self, **kwargs):
        return []

    def participants(self, challenge_id):
        return []

    def settings(self):
        return {
            "open_attempts_per_challenge": 1,
            "allow_new_attempt_after_reject": True,
            "require_screenshot": True,
            "max_screenshot_bytes": 8 * 1024 * 1024,
        }

    def admins(self):
        return [
            {"id": 1, "username": "owner", "display_name": "Owner", "role": "owner",
             "active": True, "last_login_at": None},
        ]

    def catalog_latest(self):
        raise ApiError(404, "no catalog")

    def catalog_versions(self):
        return []


def pump(app: QApplication, seconds: float = 1.0) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.processEvents()
        time.sleep(0.02)


def main() -> int:
    app = QApplication(sys.argv)
    apply_theme(app)

    login = LoginWindow()
    login.show()
    pump(app, 0.2)
    assert login.button.isEnabled()

    ctx = AppContext(FakeApi(), {"id": 1, "username": "owner", "display_name": "Owner", "role": "owner"})
    window = MainWindow(ctx)
    window.show()
    pump(app, 1.0)

    assert window.stack.count() >= 8, window.stack.count()
    for key in window.pages:
        window._navigate(key)
        pump(app, 0.3)

    # Creator logic with a synthetic catalog (no network).
    ctx.catalog = {
        "tools": [{"name": "Generator"}, {"name": "Valve"}, {"name": "BlackHole"}],
        "components": [{"name": "Generator"}, {"name": "Valve"}, {"name": "BlackHole"}],
        "materials": [{"name": "Steel"}, {"name": "Uranium"}],
        "gases": [{"name": "Fuel"}, {"name": "Riftfire"}],
        "metrics": [{"name": "Thrust"}, {"name": "Efficiency"}],
    }
    ctx.catalog_version = {"id": 1, "game_version": "1.0"}
    creator = window.pages["creator"]
    creator._rebuild_catalog()
    creator.title_edit.setText("Week 12 test")
    creator.matrix.tools.set_values(["Generator", "Valve"], ["BlackHole"])
    creator.matrix.materials.set_values(["Steel"], ["Uranium"])
    creator.matrix.gases.set_values(["Fuel"], ["Riftfire"])
    creator.limits["max_injectors"].set_value(4)
    payload = creator._payload()
    assert payload is not None
    assert payload["rules"]["forbidden_tools"] == ["BlackHole"]
    assert payload["rules"]["limits"]["max_injectors"] == 4
    assert payload["starts_on"]

    window._navigate("dashboard")
    pump(app, 0.6)
    window.grab().save(os.path.join(BASE, "tests", "smoke-dashboard.png"))
    window.close()
    login.close()
    print("UI SMOKE OK ·", window.stack.count(), "pages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
