"""Configuration helpers for API credentials and default paths."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

CONFIG_DIR_NAME = ".glassnode"
CONFIG_FILE_NAME = "config.json"
API_KEY_ENV_VAR = "GLASSNODE_API_KEY"
BASE_URL_ENV_VAR = "GLASSNODE_BASE_URL"
DEFAULT_BASE_URL = "https://api.glassnode.com"


def config_dir() -> Path:
    """Return the Glassnode config directory path."""

    home = Path.home()
    return home / CONFIG_DIR_NAME


def config_path() -> Path:
    """Return the config file path."""

    return config_dir() / CONFIG_FILE_NAME


def load_config() -> dict[str, Any]:
    """Load config from disk.

    Returns:
        Parsed config data. Returns an empty dictionary when no config exists or
        the file is invalid.
    """

    path = config_path()
    if not path.exists():
        return {}

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def resolve_api_key(explicit: str | None) -> str | None:
    """Resolve the API key.

    Priority:
        1. Explicit CLI flag
        2. Environment variable
        3. Config file

    Args:
        explicit: A CLI-provided API key.

    Returns:
        The resolved API key, if present.
    """

    if explicit:
        return explicit

    from_env = os.getenv(API_KEY_ENV_VAR)
    if from_env:
        return from_env

    config = load_config()
    key = config.get("api_key")
    return key if isinstance(key, str) and key else None


def resolve_base_url(explicit: str | None) -> str:
    """Resolve the API base URL.

    Args:
        explicit: A CLI-provided base URL.

    Returns:
        The resolved base URL without a trailing slash.
    """

    if explicit:
        return explicit.rstrip("/")

    from_env = os.getenv(BASE_URL_ENV_VAR)
    if from_env:
        return from_env.rstrip("/")

    config = load_config()
    base_url = config.get("base_url")
    if isinstance(base_url, str) and base_url:
        return base_url.rstrip("/")

    return DEFAULT_BASE_URL
