"""HTTP client for the Combustor Challenges backend."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import requests

CONFIG_DIR = Path.home() / "AppData" / "Roaming" / "CombustorChallenges"
CONFIG_FILE = CONFIG_DIR / "admin.json"


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def load_server_url(default: str = "http://127.0.0.1:8000") -> str:
    try:
        if CONFIG_FILE.exists():
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            value = str(data.get("server_url", "")).strip()
            if value:
                return value.rstrip("/")
    except Exception:
        pass
    return default


def save_server_url(url: str) -> None:
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(
            json.dumps({"server_url": url.rstrip("/")}, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass


class Api:
    """Thin, typed-enough wrapper. All methods raise ApiError on failure."""

    def __init__(self, base_url: str, token: str = "", timeout: float = 20.0):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "CombustorChallengesAdmin/1.0"})

    # ------------------------------------------------------------------ #
    # plumbing
    # ------------------------------------------------------------------ #
    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        url = f"{self.base_url}{path}"
        headers = kwargs.pop("headers", {})
        merged = {**self._headers(), **headers}
        try:
            response = self.session.request(
                method, url, headers=merged, timeout=self.timeout, **kwargs
            )
        except requests.RequestException as exc:
            raise ApiError(0, f"cannot reach {self.base_url}: {exc}") from exc

        if response.status_code == 204:
            return None
        content_type = response.headers.get("content-type", "")
        if "application/json" in content_type:
            try:
                data = response.json()
            except ValueError:
                data = None
        else:
            data = response.content

        if response.status_code >= 400:
            raise ApiError(response.status_code, _format_error(data, response.status_code))
        return data

    def raw(self, path: str) -> bytes:
        url = f"{self.base_url}{path}"
        try:
            response = self.session.get(url, headers=self._headers(), timeout=self.timeout)
        except requests.RequestException as exc:
            raise ApiError(0, f"cannot reach {self.base_url}: {exc}") from exc
        if response.status_code >= 400:
            raise ApiError(response.status_code, f"HTTP {response.status_code}")
        return response.content

    # ------------------------------------------------------------------ #
    # auth / accounts
    # ------------------------------------------------------------------ #
    def login(self, username: str, password: str) -> dict:
        data = self._request(
            "POST", "/api/v1/auth/login", json={"username": username, "password": password}
        )
        self.token = data["token"]
        return data

    def me(self) -> dict:
        return self._request("GET", "/api/v1/auth/me")

    def change_password(self, current: str, new: str) -> dict:
        return self._request(
            "POST",
            "/api/v1/auth/password",
            json={"current_password": current, "new_password": new},
        )

    def admins(self) -> list[dict]:
        return self._request("GET", "/api/v1/admin/admins")

    def create_admin(self, payload: dict) -> dict:
        return self._request("POST", "/api/v1/admin/admins", json=payload)

    def patch_admin(self, admin_id: int, payload: dict) -> dict:
        return self._request("PATCH", f"/api/v1/admin/admins/{admin_id}", json=payload)

    def reset_admin_password(self, admin_id: int, password: str) -> dict:
        return self._request(
            "POST", f"/api/v1/admin/admins/{admin_id}/password", json={"new_password": password}
        )

    # ------------------------------------------------------------------ #
    # dashboard / settings
    # ------------------------------------------------------------------ #
    def dashboard(self) -> dict:
        return self._request("GET", "/api/v1/admin/dashboard")

    def audit(self, limit: int = 100) -> list[dict]:
        return self._request("GET", "/api/v1/admin/audit", params={"limit": limit})

    def settings(self) -> dict:
        return self._request("GET", "/api/v1/admin/settings")

    def save_settings(self, payload: dict) -> dict:
        return self._request("PUT", "/api/v1/admin/settings", json=payload)

    # ------------------------------------------------------------------ #
    # challenges
    # ------------------------------------------------------------------ #
    def challenges(self, state: str | None = None) -> list[dict]:
        params = {"state": state} if state else None
        return self._request("GET", "/api/v1/admin/challenges", params=params)

    def challenge(self, challenge_id: str) -> dict:
        return self._request("GET", f"/api/v1/admin/challenges/{challenge_id}")

    def create_challenge(self, payload: dict) -> dict:
        return self._request("POST", "/api/v1/admin/challenges", json=payload)

    def update_challenge(self, challenge_id: str, payload: dict) -> dict:
        return self._request("PATCH", f"/api/v1/admin/challenges/{challenge_id}", json=payload)

    def publish_challenge(self, challenge_id: str) -> dict:
        return self._request("POST", f"/api/v1/admin/challenges/{challenge_id}/publish")

    def cancel_challenge(self, challenge_id: str) -> dict:
        return self._request("POST", f"/api/v1/admin/challenges/{challenge_id}/cancel")

    def delete_challenge(self, challenge_id: str) -> None:
        return self._request("DELETE", f"/api/v1/admin/challenges/{challenge_id}")

    def reorder_challenge(self, challenge_id: str, position: int) -> list[dict]:
        return self._request(
            "POST",
            f"/api/v1/admin/challenges/{challenge_id}/reorder",
            params={"position": position},
        )

    def upload_challenge_image(self, challenge_id: str, path: Path) -> dict:
        with open(path, "rb") as handle:
            files = {"file": (path.name, handle, "image/png")}
            return self._request(
                "POST", f"/api/v1/admin/challenges/{challenge_id}/image", files=files
            )

    def participants(self, challenge_id: str) -> list[dict]:
        return self._request(
            "GET", f"/api/v1/admin/challenges/{challenge_id}/participants"
        )

    # ------------------------------------------------------------------ #
    # submissions
    # ------------------------------------------------------------------ #
    def submissions(
        self,
        state: str | None = None,
        challenge_id: str | None = None,
        since: str | None = None,
        limit: int = 200,
    ) -> list[dict]:
        params: dict[str, Any] = {"limit": limit}
        if state:
            params["state"] = state
        if challenge_id:
            params["challenge_id"] = challenge_id
        if since:
            params["since"] = since
        return self._request("GET", "/api/v1/admin/submissions", params=params)

    def submission(self, submission_id: str) -> dict:
        return self._request("GET", f"/api/v1/admin/submissions/{submission_id}")

    def review(self, submission_id: str, decision: str, comment: str) -> dict:
        return self._request(
            "POST",
            f"/api/v1/admin/submissions/{submission_id}/review",
            json={"decision": decision, "comment": comment},
        )

    def screenshot(self, submission_id: str) -> bytes:
        return self.raw(f"/api/v1/admin/submissions/{submission_id}/screenshot")

    # ------------------------------------------------------------------ #
    # catalog
    # ------------------------------------------------------------------ #
    def catalog_latest(self) -> dict:
        return self._request("GET", "/api/v1/catalog/latest")

    def catalog_versions(self) -> list[dict]:
        return self._request("GET", "/api/v1/catalog/versions")

    def catalog_detail(self, version_id: int) -> dict:
        return self._request("GET", f"/api/v1/catalog/{version_id}")

    def catalog_diff(self, version_id: int, from_id: int | None = None) -> dict:
        params = {"from_id": from_id} if from_id is not None else None
        return self._request("GET", f"/api/v1/catalog/{version_id}/diff", params=params)

    def upload_catalog(self, payload: dict) -> dict:
        return self._request("POST", "/api/v1/catalog", json=payload)

    def health(self) -> dict:
        return self._request("GET", "/api/v1/health")


def _format_error(data: Any, status: int) -> str:
    if isinstance(data, dict):
        detail = data.get("detail")
        if isinstance(detail, str):
            return detail
        if isinstance(detail, list):
            parts = []
            for item in detail:
                if isinstance(item, dict):
                    loc = ".".join(str(x) for x in item.get("loc", []) if x != "body")
                    msg = item.get("msg", "")
                    parts.append(f"{loc}: {msg}" if loc else msg)
                else:
                    parts.append(str(item))
            return "; ".join(parts) or f"HTTP {status}"
    if isinstance(data, bytes) and data:
        try:
            return data.decode("utf-8", "replace")[:300]
        except Exception:
            pass
    return f"HTTP {status}"
