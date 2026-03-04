"""Output formatting helpers for JSON, tables, CSV, and NDJSON."""

from __future__ import annotations

import csv
import io
import json
from typing import Any


def wrap_success(data: Any, meta: dict[str, Any] | None = None) -> dict[str, Any]:
    """Wrap successful output in a stable envelope."""

    payload = {"success": True, "data": data}
    if meta:
        payload["meta"] = meta
    return payload


def wrap_error(error: dict[str, Any]) -> dict[str, Any]:
    """Wrap an error payload in a stable envelope."""

    payload = {"success": False}
    payload.update(error)
    return payload


def emit_json(data: Any, pretty: bool = False) -> str:
    """Serialize JSON output."""

    indent = 2 if pretty else None
    separators = None if pretty else (",", ":")
    return json.dumps(data, indent=indent, separators=separators, sort_keys=False, default=str)


def emit_ndjson(rows: list[Any]) -> str:
    """Serialize a list to NDJSON."""

    return "\n".join(json.dumps(row, default=str) for row in rows)


def emit_csv(rows: list[dict[str, Any]]) -> str:
    """Serialize rows to CSV.

    Args:
        rows: Row dictionaries.

    Returns:
        CSV text.
    """

    if not rows:
        return ""

    fieldnames = list(_flatten_row(rows[0]).keys())
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        writer.writerow(_flatten_row(row))
    return buffer.getvalue().strip()


def emit_table(rows: list[dict[str, Any]]) -> str:
    """Render a simple plain-text table."""

    if not rows:
        return "No rows."

    flat_rows = [_flatten_row(row) for row in rows]
    headers = list(flat_rows[0].keys())
    widths = {header: len(header) for header in headers}

    for row in flat_rows:
        for header in headers:
            widths[header] = max(widths[header], len(str(row.get(header, ""))))

    header_line = "  ".join(header.ljust(widths[header]) for header in headers)
    divider = "  ".join("-" * widths[header] for header in headers)
    lines = [header_line, divider]
    for row in flat_rows:
        lines.append("  ".join(str(row.get(header, "")).ljust(widths[header]) for header in headers))
    return "\n".join(lines)


def rows_from_payload(data: Any) -> list[dict[str, Any]]:
    """Best-effort conversion from JSON data to row dictionaries."""

    if isinstance(data, list):
        rows: list[dict[str, Any]] = []
        for item in data:
            if isinstance(item, dict):
                rows.append(item)
            else:
                rows.append({"value": item})
        return rows

    if isinstance(data, dict):
        if "rows" in data and isinstance(data["rows"], list):
            return rows_from_payload(data["rows"])
        return [data]

    return [{"value": data}]


def _flatten_row(row: dict[str, Any]) -> dict[str, Any]:
    """Flatten a nested row for tabular output."""

    flattened: dict[str, Any] = {}
    for key, value in row.items():
        if key == "raw":
            continue
        if isinstance(value, list):
            flattened[key] = ", ".join(str(item) for item in value)
        elif isinstance(value, dict):
            flattened[key] = json.dumps(value, default=str, sort_keys=True)
        elif value is None:
            flattened[key] = ""
        else:
            flattened[key] = value
    return flattened
