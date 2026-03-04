"""Tests for the CLI entrypoint and command routing."""

from __future__ import annotations

import io
import json
import os

from glassnode_cli.cli import parse_key_values, run_cli


def fake_transport(url: str, method: str, headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
    """Return canned responses for CLI tests."""

    del method
    del headers

    if "/v1/metadata/assets" in url:
        return 200, {}, json.dumps([{"symbol": "BTC"}, {"symbol": "ETH", "is_experimental": True}]).encode("utf-8")
    if "/v1/metadata/metrics?" in url or url.endswith("/v1/metadata/metrics"):
        payload = [
            {"path": "market/mvrv", "assets": ["BTC", "ETH"], "resolutions": ["24h"], "supports_bulk": True},
            {"path": "supply/current", "assets": ["BTC"], "resolutions": ["1h"], "supports_bulk": False},
        ]
        return 200, {}, json.dumps(payload).encode("utf-8")
    if "/v1/metadata/metric" in url:
        payload = {"path": "market/mvrv", "description": "Market Value to Realized Value"}
        return 200, {}, json.dumps(payload).encode("utf-8")
    if "/v1/metrics/market/mvrv" in url:
        payload = [{"t": 1735689600, "v": 2.1}]
        return 200, {}, json.dumps(payload).encode("utf-8")
    return 404, {}, json.dumps({"error": "not found"}).encode("utf-8")


def test_parse_key_values_accepts_key_value_pairs() -> None:
    """Raw params should parse into a dictionary."""

    assert parse_key_values(["f=something", "c=USD"]) == {"f": "something", "c": "USD"}


def test_assets_list_outputs_wrapped_json() -> None:
    """The CLI should return wrapped JSON for successful commands."""

    output = io.StringIO()
    exit_code = run_cli(
        ["--api-key", "test", "assets", "list"],
        transport=fake_transport,
        stdout=output,
    )
    payload = json.loads(output.getvalue())

    assert exit_code == 0
    assert payload["success"] is True
    assert payload["data"][0]["symbol"] == "BTC"
    assert len(payload["data"]) == 1


def test_metrics_list_can_filter_by_asset() -> None:
    """Filtering should happen client-side over metadata."""

    output = io.StringIO()
    exit_code = run_cli(
        ["--api-key", "test", "metrics", "list", "--asset", "ETH"],
        transport=fake_transport,
        stdout=output,
    )
    payload = json.loads(output.getvalue())

    assert exit_code == 0
    assert len(payload["data"]) == 1
    assert payload["data"][0]["path"] == "market/mvrv"


def test_metric_bulk_dry_run_returns_plan() -> None:
    """Dry-run should emit the planned requests instead of calling the metric endpoint."""

    output = io.StringIO()
    exit_code = run_cli(
        [
            "metric",
            "bulk",
            "market/mvrv",
            "--api-key",
            "test",
            "--dry-run",
            "--asset",
            "BTC",
            "--asset",
            "ETH",
            "--interval",
            "24h",
            "--since",
            "2025-01-01",
            "--until",
            "2025-02-15",
        ],
        transport=fake_transport,
        stdout=output,
    )
    payload = json.loads(output.getvalue())

    assert exit_code == 0
    assert payload["data"]["endpoint"] == "/v1/metrics/market/mvrv"
    assert len(payload["data"]["windows"]) == 2


def test_global_flags_work_after_subcommands() -> None:
    """Global flags should be accepted after the subcommand name."""

    output = io.StringIO()
    exit_code = run_cli(
        ["schema", "--pretty"],
        transport=fake_transport,
        stdout=output,
    )

    assert exit_code == 0
    payload = json.loads(output.getvalue())
    assert payload["success"] is True
    assert payload["data"]["name"] == "glassnode"


def test_cli_emits_json_errors(monkeypatch) -> None:
    """Structured errors should stay machine-readable."""

    monkeypatch.delenv("GLASSNODE_API_KEY", raising=False)
    os.environ.pop("GLASSNODE_API_KEY", None)
    output = io.StringIO()
    exit_code = run_cli(["metrics", "list"], transport=fake_transport, stdout=output)
    payload = json.loads(output.getvalue())

    assert exit_code == 1
    assert payload["success"] is False
    assert payload["code"] == "UNAUTHORIZED"
