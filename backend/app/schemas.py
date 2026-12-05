"""Pydantic contracts shared by the API, the admin app and the mod.

These models are the public contract.  ``shared/schemas`` contains generated
JSON Schema copies for the mod and for documentation.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

DIFFICULTIES = ("easy", "normal", "hard", "expert", "brutal")
CHALLENGE_STATUSES = ("draft", "scheduled", "active", "completed", "cancelled")
SUBMISSION_STATUSES = ("pending_review", "approved", "rejected")


# --------------------------------------------------------------------------- #
# Rules
# --------------------------------------------------------------------------- #
class RequiredComponent(BaseModel):
    kind: str = Field(min_length=1, max_length=60)
    min_count: int = Field(default=1, ge=0, le=999)
    max_count: int | None = Field(default=None, ge=0, le=999)

    @model_validator(mode="after")
    def _check(self) -> "RequiredComponent":
        if self.max_count is not None and self.max_count < self.min_count:
            raise ValueError("max_count must be >= min_count")
        return self


class NumericLimits(BaseModel):
    max_injectors: int | None = Field(default=None, ge=0, le=999)
    max_injector_rate: float | None = Field(default=None, ge=0)
    max_total_injector_rate: float | None = Field(default=None, ge=0)
    max_wall_cells: int | None = Field(default=None, ge=0)
    min_thrust: float | None = Field(default=None, ge=0)
    max_thrust: float | None = Field(default=None, ge=0)
    min_efficiency: float | None = Field(default=None, ge=0, le=100)

    @model_validator(mode="after")
    def _check(self) -> "NumericLimits":
        if (
            self.min_thrust is not None
            and self.max_thrust is not None
            and self.min_thrust > self.max_thrust
        ):
            raise ValueError("min_thrust must be <= max_thrust")
        return self


class ChallengeRules(BaseModel):
    allowed_tools: list[str] = Field(default_factory=list)
    forbidden_tools: list[str] = Field(default_factory=list)
    allowed_materials: list[str] = Field(default_factory=list)
    forbidden_materials: list[str] = Field(default_factory=list)
    allowed_gases: list[str] = Field(default_factory=list)
    forbidden_gases: list[str] = Field(default_factory=list)
    required_components: list[RequiredComponent] = Field(default_factory=list)
    limits: NumericLimits = Field(default_factory=NumericLimits)

    @field_validator("*")
    @classmethod
    def _clean(cls, value: Any, info):  # noqa: ANN001
        if isinstance(value, list) and value and isinstance(value[0], str):
            cleaned = []
            for item in value:
                text = str(item).strip()
                if text and text not in cleaned:
                    cleaned.append(text)
            return cleaned
        return value

    @model_validator(mode="after")
    def _disjoint(self) -> "ChallengeRules":
        for allowed, forbidden, label in (
            (self.allowed_tools, self.forbidden_tools, "tools"),
            (self.allowed_materials, self.forbidden_materials, "materials"),
            (self.allowed_gases, self.forbidden_gases, "gases"),
        ):
            overlap = set(allowed) & set(forbidden)
            if overlap:
                raise ValueError(f"{label} cannot be both allowed and forbidden: {sorted(overlap)}")
        return self


class Objective(BaseModel):
    id: str = Field(min_length=1, max_length=60)
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    metric: str | None = Field(default=None, max_length=60)
    target: float | None = None


# --------------------------------------------------------------------------- #
# Challenges
# --------------------------------------------------------------------------- #
class ChallengeDraftIn(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    description: str = Field(default="", max_length=8000)
    instructions: str = Field(default="", max_length=8000)
    difficulty: str = Field(default="normal")
    starts_on: date | None = None
    rules: ChallengeRules = Field(default_factory=ChallengeRules)
    objectives: list[Objective] = Field(default_factory=list)

    @field_validator("difficulty")
    @classmethod
    def _difficulty(cls, value: str) -> str:
        if value not in DIFFICULTIES:
            raise ValueError(f"difficulty must be one of {DIFFICULTIES}")
        return value


class ChallengePatchIn(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=160)
    description: str | None = Field(default=None, max_length=8000)
    instructions: str | None = Field(default=None, max_length=8000)
    difficulty: str | None = None
    starts_on: date | None = None
    rules: ChallengeRules | None = None
    objectives: list[Objective] | None = None

    @field_validator("difficulty")
    @classmethod
    def _difficulty(cls, value: str | None) -> str | None:
        if value is not None and value not in DIFFICULTIES:
            raise ValueError(f"difficulty must be one of {DIFFICULTIES}")
        return value


class ChallengeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    description: str
    instructions: str
    difficulty: str
    status: str
    image_url: str | None = None
    starts_at: str | None = None
    ends_at: str | None = None
    starts_at_local: str | None = None
    ends_at_local: str | None = None
    queue_position: int
    rules: ChallengeRules
    objectives: list[Objective]
    created_at: str
    updated_at: str
    published_at: str | None = None


class ChallengeAdminOut(ChallengeOut):
    created_by: str = ""
    catalog_version_id: int | None = None
    stats: dict[str, int] = Field(default_factory=dict)


class PlayerAttemptOut(BaseModel):
    id: int
    challenge_id: str
    status: str
    ordinal: int
    opened_at: str
    closed_at: str | None
    submission_id: str | None = None
    submission_status: str | None = None


class CampaignOut(BaseModel):
    server_time: str
    timezone: str = "America/New_York"
    active: ChallengeOut | None = None
    next: ChallengeOut | None = None
    next_starts_at: str | None = None
    attempts: list[PlayerAttemptOut] = Field(default_factory=list)
    participation: str = "none"  # none | open | submitted | approved | rejected | expired


class PublicHistoryOut(BaseModel):
    items: list[ChallengeOut]


# --------------------------------------------------------------------------- #
# Players / auth
# --------------------------------------------------------------------------- #
class PlayerRegisterIn(BaseModel):
    install_id: str = Field(min_length=8, max_length=80)
    display_name: str = Field(default="", max_length=80)


class PlayerOut(BaseModel):
    id: int
    install_id: str
    display_name: str
    created_at: str
    last_seen_at: str | None


class TokenOut(BaseModel):
    token: str
    token_type: str = "bearer"
    expires_in: int
    role: str
    display_name: str = ""
    server_time: str


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=200)


class AdminOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    display_name: str
    email: str
    role: str
    active: bool
    created_at: str
    last_login_at: str | None


class AdminCreateIn(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=200)
    display_name: str = Field(default="", max_length=120)
    email: str = Field(default="", max_length=200)
    role: str = "reviewer"


class AdminPatchIn(BaseModel):
    display_name: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=200)
    role: str | None = None
    active: bool | None = None


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=200)


# --------------------------------------------------------------------------- #
# Submissions
# --------------------------------------------------------------------------- #
class EngineComponentIn(BaseModel):
    kind: str
    material: str | None = None
    gas: str | None = None
    x: int | None = None
    y: int | None = None
    properties: dict[str, Any] = Field(default_factory=dict)


class EngineSnapshotIn(BaseModel):
    grid: dict[str, Any] = Field(default_factory=dict)
    components: list[EngineComponentIn] = Field(default_factory=list)
    counts: dict[str, int] = Field(default_factory=dict)
    wall_cells: dict[str, int] = Field(default_factory=dict)
    settings: dict[str, Any] = Field(default_factory=dict)


class ViolationIn(BaseModel):
    rule_id: str
    severity: Literal["warning", "info", "error"] = "warning"
    message: str
    component: EngineComponentIn | None = None


class ObjectiveResultIn(BaseModel):
    id: str
    title: str = ""
    completed: bool = False
    detail: str = ""


class ValidationReportIn(BaseModel):
    passed: list[str] = Field(default_factory=list)
    violations: list[ViolationIn] = Field(default_factory=list)
    objectives: list[ObjectiveResultIn] = Field(default_factory=list)
    summary: str = ""
    generated_at: str = ""


class SubmissionPayloadIn(BaseModel):
    challenge_id: str
    mod_version: str = ""
    game_version: str = ""
    game_hash: str = ""
    submitted_at_client: str = ""
    engine: EngineSnapshotIn = Field(default_factory=EngineSnapshotIn)
    metrics: dict[str, Any] = Field(default_factory=dict)
    report: ValidationReportIn = Field(default_factory=ValidationReportIn)
    notes: str = Field(default="", max_length=4000)

    model_config = ConfigDict(extra="allow")


class SubmissionPlayerOut(BaseModel):
    id: int
    display_name: str
    install_id: str


class SubmissionOut(BaseModel):
    id: str
    challenge_id: str
    challenge_title: str = ""
    player: SubmissionPlayerOut
    attempt_id: int
    status: str
    submitted_at: str
    reviewed_at: str | None
    reviewed_by: str | None
    review_comment: str
    screenshot_url: str | None
    mod_version: str
    game_version: str
    game_hash: str
    report: ValidationReportIn
    metrics: dict[str, Any]
    engine: EngineSnapshotIn
    payload: dict[str, Any] = Field(default_factory=dict)


class SubmissionListItem(BaseModel):
    id: str
    challenge_id: str
    challenge_title: str
    player_name: str
    player_id: int
    status: str
    submitted_at: str
    reviewed_at: str | None
    violations: int = 0
    screenshot_url: str | None = None
    difficulty: str = ""


class ReviewIn(BaseModel):
    decision: Literal["approved", "rejected"]
    comment: str = Field(default="", max_length=4000)


class ReviewOut(BaseModel):
    id: str
    status: str
    reviewed_at: str
    reviewed_by: str
    comment: str
    participation: str


# --------------------------------------------------------------------------- #
# Catalog
# --------------------------------------------------------------------------- #
class CatalogEntry(BaseModel):
    id: str
    name: str
    category: str = ""
    type: str = ""
    index: int | None = None
    properties: dict[str, str] = Field(default_factory=dict)
    extra: dict[str, Any] = Field(default_factory=dict)

    model_config = ConfigDict(extra="allow")


class CatalogPayloadIn(BaseModel):
    game_version: str = ""
    game_hash: str = ""
    exported_at: str = ""
    unity_version: str = ""
    tools: list[CatalogEntry] = Field(default_factory=list)
    materials: list[CatalogEntry] = Field(default_factory=list)
    gases: list[CatalogEntry] = Field(default_factory=list)
    reactions: list[CatalogEntry] = Field(default_factory=list)
    components: list[CatalogEntry] = Field(default_factory=list)
    metrics: list[CatalogEntry] = Field(default_factory=list)

    model_config = ConfigDict(extra="allow")


class CatalogVersionOut(BaseModel):
    id: int
    game_version: str
    game_hash: str
    content_hash: str
    created_at: str
    summary: dict[str, Any]


class CatalogDiffOut(BaseModel):
    from_version: int | None
    to_version: int
    added: dict[str, list[str]]
    removed: dict[str, list[str]]
    changed: dict[str, list[str]]


# --------------------------------------------------------------------------- #
# Dashboard / settings / audit
# --------------------------------------------------------------------------- #
class DashboardOut(BaseModel):
    server_time: str
    timezone: str
    active: ChallengeOut | None
    next: ChallengeOut | None
    counts: dict[str, int]
    recent_submissions: list[SubmissionListItem]
    recent_activity: list[dict[str, Any]]


class SettingsOut(BaseModel):
    open_attempts_per_challenge: int
    allow_new_attempt_after_reject: bool
    require_screenshot: bool
    max_screenshot_bytes: int


class SettingsIn(BaseModel):
    open_attempts_per_challenge: int | None = Field(default=None, ge=1, le=10)
    allow_new_attempt_after_reject: bool | None = None
    require_screenshot: bool | None = None


class AuditEntryOut(BaseModel):
    id: int
    created_at: str
    actor_type: str
    actor_name: str
    action: str
    target_type: str
    target_id: str
    detail: dict[str, Any]
