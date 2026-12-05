"""Safe file storage for screenshots and challenge images."""

from __future__ import annotations

import hashlib
from pathlib import Path

PNG = b"\x89PNG\r\n\x1a\n"
JPEG = b"\xff\xd8\xff"


def sniff_image(data: bytes) -> str | None:
    if data.startswith(PNG):
        return "png"
    if data.startswith(JPEG):
        return "jpg"
    if len(data) > 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def save_image(directory: Path, data: bytes, *, limit: int, prefix: str) -> tuple[str, str]:
    if not data:
        raise ValueError("empty file")
    if len(data) > limit:
        raise ValueError(f"file exceeds {limit} bytes")
    extension = sniff_image(data)
    if extension is None:
        raise ValueError("file is not a PNG, JPEG or WEBP image")
    directory.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(data).hexdigest()
    name = f"{prefix}_{digest[:24]}.{extension}"
    path = directory / name
    if not path.exists():
        path.write_bytes(data)
    return str(path), digest


def resolve_within(directory: Path, path: str | None) -> Path | None:
    if not path:
        return None
    candidate = Path(path).resolve()
    root = directory.resolve()
    if root not in candidate.parents and candidate != root:
        return None
    return candidate
