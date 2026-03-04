"""Shared data models for CLI output and metadata normalization."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class CLIError(Exception):
    """A structured CLI error."""

    message: str
    code: str = "UNKNOWN"
    status: int | None = None
    details: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize the error."""

        payload: dict[str, Any] = {"error": self.message, "code": self.code}
        if self.status is not None:
            payload["status"] = self.status
        if self.details:
            payload["details"] = self.details
        return payload


@dataclass(slots=True)
class MetricWindow:
    """A concrete time window for a metric request."""

    since: int
    until: int


@dataclass(slots=True)
class RequestPlan:
    """A planned metric request, useful for chunked or bulk fetches."""

    endpoint: str
    params: dict[str, Any]
    windows: list[MetricWindow] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


def normalize_metric_summary(raw: Any) -> dict[str, Any]:
    """Normalize a metric metadata row.

    Args:
        raw: The raw item returned by the Glassnode metadata endpoint.

    Returns:
        A normalized dictionary with stable keys suitable for table or JSON
        output.
    """

    if isinstance(raw, str):
        return {"path": raw}

    if not isinstance(raw, dict):
        return {"path": str(raw)}

    path = raw.get("path") or raw.get("endpoint") or raw.get("name") or ""
    assets = raw.get("assets") or raw.get("supported_assets") or []
    resolutions = raw.get("resolutions") or raw.get("intervals") or raw.get("frequencies") or []
    currencies = raw.get("currencies") or []
    supports_bulk = raw.get("supports_bulk")
    if supports_bulk is None:
        supports_bulk = bool(raw.get("bulk")) or bool(raw.get("batch"))

    return {
        "path": path,
        "assets": assets,
        "resolutions": resolutions,
        "currencies": currencies,
        "supports_bulk": supports_bulk,
        "raw": raw,
    }


def normalize_assets(raw: Any) -> list[dict[str, Any]]:
    """Normalize the assets payload.

    Args:
        raw: The raw payload from the assets metadata endpoint.

    Returns:
        A normalized list of asset dictionaries.
    """

    if not isinstance(raw, list):
        return [{"symbol": str(raw)}]

    normalized: list[dict[str, Any]] = []
    for item in raw:
        if isinstance(item, str):
            normalized.append({"symbol": item})
            continue

        if isinstance(item, dict):
            symbol = item.get("symbol") or item.get("asset") or item.get("id") or item.get("name")
            normalized.append(
                {
                    "symbol": symbol,
                    "name": item.get("name"),
                    "type": item.get("type"),
                    "is_experimental": item.get("is_experimental", False),
                    "raw": item,
                }
            )
            continue

        normalized.append({"symbol": str(item)})

    return normalized
