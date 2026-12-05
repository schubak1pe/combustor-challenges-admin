"""Validate the shared examples against the backend contracts."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.schemas import (  # noqa: E402
    CatalogPayloadIn,
    ChallengeRules,
    SubmissionPayloadIn,
)

EXAMPLES = Path(__file__).resolve().parent / "examples"


def main() -> int:
    challenge = json.loads((EXAMPLES / "challenge.json").read_text(encoding="utf-8"))
    ChallengeRules.model_validate(challenge["rules"])
    payload = json.loads((EXAMPLES / "submission_payload.json").read_text(encoding="utf-8"))
    SubmissionPayloadIn.model_validate(payload)
    catalog = json.loads((EXAMPLES / "catalog.json").read_text(encoding="utf-8"))
    CatalogPayloadIn.model_validate(catalog)
    print("examples OK: challenge rules, submission payload, catalog")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
