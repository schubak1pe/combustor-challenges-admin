"""Live UI test: real backend + real data, exercised through the console.

Starts a temporary uvicorn on port 8097, creates a challenge and a submission,
then drives every page of the PySide6 application and asserts the rendered
state. Run from admin-app:

    python tests/smoke_live.py
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

BASE_DIR = Path(__file__).resolve().parent.parent
ROOT = BASE_DIR.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import requests  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.context import AppContext  # noqa: E402
from services.api import Api  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402
from ui.theme import apply_theme  # noqa: E402

PORT = 8097
BASE = f"http://127.0.0.1:{PORT}"
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def pump(app: QApplication, seconds: float) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.processEvents()
        time.sleep(0.02)


def wait_for(url: str, timeout: float = 30.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if requests.get(url, timeout=1).status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(0.3)
    raise RuntimeError("backend did not start")


def main() -> int:
    temp = Path(tempfile.mkdtemp(prefix="combustor-ui-"))
    env = os.environ.copy()
    env.update(
        {
            "DATABASE_URL": f"sqlite:///{(temp / 'ui.db').as_posix()}",
            "STORAGE_DIR": str(temp / "var"),
            "SEED_ADMIN_USERNAME": "owner",
            "SEED_ADMIN_PASSWORD": "owner-password",
            "SECRET_KEY": "ui-live-secret-0123456789-abcdefghijklmnop",
        }
    )
    log = open(temp / "uvicorn.log", "w", encoding="utf-8")
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
         "--port", str(PORT), "--log-level", "warning"],
        cwd=str(ROOT / "backend"), env=env, stdout=log, stderr=subprocess.STDOUT,
    )
    try:
        wait_for(f"{BASE}/api/v1/health")
        api = Api(BASE)
        token = api.login("owner", "owner-password")
        me = api.me()

        api.upload_catalog({
            "game_version": "1.0",
            "game_hash": "ui",
            "tools": [{"id": "tool.generator", "name": "Generator", "category": "tools", "type": "tool", "index": 1}],
            "materials": [{"id": "material.steel", "name": "Steel", "category": "walls", "type": "material", "index": 1}],
            "gases": [{"id": "gas.fuel", "name": "Fuel", "category": "gases", "type": "species", "index": 1}],
            "components": [{"id": "component.generator", "name": "Generator", "category": "components", "type": "part"}],
            "metrics": [{"id": "metric.thrust", "name": "Thrust", "category": "metrics", "type": "metric"}],
        })

        today = datetime.now().date()
        monday = today - timedelta(days=today.weekday())
        challenge = api.create_challenge({
            "title": "Live UI challenge",
            "description": "Drives the console.",
            "instructions": "Build.",
            "difficulty": "normal",
            "starts_on": monday.isoformat(),
            "rules": {"allowed_tools": ["Generator"], "forbidden_tools": ["BlackHole"]},
            "objectives": [{"id": "obj-1", "title": "Thrust", "metric": "Thrust", "target": 10}],
        })
        api.publish_challenge(challenge["id"])

        register = requests.post(
            f"{BASE}/api/v1/players/register",
            json={"install_id": "install-ui-live-0001", "display_name": "UI Pilot"},
            timeout=10,
        )
        player = register.json()["token"]
        payload = {
            "challenge_id": challenge["id"],
            "mod_version": "1.0.0",
            "game_version": "1.0",
            "engine": {"counts": {"Generator": 1}, "wall_cells": {"Steel": 10}},
            "metrics": {"Thrust": 123.0},
            "report": {
                "passed": ["tools"],
                "violations": [{"rule_id": "gas.forbidden", "severity": "warning", "message": "Forbidden gas: Riftfire"}],
                "objectives": [{"id": "obj-1", "title": "Thrust", "completed": True}],
                "summary": "1 warning(s), 1/1 objectives",
            },
        }
        submitted = requests.post(
            f"{BASE}/api/v1/submissions",
            headers={"Authorization": f"Bearer {player}"},
            data={"payload": json.dumps(payload)},
            files={"screenshot": ("engine.png", PNG, "image/png")},
            timeout=15,
        )
        assert submitted.status_code == 201, submitted.text

        app = QApplication.instance() or QApplication(sys.argv)
        apply_theme(app)
        ctx = AppContext(api, me)
        ctx.fetch_catalog()
        window = MainWindow(ctx)
        window.show()
        pump(app, 2.0)

        window._navigate("dashboard")
        pump(app, 1.5)
        assert window.pages["dashboard"].cards["players"].value.text() == "1"

        window._navigate("submissions")
        pump(app, 2.5)
        page = window.pages["submissions"]
        assert page.table.rowCount() == 1, page.table.rowCount()
        page.table.selectRow(0)
        pump(app, 2.0)
        assert "Live UI challenge" in page.detail_title.text(), page.detail_title.text()
        assert page.shot.pixmap() is not None and not page.shot.pixmap().isNull()

        window._navigate("active")
        pump(app, 1.5)
        assert window.pages["active"]._challenge is not None

        window._navigate("catalog")
        pump(app, 1.5)
        assert len(window.pages["catalog"]._versions) == 1

        window._navigate("creator")
        pump(app, 1.5)
        assert window.pages["creator"]._catalog_ready

        window.grab().save(str(BASE_DIR / "tests" / "smoke-live.png"))
        window.close()
        print("LIVE UI OK · dashboard, submissions, active, catalog, creator")
        return 0
    finally:
        process.terminate()
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
        log.close()


if __name__ == "__main__":
    raise SystemExit(main())
