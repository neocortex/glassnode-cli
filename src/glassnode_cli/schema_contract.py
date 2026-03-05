"""Schema helpers for command and endpoint introspection."""

from __future__ import annotations

from typing import Any

from glassnode_cli.models import normalize_metric_summary

_QUERY_PARAM_SCHEMA = {
    "a": {"type": "array<string>", "description": "Asset symbol or ID. Repeatable in CLI via --asset."},
    "s": {"type": "integer", "description": "Inclusive start time as Unix seconds."},
    "u": {"type": "integer", "description": "Inclusive end time as Unix seconds."},
    "i": {"type": "string", "description": "Interval, for example 10m, 1h, 24h, 1w."},
    "c": {"type": "string", "description": "Quote currency, for example USD."},
    "timestamp_format": {"type": "string", "enum": ["unix", "humanized"]},
}


def build_command_schema(version: str) -> dict[str, Any]:
    """Build a static machine-readable command schema.

    Args:
        version: CLI package version.

    Returns:
        Full command schema document.
    """

    return {
        "name": "glassnode",
        "version": version,
        "output": {
            "default_format": "json",
            "success": {"success": True, "data": "<payload>", "meta": "<optional>"},
            "error": {"success": False, "error": "<message>", "code": "<error_code>", "status": 401},
        },
        "agent_notes": [
            "Use schema endpoint/metric to inspect payload expectations before execution.",
            "Use --dry-run to inspect the exact request plan before spending credits.",
            "Use cache refresh to pre-warm metadata for discovery and validation.",
            "Prefer JSON for automation. Table and CSV are operator views.",
        ],
        "commands": {
            "auth test": {"description": "Validate connectivity and credentials."},
            "assets list": {"description": "List supported assets."},
            "metrics list": {"description": "List metric metadata from /v1/metadata/metrics."},
            "metrics describe": {"description": "Describe one metric via /v1/metadata/metric."},
            "metric get": {"description": "Fetch one metric query."},
            "metric bulk": {"description": "Fetch one metric with repeated assets and window chunking."},
            "call": {"description": "Execute a generic GET call against an API endpoint."},
            "cache status": {"description": "Inspect local metadata cache status."},
            "cache refresh": {"description": "Refresh local metadata cache from the API."},
            "cache clear": {"description": "Clear local metadata cache file."},
            "schema": {"description": "Emit command, endpoint, or metric schemas."},
        },
    }


def build_endpoint_schema(endpoint: str, metrics_payload: Any = None) -> dict[str, Any]:
    """Build endpoint schema details.

    Args:
        endpoint: Endpoint path, for example `/v1/metrics/market/mvrv`.
        metrics_payload: Optional metadata payload for richer endpoint context.

    Returns:
        Endpoint schema object.
    """

    normalized_endpoint = endpoint.strip()
    if not normalized_endpoint.startswith("/"):
        normalized_endpoint = f"/{normalized_endpoint}"

    response: dict[str, Any] = {
        "endpoint": normalized_endpoint,
        "method": "GET",
        "query_params": _QUERY_PARAM_SCHEMA,
    }

    if normalized_endpoint == "/v1/metadata/assets":
        response["kind"] = "metadata.assets"
        response["description"] = "Supported assets metadata."
        return response

    if normalized_endpoint == "/v1/metadata/metrics":
        response["kind"] = "metadata.metrics"
        response["description"] = "All metrics metadata."
        return response

    if normalized_endpoint == "/v1/metadata/metric":
        response["kind"] = "metadata.metric"
        response["description"] = "Single metric metadata; requires query param `path`."
        response["query_params"] = {"path": {"type": "string", "required": True}}
        return response

    metric_prefix = "/v1/metrics/"
    if normalized_endpoint.startswith(metric_prefix):
        path = normalized_endpoint[len(metric_prefix) :]
        response["kind"] = "metric.data"
        response["metric_path"] = path

        for item in _coerce_list(metrics_payload):
            metric = normalize_metric_summary(item)
            if metric.get("path") == path:
                response["metric"] = _metric_snapshot(metric)
                break

        return response

    response["kind"] = "unknown"
    response["description"] = "Endpoint is not part of the local known endpoint registry."
    return response


def build_metric_schema(path: str, metadata_payload: Any) -> dict[str, Any]:
    """Build a schema-like contract for a metric path.

    Args:
        path: Metric path.
        metadata_payload: Raw metadata response from `/v1/metadata/metric`.

    Returns:
        A normalized metric schema summary.
    """

    metric = normalize_metric_summary(_coerce_metric_metadata(path, metadata_payload))
    result: dict[str, Any] = {
        "path": metric.get("path") or path,
        "endpoint": f"/v1/metrics/{path.lstrip('/')}",
        "query_params": _QUERY_PARAM_SCHEMA,
        "assets": metric.get("assets", []),
        "resolutions": metric.get("resolutions", []),
        "currencies": metric.get("currencies", []),
        "supports_bulk": metric.get("supports_bulk"),
    }
    return result


def _coerce_metric_metadata(path: str, payload: Any) -> Any:
    """Normalize possible metadata payload shapes."""

    if isinstance(payload, dict):
        return payload
    if isinstance(payload, list):
        for item in payload:
            if isinstance(item, dict) and item.get("path") == path:
                return item
        if payload:
            return payload[0]
    return {"path": path, "raw": payload}


def _metric_snapshot(metric: dict[str, Any]) -> dict[str, Any]:
    """Return a compact metric metadata snapshot."""

    return {
        "path": metric.get("path"),
        "assets": metric.get("assets", []),
        "resolutions": metric.get("resolutions", []),
        "currencies": metric.get("currencies", []),
        "supports_bulk": metric.get("supports_bulk"),
    }


def _coerce_list(payload: Any) -> list[Any]:
    """Normalize payload to a list for uniform iteration."""

    if isinstance(payload, list):
        return payload
    if payload is None:
        return []
    return [payload]
