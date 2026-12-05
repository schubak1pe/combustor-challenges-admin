"""End-to-end smoke test against a real uvicorn process.

Run from the repository root:

    python deployment/smoke_e2e.py

It starts a temporary backend on port 8099 with its own SQLite database,
walks the complete workflow (admin -> challenge -> player -> submission ->
review) and exits non-zero on any mismatch.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
PORT = 8099
BASE = f"http://127.0.0.1:{PORT}"
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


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


def check(label: str, condition: bool, detail: str = "") -> None:
    print(("PASS  " if condition else "FAIL  ") + label + ("  " + detail if detail else ""))
    if not condition:
        raise SystemExit(1)


def main() -> int:
    temp = Path(tempfile.mkdtemp(prefix="combustor-e2e-"))
    env = os.environ.copy()
    env.update(
        {
            "DATABASE_URL": os.environ.get(
                "E2E_DATABASE_URL", f"sqlite:///{(temp / 'e2e.db').as_posix()}"
            ),
            "STORAGE_DIR": str(temp / "var"),
            "SEED_ADMIN_USERNAME": "owner",
            "SEED_ADMIN_PASSWORD": "owner-password",
            "SECRET_KEY": "e2e-secret-key-0123456789-abcdefghijklmnop",
        }
    )
    log = open(temp / "uvicorn.log", "w", encoding="utf-8")
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(PORT),
            "--log-level",
            "warning",
        ],
        cwd=str(BACKEND),
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    try:
        wait_for(f"{BASE}/api/v1/health")
        print("backend ready")

        login = requests.post(
            f"{BASE}/api/v1/auth/login",
            json={"username": "owner", "password": "owner-password"},
            timeout=10,
        )
        check("admin login", login.status_code == 200, login.text)
        admin = login.json()["token"]
        ah = {"Authorization": f"Bearer {admin}"}

        catalog = {
            "game_version": "1.0",
            "game_hash": "e2e",
            "tools": [
                {"id": "tool.generator", "name": "Generator", "category": "tools", "type": "tool", "index": 1},
                {"id": "tool.valve", "name": "Valve", "category": "tools", "type": "tool", "index": 6},
            ],
            "materials": [
                {"id": "material.steel", "name": "Steel", "category": "walls", "type": "material", "index": 1},
            ],
            "gases": [
                {"id": "gas.fuel", "name": "Fuel", "category": "gases", "type": "species", "index": 1},
            ],
            "components": [
                {"id": "component.generator", "name": "Generator", "category": "components", "type": "part"},
            ],
            "metrics": [{"id": "metric.thrust", "name": "Thrust", "type": "metric"}],
        }
        uploaded = requests.post(f"{BASE}/api/v1/catalog", json=catalog, headers=ah, timeout=10)
        check("catalog upload", uploaded.status_code == 200 and uploaded.json()["created"], uploaded.text)

        today = datetime.now().date()
        monday = today - timedelta(days=today.weekday())
        challenge = {
            "title": "E2E — thrust under pressure",
            "description": "Build something that survives the week.",
            "instructions": "Use the allowed parts and submit before Monday.",
            "difficulty": "hard",
            "starts_on": monday.isoformat(),
            "rules": {
                "allowed_tools": ["Generator", "Valve"],
                "forbidden_tools": ["BlackHole"],
                "allowed_materials": ["Steel"],
                "forbidden_materials": [],
                "allowed_gases": ["Fuel"],
                "forbidden_gases": [],
                "required_components": [{"kind": "Generator", "min_count": 1, "max_count": 4}],
                "limits": {"max_injectors": 3, "max_injector_rate": 120},
            },
            "objectives": [{"id": "obj-1", "title": "Reach 300 N", "metric": "Thrust", "target": 300}],
        }
        created = requests.post(f"{BASE}/api/v1/admin/challenges", json=challenge, headers=ah, timeout=10)
        check("challenge create", created.status_code == 201, created.text)
        challenge_id = created.json()["id"]

        published = requests.post(
            f"{BASE}/api/v1/admin/challenges/{challenge_id}/publish", headers=ah, timeout=10
        )
        check("challenge publish", published.status_code == 200, published.text)

        current = requests.get(f"{BASE}/api/v1/campaign/current", timeout=10)
        check(
            "current challenge becomes active",
            current.status_code == 200 and (current.json().get("active") or {}).get("id") == challenge_id,
            current.text,
        )

        register = requests.post(
            f"{BASE}/api/v1/players/register",
            json={"install_id": "install-e2e-00012345", "display_name": "E2E Pilot"},
            timeout=10,
        )
        check("player register", register.status_code == 200, register.text)
        player = register.json()["token"]
        ph = {"Authorization": f"Bearer {player}"}

        payload = {
            "challenge_id": challenge_id,
            "mod_version": "1.0.0",
            "game_version": "1.0",
            "game_hash": "e2e",
            "engine": {
                "grid": {"width": 256, "height": 160},
                "components": [{"kind": "Generator", "gas": "Fuel", "x": 12, "y": 20}],
                "counts": {"Generator": 1},
                "wall_cells": {"Steel": 40},
            },
            "metrics": {"Thrust": 412.5, "Efficiency": 0.61},
            "report": {
                "passed": ["tools", "materials", "gases", "limits"],
                "violations": [],
                "objectives": [{"id": "obj-1", "title": "Reach 300 N", "completed": True}],
                "summary": "0 warning(s), 1/1 objectives",
            },
        }
        submitted = requests.post(
            f"{BASE}/api/v1/submissions",
            headers=ph,
            data={"payload": json.dumps(payload)},
            files={"screenshot": ("engine.png", PNG, "image/png")},
            timeout=15,
        )
        check("submission upload", submitted.status_code == 201, submitted.text)
        submission_id = submitted.json()["id"]

        duplicate = requests.post(
            f"{BASE}/api/v1/submissions",
            headers=ph,
            data={"payload": json.dumps(payload)},
            files={"screenshot": ("engine.png", PNG, "image/png")},
            timeout=15,
        )
        check("duplicate submission blocked", duplicate.status_code == 409, duplicate.text)

        listing = requests.get(
            f"{BASE}/api/v1/admin/submissions", params={"state": "pending_review"}, headers=ah, timeout=10
        )
        check("admin sees submission", listing.status_code == 200 and len(listing.json()) == 1, listing.text)
        detail = requests.get(f"{BASE}/api/v1/admin/submissions/{submission_id}", headers=ah, timeout=10)
        check("submission detail", detail.status_code == 200 and detail.json()["metrics"]["Thrust"] == 412.5)
        shot = requests.get(f"{BASE}/api/v1/admin/submissions/{submission_id}/screenshot", headers=ah, timeout=10)
        check("screenshot download", shot.status_code == 200 and shot.content == PNG)

        review = requests.post(
            f"{BASE}/api/v1/admin/submissions/{submission_id}/review",
            headers=ah,
            json={"decision": "approved", "comment": "clean build"},
            timeout=10,
        )
        check("review approve", review.status_code == 200 and review.json()["participation"] == "approved", review.text)

        blocked = requests.post(
            f"{BASE}/api/v1/submissions",
            headers=ph,
            data={"payload": json.dumps(payload)},
            files={"screenshot": ("engine.png", PNG, "image/png")},
            timeout=15,
        )
        check("approved player cannot resubmit", blocked.status_code == 409, blocked.text)

        dashboard = requests.get(f"{BASE}/api/v1/admin/dashboard", headers=ah, timeout=10)
        counts = dashboard.json().get("counts", {})
        check("dashboard counts", counts.get("approved") == 1 and counts.get("pending") == 0, str(counts))

        print("\nEND-TO-END OK — submission", submission_id, "challenge", challenge_id)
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
