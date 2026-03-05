"""Utility helpers shared by CLI command handlers."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from glassnode_cli.formatting import emit_csv, emit_json, emit_ndjson, emit_table, rows_from_payload
from glassnode_cli.models import CLIError


def parse_key_values(items: Sequence[str]) -> dict[str, str]:
    """Parse repeated key=value arguments.

    Args:
        items: Repeated CLI values.

    Returns:
        Parsed dictionary.
    """

    parsed: dict[str, str] = {}
    for item in items:
        if "=" not in item:
            raise CLIError(f"Invalid --param value: {item}. Expected key=value.", code="INVALID_PARAMS")
        key, value = item.split("=", 1)
        if not key:
            raise CLIError(f"Invalid --param value: {item}. Key cannot be empty.", code="INVALID_PARAMS")
        parsed[key] = value
    return parsed


def parse_json_object(raw: str, *, flag_name: str) -> dict[str, Any]:
    """Parse a JSON object string used by command flags.

    Args:
        raw: Raw JSON text.
        flag_name: Source flag name for error messages.

    Returns:
        Parsed dictionary object.
    """

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CLIError(f"Invalid JSON for {flag_name}: {exc.msg}.", code="INVALID_PARAMS") from exc
    if not isinstance(parsed, dict):
        raise CLIError(f"Invalid JSON for {flag_name}: expected a JSON object.", code="INVALID_PARAMS")
    return parsed


def normalize_global_args(argv: list[str]) -> list[str]:
    """Allow global flags before or after subcommands.

    Args:
        argv: Raw argv without the program name.

    Returns:
        A reordered argv where supported global flags are moved to the front.
    """

    value_flags = {"--api-key", "--base-url", "--format", "--cache-ttl"}
    boolean_flags = {"--pretty", "--dry-run", "--version"}
    extracted: list[str] = []
    remaining: list[str] = []

    index = 0
    while index < len(argv):
        token = argv[index]
        if token in boolean_flags:
            extracted.append(token)
            index += 1
            continue
        if token in value_flags:
            if index + 1 >= len(argv):
                raise CLIError(f"Missing value for {token}.", code="INVALID_PARAMS", status=2)
            extracted.extend([token, argv[index + 1]])
            index += 2
            continue
        remaining.append(token)
        index += 1

    return extracted + remaining


def render_output(payload: dict[str, Any], output_format: str, pretty: bool) -> str:
    """Render a payload to the selected output format.

    Args:
        payload: Success or failure response envelope.
        output_format: Requested output format.
        pretty: Whether to pretty-print JSON.

    Returns:
        Rendered output text.
    """

    if not payload.get("success", False):
        return emit_json(payload, pretty=True)

    data = payload["data"]
    if output_format == "json":
        return emit_json(payload, pretty=pretty)

    rows = rows_from_payload(data)
    if output_format == "table":
        return emit_table(rows)
    if output_format == "csv":
        return emit_csv(rows)
    if output_format == "ndjson":
        return emit_ndjson(rows)

    raise CLIError(f"Unsupported output format: {output_format}", code="INVALID_PARAMS")


def coerce_list(payload: Any) -> list[Any]:
    """Normalize non-list payloads into a list."""

    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and "data" in payload and isinstance(payload["data"], list):
        return payload["data"]
    return [payload]
