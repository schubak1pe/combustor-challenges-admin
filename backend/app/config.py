"""Runtime configuration for the Combustor Challenges backend.

Everything is read from environment variables (or a .env file) so the same
code runs locally on SQLite and in production on PostgreSQL.
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/
load_dotenv(BASE_DIR / ".env")


def _bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class Settings:
    app_name: str = "Combustor Challenges"
    api_prefix: str = "/api/v1"

    database_url: str = ""
    secret_key: str = ""
    admin_token_minutes: int = 720          # 12 h
    player_token_days: int = 30

    storage_dir: Path = BASE_DIR / "var"
    max_screenshot_bytes: int = 8 * 1024 * 1024
    max_payload_bytes: int = 2 * 1024 * 1024
    max_image_bytes: int = 4 * 1024 * 1024

    seed_admin_username: str = "owner"
    seed_admin_password: str = ""
    seed_admin_email: str = ""

    cors_origins: list[str] = field(default_factory=list)
    enforce_https: bool = False
    allow_sqlite: bool = True

    @property
    def screenshot_dir(self) -> Path:
        return self.storage_dir / "screenshots"

    @property
    def image_dir(self) -> Path:
        return self.storage_dir / "images"

    @property
    def secret_path(self) -> Path:
        return self.storage_dir / "jwt_secret.key"

    def resolve_secret(self) -> str:
        if self.secret_key:
            return self.secret_key
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        if self.secret_path.exists():
            value = self.secret_path.read_text(encoding="utf-8").strip()
            if value:
                return value
        value = secrets.token_urlsafe(48)
        self.secret_path.write_text(value, encoding="utf-8")
        return value


def load_settings() -> Settings:
    default_db = f"sqlite:///{(BASE_DIR / 'var' / 'combustor.db').as_posix()}"
    origins = [
        item.strip()
        for item in os.getenv("CORS_ORIGINS", "").split(",")
        if item.strip()
    ]
    settings = Settings(
        database_url=os.getenv("DATABASE_URL", default_db),
        secret_key=os.getenv("SECRET_KEY", ""),
        admin_token_minutes=_int("ADMIN_TOKEN_MINUTES", 720),
        player_token_days=_int("PLAYER_TOKEN_DAYS", 30),
        storage_dir=Path(os.getenv("STORAGE_DIR", str(BASE_DIR / "var"))),
        max_screenshot_bytes=_int("MAX_SCREENSHOT_BYTES", 8 * 1024 * 1024),
        max_payload_bytes=_int("MAX_PAYLOAD_BYTES", 2 * 1024 * 1024),
        max_image_bytes=_int("MAX_IMAGE_BYTES", 4 * 1024 * 1024),
        seed_admin_username=os.getenv("SEED_ADMIN_USERNAME", "owner"),
        seed_admin_password=os.getenv("SEED_ADMIN_PASSWORD", ""),
        seed_admin_email=os.getenv("SEED_ADMIN_EMAIL", ""),
        cors_origins=origins,
        enforce_https=_bool("ENFORCE_HTTPS", False),
        allow_sqlite=_bool("ALLOW_SQLITE", True),
    )
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    settings.screenshot_dir.mkdir(parents=True, exist_ok=True)
    settings.image_dir.mkdir(parents=True, exist_ok=True)
    return settings
