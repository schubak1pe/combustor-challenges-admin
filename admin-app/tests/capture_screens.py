"""Capture one screenshot per console page with realistic seeded data.

    cd admin-app
    python tests/capture_screens.py

Starts a temporary backend, creates a catalog, an active week, a completed week,
a scheduled week, drafts, players, submissions and reviews, then renders every
page to docs/screenshots/.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "windows")

BASE_DIR = Path(__file__).resolve().parent.parent
ROOT = BASE_DIR.parent
SHOTS = ROOT / "docs" / "screenshots"
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import requests  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.context import AppContext  # noqa: E402
from services.api import Api  # noqa: E402
from ui.login import LoginWindow  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402
from ui.theme import apply_theme  # noqa: E402

PORT = 8096
BASE = f"http://127.0.0.1:{PORT}"


# --------------------------------------------------------------------------- #
# synthetic engine screenshots
# --------------------------------------------------------------------------- #
def _font(size: int, mono: bool = False) -> ImageFont.ImageFont:
    candidates = [
        r"C:\Windows\Fonts\consola.ttf" if mono else r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default()


def engine_png(thrust: float, pressure: float, seed: int = 0) -> bytes:
    width, height = 960, 540
    image = Image.new("RGB", (width, height), (7, 10, 16))
    draw = ImageDraw.Draw(image, "RGBA")

    for y in range(height):
        shade = int(10 + 12 * (y / height))
        draw.line([(0, y), (width, y)], fill=(shade // 2, shade, shade + 6, 255))

    for x in range(0, width, 32):
        draw.line([(x, 0), (x, height)], fill=(40, 70, 90, 40))
    for y in range(0, height, 32):
        draw.line([(0, y), (width, y)], fill=(40, 70, 90, 40))

    cx, cy = width // 2, 300
    accent = (255, 122, 26)
    cyan = (63, 198, 232)
    glow = (255, 150, 60, 90)

    # chamber + nozzle silhouette
    draw.rounded_rectangle([cx - 220, cy - 90, cx + 60, cy + 90], radius=18,
                           outline=(200, 215, 230, 220), width=3, fill=(18, 26, 38, 220))
    draw.polygon(
        [(cx + 60, cy - 70), (cx + 230, cy - 130), (cx + 230, cy + 130), (cx + 60, cy + 70)],
        outline=(200, 215, 230, 220), fill=(16, 22, 32, 220),
    )
    for ring in range(4):
        radius = 70 + ring * 18
        draw.ellipse([cx - 80 - radius, cy - radius, cx - 80 + radius, cy + radius],
                     outline=(*accent, 120 - ring * 20), width=2)
    draw.ellipse([cx - 150, cy - 60, cx + 20, cy + 60], fill=(*glow,))

    # exhaust plume
    for step in range(6):
        alpha = 150 - step * 22
        spread = 40 + step * 18
        draw.polygon(
            [(cx + 230, cy - spread // 2), (cx + 380 + step * 12, cy - spread),
             (cx + 380 + step * 12, cy + spread), (cx + 230, cy + spread // 2)],
            fill=(255, 140 + step * 8, 40, max(0, alpha)),
        )

    # telemetry text
    draw.text((26, 22), "COMBUSTOR // ENGINE PROBE", font=_font(20, True), fill=(220, 230, 242))
    draw.text((26, 48), "LIVE SIMULATION SNAPSHOT", font=_font(12), fill=(127, 145, 168))
    draw.line([(26, 72), (width - 26, 72)], fill=(60, 90, 110, 160))

    rows = [
        ("THRUST", f"{thrust:0.1f} N", accent),
        ("CHAMBER P", f"{pressure:0.1f}", cyan),
        ("MASS FLOW", f"{12 + seed * 0.8:0.2f} g/s", (220, 230, 242)),
        ("EXIT MACH", f"{1.8 + seed * 0.05:0.2f}", (220, 230, 242)),
    ]
    for index, (label, value, color) in enumerate(rows):
        y = 96 + index * 34
        draw.text((26, y), label, font=_font(11), fill=(127, 145, 168))
        draw.text((26, y + 13), value, font=_font(20, True), fill=color)

    draw.text((width - 300, 22), datetime.now().strftime("UTC %Y-%m-%d %H:%M"), font=_font(11, True),
              fill=(127, 145, 168))
    draw.text((width - 300, height - 34), "CHALLENGE SUBMISSION // EVIDENCE", font=_font(11, True),
              fill=(90, 106, 126))

    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


# --------------------------------------------------------------------------- #
def pump(app: QApplication, seconds: float) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.processEvents()
        time.sleep(0.02)


def wait_http(url: str, timeout: float = 30.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if requests.get(url, timeout=1).status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(0.3)
    raise RuntimeError("backend did not start")


def grab(widget, name: str) -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    path = SHOTS / name
    widget.grab().save(str(path))
    print("captured", path.name)


def payload_for(challenge_id: str, thrust: float, violations: int, bad_gas: bool = False) -> dict:
    components = [
        {"kind": "Generator", "gas": "Fuel", "x": 96, "y": 140,
         "properties": {"rate": 90.0, "temperature": 300.0, "radius": 5.0}},
        {"kind": "Generator", "gas": "Oxidizer", "x": 96, "y": 190,
         "properties": {"rate": 45.0, "temperature": 300.0, "radius": 4.0}},
        {"kind": "Valve", "material": "Steel", "x": 150, "y": 165,
         "properties": {"length": 10, "vertical": True, "open": True}},
        {"kind": "Turbine", "x": 210, "y": 165,
         "properties": {"length": 6, "power": 12.0, "maxSpeed": 900.0}},
    ]
    if bad_gas:
        components.append({"kind": "Generator", "gas": "Riftfire", "x": 60, "y": 80,
                           "properties": {"rate": 20.0, "temperature": 420.0}})
    report = {
        "passed": ["tools", "materials", "limits"] if not bad_gas else ["tools", "materials"],
        "violations": [
            {
                "rule_id": "gas.forbidden",
                "severity": "warning",
                "message": "Forbidden gas: Riftfire",
                "component": {"kind": "Generator", "gas": "Riftfire", "x": 60, "y": 80},
            }
        ] if bad_gas else [],
        "objectives": [
            {"id": "obj-1", "title": "Reach 300 N of thrust", "completed": thrust >= 300,
             "detail": f"{thrust:0.1f} / 300"},
            {"id": "obj-2", "title": "Keep efficiency above 40%", "completed": True,
             "detail": "0.61 / 0.4"},
        ],
        "summary": f"{violations} warning(s), 2/2 objectives",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    return {
        "challenge_id": challenge_id,
        "mod_version": "1.0.0",
        "game_version": "1.0",
        "game_hash": "3f9c2a7d",
        "engine": {
            "grid": {"width": 256, "height": 160, "label": "256x160"},
            "components": components,
            "counts": {"Generator": 3 if bad_gas else 2, "Valve": 1, "Turbine": 1, "Wall": 240},
            "wall_cells": {"Steel": 240},
            "settings": {"timeScale": 1.0, "ambientTemperature": 300.0, "gravity": 0.0},
        },
        "metrics": {
            "Thrust": thrust,
            "ChamberPressure": 384.1,
            "ChamberTemperature": 278.6,
            "MassFlow": 27.96,
            "ExitMach": 2.14,
            "SpecificImpulse": 168.4,
            "Efficiency": 0.61,
            "Roughness": 1.77,
        },
        "report": report,
    }


def main() -> int:
    SHOTS.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix="combustor-shots-"))
    db_path = temp / "shots.db"
    storage = temp / "var"
    env = os.environ.copy()
    env.update({
        "DATABASE_URL": f"sqlite:///{db_path.as_posix()}",
        "STORAGE_DIR": str(storage),
        "SEED_ADMIN_USERNAME": "owner",
        "SEED_ADMIN_PASSWORD": "owner-password",
        "SECRET_KEY": "screens-secret-0123456789-abcdefghijklmnop",
    })
    log = open(temp / "uvicorn.log", "w", encoding="utf-8")
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
         "--port", str(PORT), "--log-level", "warning"],
        cwd=str(ROOT / "backend"), env=env, stdout=log, stderr=subprocess.STDOUT,
    )
    try:
        wait_http(f"{BASE}/api/v1/health")
        api = Api(BASE)
        api.login("owner", "owner-password")
        me = api.me()

        # ---- catalog v1 / v2 ------------------------------------------- #
        def catalog(diff: bool) -> dict:
            return {
                "game_version": "1.0",
                "game_hash": "3f9c2a7d" if not diff else "3f9c2a7e",
                "unity_version": "6000.3.2f1",
                "tools": [
                    {"id": f"tool.{n.lower()}", "name": n, "category": "tools", "type": "tool", "index": i}
                    for i, n in enumerate(["Wall", "Generator", "Gas", "Heat", "Vacuum", "Igniter",
                                           "Valve", "Piston", "Filter", "Turbine", "BlackHole", "OneWay"])
                ],
                "materials": [
                    {"id": f"material.{n.lower()}", "name": n, "category": "walls", "type": "material",
                     "index": i, "properties": {"maxPressure": "900", "maxTemperature": "1600"}}
                    for i, n in enumerate(["Steel", "Ceramic", "Titanium", "Inconel", "Copper", "Carbon",
                                           "Bedrock", "Uranium"])
                ],
                "gases": [
                    {"id": f"gas.{n.lower()}", "name": n, "category": "gases", "type": "species", "index": i,
                     "properties": {"molarMass": "1", "heatCapacity": "1",
                                    "diffusivity": ("0.9" if diff else "0.6") if n == "Fuel" else "0.6"}}
                    for i, n in enumerate(["Air", "Fuel", "Oxidizer", "Exhaust", "Coolant", "Riftfire",
                                           "Pyronite", "Steam"])
                ],
                "components": [
                    {"id": f"component.{n.lower()}", "name": n, "category": "components", "type": "part",
                     "properties": {"rate": "float"} if n == "Generator" else {}}
                    for n in ["Generator", "Valve", "Piston", "Filter", "Turbine", "OneWay", "Igniter", "BlackHole", "Wall"]
                ],
                "metrics": [
                    {"id": f"metric.{n.lower()}", "name": n, "category": "metrics", "type": "metric"}
                    for n in ["Thrust", "ChamberPressure", "ChamberTemperature", "MassFlow",
                              "ExitMach", "ExhaustVelocity", "SpecificImpulse", "Efficiency"]
                ],
                "reactions": [],
            }

        api.upload_catalog(catalog(False))
        api.upload_catalog(catalog(True))

        # ---- completed week first (so it transitions) ------------------- #
        today = datetime.now().date()
        monday = today - timedelta(days=today.weekday())

        def week(offset: int) -> str:
            return (monday + timedelta(days=7 * offset)).isoformat()

        rules = {
            "allowed_tools": ["Wall", "Generator", "Valve", "Piston", "Filter", "Turbine", "OneWay", "Igniter"],
            "forbidden_tools": ["BlackHole"],
            "allowed_materials": ["Steel", "Ceramic", "Titanium", "Inconel"],
            "forbidden_materials": ["Uranium"],
            "allowed_gases": ["Fuel", "Oxidizer", "Air", "Coolant"],
            "forbidden_gases": ["Riftfire"],
            "required_components": [
                {"kind": "Generator", "min_count": 1, "max_count": 4},
                {"kind": "Valve", "min_count": 1, "max_count": None},
            ],
            "limits": {"max_injectors": 4, "max_injector_rate": 120.0,
                       "max_total_injector_rate": 400.0, "max_wall_cells": 6000,
                       "min_thrust": 100.0, "min_efficiency": 0.35},
        }
        objectives = [
            {"id": "obj-1", "title": "Reach 300 N of thrust", "metric": "Thrust", "target": 300.0},
            {"id": "obj-2", "title": "Keep efficiency above 40%", "metric": "Efficiency", "target": 0.4},
        ]

        past = api.create_challenge({
            "title": "Week 11 — First Light", "description": "A gentle introduction.",
            "instructions": "Get the probe above 100 N.",
            "difficulty": "easy", "starts_on": week(-1), "rules": rules, "objectives": objectives,
        })
        api.publish_challenge(past["id"])
        requests.get(f"{BASE}/api/v1/campaign/current", timeout=10)

        active = api.create_challenge({
            "title": "Week 12 — Thrust Under Pressure",
            "description": "Build an engine that produces as much thrust as possible while staying inside the material budget.",
            "instructions": "Use only the allowed parts. Keep every injector at or below 120 mol/s. Press FINISH when ready; warnings never block construction.",
            "difficulty": "hard", "starts_on": week(0), "rules": rules, "objectives": objectives,
        })
        api.publish_challenge(active["id"])
        requests.get(f"{BASE}/api/v1/campaign/current", timeout=10)

        scheduled = api.create_challenge({
            "title": "Week 13 — Cold Start", "description": "Efficiency under cryogenic conditions.",
            "instructions": "Reach orbit with the smallest possible engine.",
            "difficulty": "expert", "starts_on": week(1), "rules": rules, "objectives": objectives,
        })
        api.publish_challenge(scheduled["id"])

        draft = api.create_challenge({
            "title": "Week 14 — Material Limits",
            "description": "No forbidden alloys, no excuses.",
            "instructions": "Stay under the wall budget.",
            "difficulty": "normal", "starts_on": week(2), "rules": rules, "objectives": objectives,
        })

        cancelled = api.create_challenge({
            "title": "Week 15 — Black Hole Draft",
            "description": "Experiment kept for later.",
            "instructions": "Do not publish.",
            "difficulty": "brutal", "starts_on": week(3),
            "rules": {"allowed_tools": ["BlackHole"]}, "objectives": [],
        })
        api.cancel_challenge(cancelled["id"])

        # ---- players and submissions ----------------------------------- #
        players = [
            ("install-shots-ada-0001", "Ada Lovelace"),
            ("install-shots-nik-0002", "Nikolai Tesla"),
            ("install-shots-mara-0003", "Mara Voss"),
        ]
        tokens = {}
        ids = {}
        for install, name in players:
            response = requests.post(f"{BASE}/api/v1/players/register",
                                     json={"install_id": install, "display_name": name}, timeout=10)
            token = response.json()["token"]
            tokens[name] = token
            ids[name] = requests.get(f"{BASE}/api/v1/players/me",
                                     headers={"Authorization": f"Bearer {token}"}, timeout=10).json()["id"]

        submissions = {}
        for index, (install, name) in enumerate(players):
            png = engine_png(330.0 + index * 60, 360.0 + index * 20, index)
            response = requests.post(
                f"{BASE}/api/v1/submissions",
                headers={"Authorization": f"Bearer {tokens[name]}"},
                data={"payload": json.dumps(payload_for(active["id"], 340.5 + index * 55,
                                                        violations=2 if name == "Mara Voss" else 0,
                                                        bad_gas=name == "Mara Voss"))},
                files={"screenshot": (f"{name}.png", png, "image/png")},
                timeout=20,
            )
            assert response.status_code == 201, response.text
            submissions[name] = response.json()["id"]

        api.review(submissions["Nikolai Tesla"], "approved", "Clean build, numbers match the screenshot.")
        api.review(submissions["Mara Voss"], "rejected", "Forbidden gas present; resubmit without Riftfire.")

        # ---- historical submissions (direct DB, week already completed) - #
        import sqlite3
        import uuid

        history_png = engine_png(214.0, 305.0, 4)
        hist_dir = storage / "screenshots"
        hist_dir.mkdir(parents=True, exist_ok=True)
        hist_path = hist_dir / "history_week11.png"
        hist_path.write_bytes(history_png)
        stamp = (datetime.utcnow() - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S.%f")

        connection = sqlite3.connect(db_path)
        try:
            for name, status, thrust in (("Ada Lovelace", "approved", 214.0),
                                         ("Nikolai Tesla", "rejected", 90.0)):
                cursor = connection.execute(
                    "INSERT INTO attempts (challenge_id, player_id, ordinal, status, opened_at, closed_at)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (past["id"], ids[name], 1, "submitted", stamp, stamp),
                )
                attempt_id = cursor.lastrowid
                payload = payload_for(past["id"], thrust, violations=0 if status == "approved" else 1)
                connection.execute(
                    "INSERT INTO submissions (id, challenge_id, player_id, attempt_id, status,"
                    " screenshot_path, screenshot_sha256, payload, report, metrics, engine,"
                    " mod_version, game_version, game_hash, submitted_at, reviewed_by_id,"
                    " reviewed_at, review_comment) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (uuid.uuid4().hex, past["id"], ids[name], attempt_id, status,
                     str(hist_path), "demo",
                     json.dumps(payload), json.dumps(payload["report"]), json.dumps(payload["metrics"]),
                     json.dumps(payload["engine"]), "1.0.0", "1.0", "3f9c2a7d", stamp,
                     me["id"], stamp,
                     "Week 11 archive." if status == "approved" else "Below the objective."),
                )
            connection.commit()
        finally:
            connection.close()

        # ---- admin accounts -------------------------------------------- #
        try:
            api.create_admin({"username": "reviewer", "password": "reviewer-password",
                              "display_name": "R. Chen", "email": "reviewer@example.com",
                              "role": "reviewer"})
        except Exception:
            pass

        # ---- UI --------------------------------------------------------- #
        app = QApplication.instance() or QApplication(sys.argv)
        apply_theme(app)

        login = LoginWindow()
        login.server.setText(BASE)
        login.username.setText("owner")
        login.password.setText("owner-password")
        login.show()
        pump(app, 0.8)
        grab(login, "00-login.png")
        login.hide()

        ctx = AppContext(api, me)
        ctx.fetch_catalog()
        window = MainWindow(ctx)
        window.resize(1366, 768)
        window.show()
        pump(app, 1.5)

        window._navigate("dashboard")
        pump(app, 2.5)
        grab(window, "01-dashboard.png")

        window._edit_challenge(draft)
        pump(app, 2.0)
        grab(window, "02-challenge-creator.png")

        window._navigate("queue")
        pump(app, 1.5)
        grab(window, "03-challenge-queue.png")

        window._navigate("active")
        pump(app, 2.5)
        grab(window, "04-active-challenge.png")

        window._navigate("submissions")
        pump(app, 2.5)
        page = window.pages["submissions"]
        target = 0
        for row, item in enumerate(page._items):
            if item.get("status") == "pending_review":
                target = row
                break
        if page.table.rowCount():
            page.table.selectRow(target)
        pump(app, 3.0)
        grab(window, "05-submissions.png")

        window._navigate("history")
        pump(app, 2.0)
        history = window.pages["history"]
        if history.table.rowCount():
            history.table.selectRow(0)
        pump(app, 2.5)
        grab(window, "06-history.png")

        window._navigate("catalog")
        pump(app, 2.0)
        catalog_page = window.pages["catalog"]
        if catalog_page.table.rowCount():
            catalog_page.table.selectRow(0)
        pump(app, 2.5)
        grab(window, "07-game-catalog.png")

        window._navigate("admins")
        pump(app, 1.5)
        grab(window, "08-administrators.png")

        window._navigate("settings")
        pump(app, 1.5)
        grab(window, "09-settings.png")

        window.close()
        print("done", len(list(SHOTS.glob("*.png"))), "screenshots")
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
