"""Metadata cache helpers for CLI discovery endpoints."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from glassnode_cli.config import config_dir

CACHE_FILE_NAME = "metadata_cache.json"
DEFAULT_CACHE_TTL_SECONDS = 3600


def cache_path() -> Path:
    """Return the metadata cache file path."""

    return config_dir() / CACHE_FILE_NAME


def load_cache() -> dict[str, Any]:
    """Load metadata cache from disk.

    Returns:
        Parsed cache object. Returns an empty cache shape when the file does not
        exist or is invalid JSON.
    """

    path = cache_path()
    if not path.exists():
        return {"entries": {}}

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"entries": {}}

    if not isinstance(data, dict):
        return {"entries": {}}
    entries = data.get("entries")
    if not isinstance(entries, dict):
        data["entries"] = {}
    return data


def save_cache(cache_data: dict[str, Any]) -> None:
    """Persist cache data to disk.

    Args:
        cache_data: Cache object to store.
    """

    path = cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cache_data, indent=2, sort_keys=True), encoding="utf-8")


def get_cached_value(key: str, *, ttl_seconds: int = DEFAULT_CACHE_TTL_SECONDS) -> tuple[Any | None, dict[str, Any]]:
    """Get a cached entry by key with TTL validation.

    Args:
        key: Cache key.
        ttl_seconds: Maximum allowed age in seconds.

    Returns:
        A tuple of `(value_or_none, metadata)`.
    """

    cache_data = load_cache()
    entries = cache_data.get("entries", {})
    if not isinstance(entries, dict):
        return None, {"found": False, "stale": True, "age_seconds": None}

    raw_entry = entries.get(key)
    if not isinstance(raw_entry, dict):
        return None, {"found": False, "stale": True, "age_seconds": None}

    timestamp = raw_entry.get("updated_at")
    if not isinstance(timestamp, int):
        return None, {"found": True, "stale": True, "age_seconds": None}

    age_seconds = max(0, int(time.time()) - timestamp)
    stale = age_seconds > ttl_seconds
    if stale:
        return None, {"found": True, "stale": True, "age_seconds": age_seconds}

    return raw_entry.get("value"), {"found": True, "stale": False, "age_seconds": age_seconds}


def set_cached_value(key: str, value: Any) -> dict[str, Any]:
    """Write a cache entry and return write metadata.

    Args:
        key: Cache key.
        value: Payload to store.

    Returns:
        Information about the write operation.
    """

    now = int(time.time())
    cache_data = load_cache()
    entries = cache_data.setdefault("entries", {})
    if not isinstance(entries, dict):
        entries = {}
        cache_data["entries"] = entries

    entries[key] = {"updated_at": now, "value": value}
    save_cache(cache_data)
    return {"key": key, "updated_at": now}


def clear_cache() -> bool:
    """Remove the cache file if present.

    Returns:
        True when a file existed and was removed, else False.
    """

    path = cache_path()
    if not path.exists():
        return False
    path.unlink()
    return True


def cache_status(*, ttl_seconds: int = DEFAULT_CACHE_TTL_SECONDS) -> dict[str, Any]:
    """Return cache status details for diagnostics.

    Args:
        ttl_seconds: Cache TTL used to compute staleness.

    Returns:
        A status object containing file and entry metadata.
    """

    path = cache_path()
    data = load_cache()
    entries = data.get("entries", {})
    if not isinstance(entries, dict):
        entries = {}

    now = int(time.time())
    entry_status: dict[str, Any] = {}
    for key, entry in entries.items():
        if not isinstance(entry, dict):
            entry_status[key] = {"stale": True, "age_seconds": None}
            continue
        updated_at = entry.get("updated_at")
        if not isinstance(updated_at, int):
            entry_status[key] = {"stale": True, "age_seconds": None}
            continue
        age = max(0, now - updated_at)
        entry_status[key] = {"stale": age > ttl_seconds, "age_seconds": age}

    return {
        "path": str(path),
        "exists": path.exists(),
        "ttl_seconds": ttl_seconds,
        "entries": entry_status,
    }
