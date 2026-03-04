"""Command-line interface for the Glassnode CLI."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from typing import Any

from glassnode_cli import __version__
from glassnode_cli.client import GlassnodeClient, Transport
from glassnode_cli.config import resolve_api_key, resolve_base_url
from glassnode_cli.formatting import emit_csv, emit_json, emit_ndjson, emit_table, rows_from_payload, wrap_error, wrap_success
from glassnode_cli.models import CLIError, RequestPlan, normalize_assets, normalize_metric_summary
from glassnode_cli.planner import build_metric_params, build_request_plan, parse_timestamp


class NonExitingArgumentParser(argparse.ArgumentParser):
    """Argparse variant that raises a structured error instead of exiting."""

    def error(self, message: str) -> None:
        """Raise a structured CLI error."""

        raise CLIError(message, code="INVALID_PARAMS", status=2)


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser."""

    parser = NonExitingArgumentParser(
        prog="glassnode",
        description="Agent-first CLI for the Glassnode API.",
    )
    parser.add_argument("--api-key", help="Glassnode API key. Falls back to GLASSNODE_API_KEY.")
    parser.add_argument("--base-url", help="Override the Glassnode API base URL.")
    parser.add_argument(
        "--format",
        choices=["json", "table", "csv", "ndjson"],
        default="json",
        help="Output format. Errors always emit JSON.",
    )
    parser.add_argument("--pretty", action="store_true", help="Pretty-print JSON output.")
    parser.add_argument("--dry-run", action="store_true", help="Show the planned request without calling the API.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    subparsers = parser.add_subparsers(dest="command", required=True)

    auth = subparsers.add_parser("auth", help="Authentication and connectivity helpers.")
    auth_subparsers = auth.add_subparsers(dest="auth_command", required=True)
    auth_subparsers.add_parser("test", help="Validate connectivity and credentials.")

    assets = subparsers.add_parser("assets", help="Glassnode asset metadata.")
    assets_subparsers = assets.add_subparsers(dest="assets_command", required=True)
    assets_list = assets_subparsers.add_parser("list", help="List supported assets.")
    assets_list.add_argument("--experimental-only", action="store_true", help="Show only experimental assets.")
    assets_list.add_argument("--include-experimental", action="store_true", help="Include experimental assets.")
    assets_list.add_argument("--limit", type=int, help="Limit the number of assets.")

    metrics = subparsers.add_parser("metrics", help="Metric metadata commands.")
    metrics_subparsers = metrics.add_subparsers(dest="metrics_command", required=True)
    metrics_list = metrics_subparsers.add_parser("list", help="List metric metadata.")
    metrics_list.add_argument("--asset", action="append", help="Filter to a supported asset. Repeatable.")
    metrics_list.add_argument("--interval", help="Filter to a supported interval.")
    metrics_list.add_argument("--path-prefix", help="Filter metric paths by prefix.")
    metrics_list.add_argument("--supports-bulk", action="store_true", help="Filter to metrics that support bulk pulls.")
    metrics_list.add_argument("--limit", type=int, help="Limit the number of metrics.")

    metrics_describe = metrics_subparsers.add_parser("describe", help="Describe a metric path.")
    metrics_describe.add_argument("path", help="Metric path, for example market/mvrv.")

    metric = subparsers.add_parser("metric", help="Fetch actual metric data.")
    metric_subparsers = metric.add_subparsers(dest="metric_command", required=True)
    metric_get = metric_subparsers.add_parser("get", help="Fetch a single metric query.")
    _add_metric_arguments(metric_get, allow_window=False)
    metric_bulk = metric_subparsers.add_parser("bulk", help="Fetch a bulk metric query with repeated assets.")
    _add_metric_arguments(metric_bulk, allow_window=True)

    schema = subparsers.add_parser("schema", help="Emit the local command schema.")
    schema.add_argument("--command-name", help="Optional command to focus on.")

    return parser


def _add_metric_arguments(parser: argparse.ArgumentParser, *, allow_window: bool) -> None:
    """Attach shared metric arguments to a parser."""

    parser.add_argument("path", help="Metric path, for example market/mvrv.")
    parser.add_argument("--asset", action="append", required=True, help="Asset symbol or ID. Repeatable.")
    parser.add_argument("--since", help="Unix seconds or ISO-8601 start timestamp.")
    parser.add_argument("--until", help="Unix seconds or ISO-8601 end timestamp.")
    parser.add_argument("--interval", help="Metric interval, for example 10m, 1h, 24h, 1w, or 1month.")
    parser.add_argument("--currency", help="Quote currency, when the metric supports it.")
    parser.add_argument(
        "--timestamp-format",
        choices=["unix", "humanized"],
        help="Request timestamp formatting where supported by the API.",
    )
    parser.add_argument("--param", action="append", default=[], help="Pass a raw query param as key=value.")
    if allow_window:
        parser.add_argument(
            "--window",
            choices=["auto", "none"],
            default="auto",
            help="Automatically chunk bulk requests into allowed time windows.",
        )


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint.

    Args:
        argv: Optional argument list without the program name.

    Returns:
        Process exit code.
    """

    return run_cli(list(argv) if argv is not None else sys.argv[1:])


def run_cli(
    argv: Sequence[str],
    *,
    transport: Transport | None = None,
    stdout: Any | None = None,
    stderr: Any | None = None,
) -> int:
    """Run the CLI with injectable dependencies for tests.

    Args:
        argv: Argument list without the program name.
        transport: Optional transport override.
        stdout: Optional output stream.
        stderr: Optional error stream.

    Returns:
        Process exit code.
    """

    out = stdout or sys.stdout
    err = stderr or sys.stderr
    parser = build_parser()

    try:
        args = parser.parse_args(normalize_global_args(list(argv)))
        client = GlassnodeClient(
            base_url=resolve_base_url(args.base_url),
            api_key=resolve_api_key(args.api_key),
            transport=transport,
        )
        data, meta = dispatch(args, client)
        payload = wrap_success(data, meta)
        rendered = render_output(payload, args.format, args.pretty)
        print(rendered, file=out)
        return 0
    except CLIError as exc:
        payload = wrap_error(exc.to_dict())
        print(emit_json(payload, pretty=True), file=out)
        return 1
    except SystemExit as exc:
        return int(exc.code or 0)


def dispatch(args: argparse.Namespace, client: GlassnodeClient) -> tuple[Any, dict[str, Any] | None]:
    """Dispatch to a command handler."""

    if args.command == "auth":
        return handle_auth(args, client), {"command": "auth test"}
    if args.command == "assets":
        return handle_assets(args, client), {"command": "assets list"}
    if args.command == "metrics":
        return handle_metrics(args, client), {"command": f"metrics {args.metrics_command}"}
    if args.command == "metric":
        return handle_metric(args, client), {"command": f"metric {args.metric_command}"}
    if args.command == "schema":
        return handle_schema(args), {"command": "schema"}

    raise CLIError(f"Unknown command: {args.command}", code="INVALID_PARAMS")


def handle_auth(args: argparse.Namespace, client: GlassnodeClient) -> dict[str, Any]:
    """Handle auth commands."""

    if args.auth_command != "test":
        raise CLIError(f"Unknown auth subcommand: {args.auth_command}", code="INVALID_PARAMS")

    client.fetch_assets()
    return {"ok": True, "authenticated": True, "base_url": client.base_url}


def handle_assets(args: argparse.Namespace, client: GlassnodeClient) -> list[dict[str, Any]]:
    """Handle asset commands."""

    if args.assets_command != "list":
        raise CLIError(f"Unknown assets subcommand: {args.assets_command}", code="INVALID_PARAMS")

    assets = normalize_assets(client.fetch_assets())
    if args.experimental_only:
        assets = [asset for asset in assets if asset.get("is_experimental")]
    elif not args.include_experimental:
        assets = [asset for asset in assets if not asset.get("is_experimental")]
    if args.limit is not None:
        assets = assets[: args.limit]
    return assets


def handle_metrics(args: argparse.Namespace, client: GlassnodeClient) -> Any:
    """Handle metric metadata commands."""

    if args.metrics_command == "list":
        metrics = [normalize_metric_summary(item) for item in _coerce_list(client.fetch_metrics())]
        if args.asset:
            wanted_assets = {item.upper() for item in args.asset}
            metrics = [
                metric
                for metric in metrics
                if wanted_assets.intersection({str(asset).upper() for asset in metric.get("assets", [])})
            ]
        if args.interval:
            wanted_interval = args.interval.lower()
            metrics = [
                metric
                for metric in metrics
                if wanted_interval in {str(interval).lower() for interval in metric.get("resolutions", [])}
            ]
        if args.path_prefix:
            metrics = [metric for metric in metrics if str(metric.get("path", "")).startswith(args.path_prefix)]
        if args.supports_bulk:
            metrics = [metric for metric in metrics if metric.get("supports_bulk")]
        if args.limit is not None:
            metrics = metrics[: args.limit]
        return metrics

    if args.metrics_command == "describe":
        raw = client.fetch_metric_metadata(args.path)
        if isinstance(raw, dict):
            return raw
        if isinstance(raw, list) and raw:
            return raw[0]
        return {"path": args.path, "metadata": raw}

    raise CLIError(f"Unknown metrics subcommand: {args.metrics_command}", code="INVALID_PARAMS")


def handle_metric(args: argparse.Namespace, client: GlassnodeClient) -> Any:
    """Handle metric data commands."""

    extra_params = parse_key_values(args.param)
    since = parse_timestamp(args.since)
    until = parse_timestamp(args.until)
    path = args.path
    bulk = args.metric_command == "bulk"
    chunk_windows = getattr(args, "window", "none") == "auto"

    base_params = build_metric_params(
        assets=args.asset,
        since=since,
        until=until,
        interval=args.interval,
        currency=args.currency,
        timestamp_format=args.timestamp_format,
        extra_params=extra_params,
    )

    plan = build_request_plan(
        path=path,
        bulk=bulk,
        base_params=base_params,
        interval=args.interval,
        since=since,
        until=until,
        chunk_windows=chunk_windows,
    )
    if args.dry_run:
        return request_plan_to_dict(plan)

    if plan.windows and len(plan.windows) > 1:
        return execute_chunked_metric(plan, client)

    return client.fetch_metric(path, base_params)


def request_plan_to_dict(plan: RequestPlan) -> dict[str, Any]:
    """Convert a request plan to a serializable object."""

    return {
        "endpoint": plan.endpoint,
        "params": plan.params,
        "windows": [{"since": window.since, "until": window.until} for window in plan.windows],
        "metadata": plan.metadata,
    }


def execute_chunked_metric(plan: RequestPlan, client: GlassnodeClient) -> dict[str, Any]:
    """Execute a chunked metric plan and aggregate the results."""

    merged_rows: list[dict[str, Any]] = []
    window_summaries: list[dict[str, int]] = []
    path = plan.endpoint.removeprefix("/v1/metrics/")

    for window in plan.windows:
        window_params = dict(plan.params)
        window_params["s"] = window.since
        window_params["u"] = window.until
        payload = client.fetch_metric(path, window_params)
        rows = rows_from_payload(payload)
        for row in rows:
            row.setdefault("_window_since", window.since)
            row.setdefault("_window_until", window.until)
        merged_rows.extend(rows)
        window_summaries.append({"since": window.since, "until": window.until, "rows": len(rows)})

    return {
        "rows": merged_rows,
        "windows": window_summaries,
        "request": request_plan_to_dict(plan),
    }


def handle_schema(args: argparse.Namespace) -> dict[str, Any]:
    """Emit the local command schema."""

    schema = {
        "name": "glassnode",
        "version": __version__,
        "output": {
            "default_format": "json",
            "success": {"success": True, "data": "<payload>", "meta": "<optional>"},
            "error": {"success": False, "error": "<message>", "code": "<error_code>", "status": 401},
        },
        "agent_notes": [
            "Use --fields-like filtering client-side after fetch when upstream does not support field selection.",
            "Use --dry-run to inspect the exact request plan before spending credits.",
            "Use metric bulk with --window auto for long time ranges.",
            "Prefer JSON for automation. Table and CSV are operator views.",
        ],
        "docs": {
            "readme": "README.md",
            "examples": "docs/EXAMPLES.md",
            "implementation_plan": "docs/IMPLEMENTATION_PLAN.md",
        },
        "commands": {
            "auth test": {"description": "Validate connectivity and credentials."},
            "assets list": {
                "description": "List supported assets.",
                "flags": ["--experimental-only", "--include-experimental", "--limit"],
            },
            "metrics list": {
                "description": "List metric metadata from /v1/metadata/metrics.",
                "flags": ["--asset", "--interval", "--path-prefix", "--supports-bulk", "--limit"],
            },
            "metrics describe": {
                "description": "Describe one metric via /v1/metadata/metric.",
                "args": ["path"],
            },
            "metric get": {
                "description": "Fetch one metric query.",
                "args": ["path"],
                "flags": ["--asset", "--since", "--until", "--interval", "--currency", "--timestamp-format", "--param"],
            },
            "metric bulk": {
                "description": "Fetch one metric with repeated assets and automatic window chunking.",
                "args": ["path"],
                "flags": [
                    "--asset",
                    "--since",
                    "--until",
                    "--interval",
                    "--currency",
                    "--timestamp-format",
                    "--param",
                    "--window",
                ],
            },
            "schema": {"description": "Emit this local schema."},
        },
    }

    if args.command_name:
        command = schema["commands"].get(args.command_name)
        if not command:
            raise CLIError(f"Unknown schema command: {args.command_name}", code="NOT_FOUND", status=404)
        return {"command": args.command_name, "schema": command}
    return schema


def parse_key_values(items: Sequence[str]) -> dict[str, str]:
    """Parse repeated key=value arguments."""

    parsed: dict[str, str] = {}
    for item in items:
        if "=" not in item:
            raise CLIError(f"Invalid --param value: {item}. Expected key=value.", code="INVALID_PARAMS")
        key, value = item.split("=", 1)
        if not key:
            raise CLIError(f"Invalid --param value: {item}. Key cannot be empty.", code="INVALID_PARAMS")
        parsed[key] = value
    return parsed


def normalize_global_args(argv: list[str]) -> list[str]:
    """Allow global flags before or after subcommands.

    Args:
        argv: Raw argv without the program name.

    Returns:
        A reordered argv where supported global flags are moved to the front.
    """

    value_flags = {"--api-key", "--base-url", "--format"}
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
    """Render a payload to the selected output format."""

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


def _coerce_list(payload: Any) -> list[Any]:
    """Normalize non-list payloads into a list."""

    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and "data" in payload and isinstance(payload["data"], list):
        return payload["data"]
    return [payload]
