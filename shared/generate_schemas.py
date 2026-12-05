"""Generate the shared contracts from the backend's Pydantic models.

Run from the backend folder:  python ../shared/generate_schemas.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
SHARED = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND))

os.environ.setdefault("DATABASE_URL", f"sqlite:///{(BACKEND / 'var' / 'schema.db').as_posix()}")
os.environ.setdefault("SECRET_KEY", "schema-generator-key-0123456789-abcdefghij")

from app.main import create_app  # noqa: E402
from app.schemas import (  # noqa: E402
    CatalogPayloadIn,
    ChallengeRules,
    SubmissionPayloadIn,
)

app = create_app()

(SHARED / "schemas").mkdir(parents=True, exist_ok=True)
(SHARED / "schemas" / "openapi.json").write_text(
    json.dumps(app.openapi(), indent=2), encoding="utf-8"
)

for name, model in (
    ("challenge_rules.schema.json", ChallengeRules),
    ("submission_payload.schema.json", SubmissionPayloadIn),
    ("catalog.schema.json", CatalogPayloadIn),
):
    (SHARED / "schemas" / name).write_text(
        json.dumps(model.model_json_schema(), indent=2), encoding="utf-8"
    )

print("wrote contracts to", SHARED / "schemas")
