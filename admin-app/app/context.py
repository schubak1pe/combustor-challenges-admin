"""Shared application state for the administrator client."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from services.api import Api, ApiError

ROLE_PERMISSIONS = {
    "owner": {"*"},
    "admin": {
        "dashboard:read", "challenges:read", "challenges:write", "challenges:publish",
        "submissions:read", "submissions:review", "admins:read", "settings:read",
        "settings:write", "catalog:read", "catalog:write", "audit:read",
    },
    "reviewer": {
        "dashboard:read", "challenges:read", "submissions:read", "submissions:review",
        "catalog:read", "settings:read",
    },
    "viewer": {
        "dashboard:read", "challenges:read", "submissions:read", "catalog:read",
        "settings:read",
    },
}


class AppContext(QObject):
    tick = Signal()
    catalogChanged = Signal()
    navigate = Signal(str)
    editChallenge = Signal(object)
    filterSubmissions = Signal(str)

    def __init__(self, api: Api, me: dict, parent=None):
        super().__init__(parent)
        self.api = api
        self.me = me or {}
        self.role = str(self.me.get("role", "viewer"))
        self.username = str(self.me.get("username", ""))
        self.display_name = str(self.me.get("display_name") or self.username)
        self.catalog: dict | None = None
        self.catalog_version: dict | None = None

    # ------------------------------------------------------------------ #
    def can(self, permission: str) -> bool:
        granted = ROLE_PERMISSIONS.get(self.role, set())
        return "*" in granted or permission in granted

    def is_owner(self) -> bool:
        return self.role == "owner"

    # ------------------------------------------------------------------ #
    def fetch_catalog(self) -> dict | None:
        try:
            version = self.api.catalog_latest()
            detail = self.api.catalog_detail(int(version["id"]))
            self.catalog_version = version
            self.catalog = detail.get("payload") or {}
            self.catalogChanged.emit()
            return self.catalog
        except ApiError as exc:
            if exc.status == 404:
                self.catalog = None
                self.catalog_version = None
                self.catalogChanged.emit()
                return None
            raise

    def catalog_entries(self, section: str) -> list[dict]:
        if not self.catalog:
            return []
        value = self.catalog.get(section) or []
        return [item for item in value if isinstance(item, dict)]

    def names(self, section: str) -> list[str]:
        entries = self.catalog_entries(section)
        names = [str(item.get("name", "")) for item in entries if item.get("name")]
        return sorted(dict.fromkeys(names), key=str.lower)

    def component_names(self) -> list[str]:
        names = self.names("components")
        if names:
            return names
        return self.names("tools")

    def catalog_label(self) -> str:
        if not self.catalog_version:
            return "NO CATALOG"
        return (
            f"CATALOG v{self.catalog_version.get('id')} · "
            f"{self.catalog_version.get('game_version') or 'unknown build'}"
        )
