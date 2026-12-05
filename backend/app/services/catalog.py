"""Game catalog hashing and version diffing.

Stable identity is ``id`` (a name-based identifier emitted by the mod), never
the numeric index, because indices can move between game builds.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from ..schemas import CatalogEntry, CatalogPayloadIn

SECTIONS = ("tools", "materials", "gases", "reactions", "components", "metrics")


def _entry(entry: CatalogEntry) -> dict[str, Any]:
    data = entry.model_dump()
    # Free-form extra fields must not change the hash silently.
    return {
        "id": data.get("id") or data.get("name"),
        "name": data.get("name", ""),
        "category": data.get("category", ""),
        "type": data.get("type", ""),
        "index": data.get("index"),
        "properties": data.get("properties", {}),
        "extra": data.get("extra", {}),
    }


def normalized(payload: CatalogPayloadIn) -> dict[str, list[dict[str, Any]]]:
    data = payload.model_dump()
    out: dict[str, list[dict[str, Any]]] = {}
    for section in SECTIONS:
        items = [_entry(CatalogEntry.model_validate(item)) for item in data.get(section, [])]
        out[section] = sorted(items, key=lambda item: str(item["id"]))
    return out


def content_hash(payload: CatalogPayloadIn) -> str:
    body = json.dumps(normalized(payload), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def diff(old: dict[str, Any] | None, new: dict[str, Any] | None) -> dict[str, dict[str, list[str]]]:
    result: dict[str, dict[str, list[str]]] = {
        "added": {},
        "removed": {},
        "changed": {},
    }
    old = old or {}
    new = new or {}
    for section in SECTIONS:
        previous = {str(item["id"]): item for item in old.get(section, [])}
        current = {str(item["id"]): item for item in new.get(section, [])}
        added = sorted(set(current) - set(previous))
        removed = sorted(set(previous) - set(current))
        changed = sorted(
            key
            for key in set(current) & set(previous)
            if current[key] != previous[key]
        )
        if added:
            result["added"][section] = added
        if removed:
            result["removed"][section] = removed
        if changed:
            result["changed"][section] = changed
    return result


def summary_for(delta: dict[str, dict[str, list[str]]]) -> dict[str, Any]:
    counts = {kind: sum(len(items) for items in sections.values()) for kind, sections in delta.items()}
    return {
        "counts": counts,
        "has_changes": any(counts.values()),
        "diff": delta,
    }
