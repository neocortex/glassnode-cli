"""Tests for request planning and timestamp parsing."""

from __future__ import annotations

from glassnode_cli.models import CLIError
from glassnode_cli.planner import build_request_plan, chunk_range, parse_timestamp


def test_parse_timestamp_accepts_unix_seconds() -> None:
    """Unix timestamp strings should parse directly."""

    assert parse_timestamp("1735689600") == 1735689600


def test_parse_timestamp_accepts_iso_date() -> None:
    """Date strings should parse to midnight UTC."""

    assert parse_timestamp("2025-01-01") == 1735689600


def test_parse_timestamp_rejects_invalid_values() -> None:
    """Invalid timestamps should raise a structured error."""

    try:
        parse_timestamp("not-a-date")
    except CLIError as exc:
        assert exc.code == "INVALID_PARAMS"
    else:
        raise AssertionError("Expected CLIError")


def test_chunk_range_uses_bulk_limits() -> None:
    """Bulk windows should respect interval caps."""

    windows = chunk_range(0, 31 * 24 * 60 * 60, "24h")
    assert len(windows) == 2
    assert windows[0].since == 0
    assert windows[0].until == (31 * 24 * 60 * 60) - 1
    assert windows[1].since == 31 * 24 * 60 * 60


def test_build_request_plan_marks_chunked_bulk() -> None:
    """Chunked bulk plans should expose multiple windows."""

    plan = build_request_plan(
        path="market/mvrv",
        bulk=True,
        base_params={"a": ["BTC", "ETH"], "i": "24h", "s": 0, "u": 40 * 24 * 60 * 60},
        interval="24h",
        since=0,
        until=40 * 24 * 60 * 60,
        chunk_windows=True,
    )

    assert plan.endpoint == "/v1/metrics/market/mvrv"
    assert plan.metadata["chunked"] is True
    assert len(plan.windows) == 2
