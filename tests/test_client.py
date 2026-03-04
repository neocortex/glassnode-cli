"""Tests for the Glassnode HTTP client."""

from __future__ import annotations

import json

from glassnode_cli.client import GlassnodeClient
from glassnode_cli.models import CLIError


def make_transport(status: int, payload: object) -> tuple:
    """Create a deterministic transport stub."""

    def _transport(url: str, method: str, headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
        assert method == "GET"
        assert headers["Accept"] == "application/json"
        return (
            status,
            {
                "x-rate-limit-limit": "600",
                "x-rate-limit-remaining": "599",
                "x-rate-limit-reset": "123456",
            },
            json.dumps(payload).encode("utf-8"),
        )

    return _transport


def test_client_fetch_metric_appends_query_params() -> None:
    """The client should encode repeated params cleanly."""

    captured: dict[str, str] = {}

    def transport(url: str, method: str, headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
        captured["url"] = url
        assert headers["X-Api-Key"] == "secret"
        return 200, {}, b"[]"

    client = GlassnodeClient("https://api.glassnode.com", "secret", transport=transport)
    client.fetch_metric("market/mvrv", {"a": ["BTC", "ETH"], "i": "24h"})

    assert "a=BTC" in captured["url"]
    assert "a=ETH" in captured["url"]
    assert "i=24h" in captured["url"]


def test_client_raises_structured_error_for_missing_api_key() -> None:
    """Requests that require auth should fail early without an API key."""

    client = GlassnodeClient("https://api.glassnode.com", None, transport=make_transport(200, []))
    try:
        client.fetch_assets()
    except CLIError as exc:
        assert exc.code == "UNAUTHORIZED"
        assert exc.status == 401
    else:
        raise AssertionError("Expected CLIError")


def test_client_maps_rate_limit_errors() -> None:
    """429 responses should become RATE_LIMITED errors."""

    client = GlassnodeClient("https://api.glassnode.com", "secret", transport=make_transport(429, {"error": "slow down"}))
    try:
        client.fetch_assets()
    except CLIError as exc:
        assert exc.code == "RATE_LIMITED"
        assert exc.status == 429
        assert exc.message == "slow down"
    else:
        raise AssertionError("Expected CLIError")
