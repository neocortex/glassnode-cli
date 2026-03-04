"""Tests for output formatting helpers."""

from __future__ import annotations

import json

from glassnode_cli.formatting import emit_csv, emit_json, emit_ndjson, emit_table, rows_from_payload


def test_rows_from_payload_wraps_scalars() -> None:
    """Scalar payloads should become single-row dictionaries."""

    assert rows_from_payload("BTC") == [{"value": "BTC"}]


def test_emit_table_renders_headers() -> None:
    """Table output should include headers and row values."""

    rendered = emit_table([{"path": "market/mvrv", "supports_bulk": True}])
    assert "path" in rendered
    assert "market/mvrv" in rendered


def test_emit_csv_outputs_header_row() -> None:
    """CSV output should include headers."""

    rendered = emit_csv([{"asset": "BTC", "value": 10}])
    lines = rendered.splitlines()
    assert lines[0] == "asset,value"
    assert lines[1] == "BTC,10"


def test_emit_ndjson_outputs_one_json_object_per_line() -> None:
    """NDJSON should be line-delimited JSON objects."""

    rendered = emit_ndjson([{"asset": "BTC"}, {"asset": "ETH"}])
    lines = rendered.splitlines()
    assert json.loads(lines[0]) == {"asset": "BTC"}
    assert json.loads(lines[1]) == {"asset": "ETH"}


def test_emit_json_pretty_uses_indentation() -> None:
    """Pretty JSON should include indentation."""

    rendered = emit_json({"success": True}, pretty=True)
    assert "\n" in rendered
