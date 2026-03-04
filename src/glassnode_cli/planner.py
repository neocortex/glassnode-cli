"""Request planning helpers for metric queries and bulk window chunking."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime

from glassnode_cli.models import CLIError, MetricWindow, RequestPlan

SECONDS_PER_DAY = 24 * 60 * 60
_WINDOW_LIMITS = {
    "10m": 10 * SECONDS_PER_DAY,
    "1h": 10 * SECONDS_PER_DAY,
    "24h": 31 * SECONDS_PER_DAY,
    "1d": 31 * SECONDS_PER_DAY,
    "1w": 93 * SECONDS_PER_DAY,
    "1week": 93 * SECONDS_PER_DAY,
    "1month": 93 * SECONDS_PER_DAY,
    "1mth": 93 * SECONDS_PER_DAY,
}


def parse_timestamp(value: str | int | None) -> int | None:
    """Parse an input timestamp.

    Args:
        value: Unix seconds, a date string, or an ISO-8601 timestamp.

    Returns:
        Unix timestamp in seconds, or None.
    """

    if value is None:
        return None

    if isinstance(value, int):
        return value

    text = str(value).strip()
    if not text:
        return None

    if text.isdigit():
        return int(text)

    try:
        if len(text) == 10:
            parsed = datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=UTC)
        else:
            normalized = text.replace("Z", "+00:00")
            parsed = datetime.fromisoformat(normalized)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=UTC)
        return int(parsed.timestamp())
    except ValueError as exc:
        raise CLIError(
            f"Invalid timestamp: {value}. Use unix seconds or ISO-8601 (for example 2025-01-15T00:00:00Z).",
            code="INVALID_PARAMS",
        ) from exc


def bulk_window_limit(interval: str | None) -> int | None:
    """Return the maximum window size for a bulk request.

    Args:
        interval: The interval value from the CLI.

    Returns:
        The maximum duration in seconds, if known.
    """

    if not interval:
        return None

    key = interval.strip().lower()
    return _WINDOW_LIMITS.get(key)


def chunk_range(since: int, until: int, interval: str | None) -> list[MetricWindow]:
    """Split a range into valid bulk request windows.

    Args:
        since: Inclusive start timestamp.
        until: Inclusive end timestamp.
        interval: Resolution used for the request.

    Returns:
        A list of windows. If the interval has no known limit, a single window is
        returned.
    """

    if until < since:
        raise CLIError("`until` must be greater than or equal to `since`.", code="INVALID_PARAMS")

    limit = bulk_window_limit(interval)
    if not limit:
        return [MetricWindow(since=since, until=until)]

    windows: list[MetricWindow] = []
    current_start = since
    while current_start <= until:
        current_end = min(until, current_start + limit - 1)
        windows.append(MetricWindow(since=current_start, until=current_end))
        current_start = current_end + 1
    return windows


def build_metric_params(
    *,
    assets: Iterable[str] | None = None,
    since: int | None = None,
    until: int | None = None,
    interval: str | None = None,
    currency: str | None = None,
    timestamp_format: str | None = None,
    extra_params: dict[str, str] | None = None,
) -> dict[str, object]:
    """Build Glassnode API query params from friendly CLI args.

    Args:
        assets: One or more asset identifiers.
        since: Optional start timestamp.
        until: Optional end timestamp.
        interval: Optional interval.
        currency: Optional currency.
        timestamp_format: Optional timestamp format.
        extra_params: Additional raw params.

    Returns:
        The encoded query parameters.
    """

    params: dict[str, object] = {}
    asset_list = [asset for asset in (assets or []) if asset]
    if asset_list:
        params["a"] = asset_list
    if since is not None:
        params["s"] = since
    if until is not None:
        params["u"] = until
    if interval:
        params["i"] = interval
    if currency:
        params["c"] = currency
    if timestamp_format:
        params["timestamp_format"] = timestamp_format

    for key, value in (extra_params or {}).items():
        params[key] = value

    return params


def build_request_plan(
    *,
    path: str,
    bulk: bool,
    base_params: dict[str, object],
    interval: str | None,
    since: int | None,
    until: int | None,
    chunk_windows: bool,
) -> RequestPlan:
    """Build a request plan for a metric request.

    Args:
        path: Metric path.
        bulk: Whether the request targets the bulk endpoint.
        base_params: Base query params.
        interval: The requested interval.
        since: Start timestamp.
        until: End timestamp.
        chunk_windows: Whether to chunk into multiple windows automatically.

    Returns:
        The request plan object.
    """

    endpoint = f"/v1/metrics/{path.lstrip('/')}"
    windows: list[MetricWindow] = []

    if bulk and chunk_windows and since is not None and until is not None:
        windows = chunk_range(since, until, interval)
    elif since is not None and until is not None:
        windows = [MetricWindow(since=since, until=until)]

    return RequestPlan(
        endpoint=endpoint,
        params=base_params,
        windows=windows,
        metadata={
            "bulk": bulk,
            "chunked": chunk_windows and len(windows) > 1,
            "window_limit_seconds": bulk_window_limit(interval),
        },
    )
