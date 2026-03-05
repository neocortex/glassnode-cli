"""Command-line interface for the Glassnode CLI."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from typing import Any

from glassnode_cli import __version__
from glassnode_cli.cache import (
    DEFAULT_CACHE_TTL_SECONDS,
    cache_status,
    clear_cache,
    get_cached_value,
    set_cached_value,
)
from glassnode_cli.client import GlassnodeClient, Transport
from glassnode_cli.cli_utils import (
    coerce_list,
    normalize_global_args,
    parse_json_object,
    parse_key_values,
    render_output,
)
from glassnode_cli.config import resolve_api_key, resolve_base_url
from glassnode_cli.formatting import emit_json, rows_from_payload, wrap_error, wrap_success
from glassnode_cli.models import CLIError, RequestPlan, normalize_assets, normalize_metric_summary
from glassnode_cli.planner import build_metric_params, build_request_plan, parse_timestamp
from glassnode_cli.schema_contract import build_command_schema, build_endpoint_schema, build_metric_schema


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
    parser.add_argument(
        "--cache-ttl",
        type=int,
        default=DEFAULT_CACHE_TTL_SECONDS,
        help="Metadata cache TTL in seconds for discovery endpoints.",
    )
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
    metrics_list.add_argument(
        "--supports-bulk",
        action="store_true",
        help="Filter to metrics that support bulk pulls.",
    )
    metrics_list.add_argument("--limit", type=int, help="Limit the number of metrics.")

    metrics_describe = metrics_subparsers.add_parser("describe", help="Describe a metric path.")
    metrics_describe.add_argument("path", help="Metric path, for example market/mvrv.")

    metric = subparsers.add_parser("metric", help="Fetch actual metric data.")
    metric_subparsers = metric.add_subparsers(dest="metric_command", required=True)
    metric_get = metric_subparsers.add_parser("get", help="Fetch a single metric query.")
    _add_metric_arguments(metric_get, allow_window=False)
    metric_bulk = metric_subparsers.add_parser("bulk", help="Fetch a bulk metric query with repeated assets.")
    _add_metric_arguments(metric_bulk, allow_window=True)

    call = subparsers.add_parser("call", help="Execute a generic GET call against an API endpoint.")
    call.add_argument("endpoint", help="Endpoint path beginning with /, for example /v1/metadata/metrics.")
    call.add_argument("--params", default="{}", help="JSON object of query parameters.")
    call.add_argument("--public", action="store_true", help="Skip API key enforcement for public endpoints.")

    cache = subparsers.add_parser("cache", help="Manage local metadata cache.")
    cache_subparsers = cache.add_subparsers(dest="cache_command", required=True)
    cache_subparsers.add_parser("status", help="Show metadata cache status.")
    cache_subparsers.add_parser("refresh", help="Refresh assets and metrics metadata cache.")
    cache_subparsers.add_parser("clear", help="Delete the metadata cache file.")

    schema = subparsers.add_parser("schema", help="Emit the local command schema.")
    schema.add_argument("--command-name", help="Optional command to focus on (legacy shortcut for schema command).")
    schema_subparsers = schema.add_subparsers(dest="schema_command")
    schema_command = schema_subparsers.add_parser(
        "command",
        help="Inspect command schema.",
    )
    schema_command.add_argument("--command-name", required=True, help="Command to focus on.")
    schema_endpoint = schema_subparsers.add_parser("endpoint", help="Inspect one endpoint contract.")
    schema_endpoint.add_argument("endpoint", help="Endpoint path, for example /v1/metrics/market/mvrv.")
    schema_metric = schema_subparsers.add_parser("metric", help="Inspect one metric contract.")
    schema_metric.add_argument("path", help="Metric path, for example market/mvrv.")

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
    if args.command == "call":
        return handle_call(args, client), {"command": "call"}
    if args.command == "cache":
        return handle_cache(args, client), {"command": f"cache {args.cache_command}"}
    if args.command == "schema":
        return handle_schema(args, client), {"command": "schema"}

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

    assets = normalize_assets(fetch_cached_assets(client, ttl_seconds=args.cache_ttl))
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
        metrics = [
            normalize_metric_summary(item)
            for item in coerce_list(fetch_cached_metrics(client, ttl_seconds=args.cache_ttl))
        ]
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


def handle_call(args: argparse.Namespace, client: GlassnodeClient) -> Any:
    """Handle generic endpoint calls."""

    params = parse_json_object(args.params, flag_name="--params")
    endpoint = args.endpoint if args.endpoint.startswith("/") else f"/{args.endpoint}"
    if args.dry_run:
        return {"endpoint": endpoint, "method": "GET", "params": params, "requires_key": not args.public}
    return client.get(endpoint, params=params, requires_key=not args.public)


def handle_cache(args: argparse.Namespace, client: GlassnodeClient) -> dict[str, Any]:
    """Handle cache subcommands."""

    if args.cache_command == "status":
        return cache_status(ttl_seconds=args.cache_ttl)
    if args.cache_command == "clear":
        removed = clear_cache()
        return {"cleared": removed}
    if args.cache_command == "refresh":
        assets = client.fetch_assets()
        metrics = client.fetch_metrics()
        assets_meta = set_cached_value("assets", assets)
        metrics_meta = set_cached_value("metrics", metrics)
        return {
            "refreshed": True,
            "assets": {"rows": len(normalize_assets(assets)), **assets_meta},
            "metrics": {"rows": len(coerce_list(metrics)), **metrics_meta},
        }

    raise CLIError(f"Unknown cache subcommand: {args.cache_command}", code="INVALID_PARAMS")


def handle_schema(args: argparse.Namespace, client: GlassnodeClient) -> dict[str, Any]:
    """Emit command, endpoint, or metric schemas."""

    schema_command_name = args.command_name
    if args.schema_command == "command":
        schema_command_name = args.command_name or getattr(args, "command_name", None)

    if args.schema_command == "endpoint":
        metrics = fetch_cached_metrics(client, ttl_seconds=args.cache_ttl)
        return build_endpoint_schema(args.endpoint, metrics_payload=metrics)
    if args.schema_command == "metric":
        metadata = client.fetch_metric_metadata(args.path)
        return build_metric_schema(args.path, metadata)

    schema = build_command_schema(__version__)
    if schema_command_name:
        command = schema["commands"].get(schema_command_name)
        if not command:
            raise CLIError(f"Unknown schema command: {schema_command_name}", code="NOT_FOUND", status=404)
        return {"command": schema_command_name, "schema": command}
    return schema


def fetch_cached_assets(client: GlassnodeClient, *, ttl_seconds: int) -> Any:
    """Load assets from cache or fetch from upstream."""

    ensure_authenticated(client)
    cached, _ = get_cached_value("assets", ttl_seconds=ttl_seconds)
    if cached is not None:
        return cached
    assets = client.fetch_assets()
    set_cached_value("assets", assets)
    return assets


def fetch_cached_metrics(client: GlassnodeClient, *, ttl_seconds: int) -> Any:
    """Load metrics from cache or fetch from upstream."""

    ensure_authenticated(client)
    cached, _ = get_cached_value("metrics", ttl_seconds=ttl_seconds)
    if cached is not None:
        return cached
    metrics = client.fetch_metrics()
    set_cached_value("metrics", metrics)
    return metrics


def ensure_authenticated(client: GlassnodeClient) -> None:
    """Ensure auth-required commands fail consistently when no API key is set."""

    if client.api_key:
        return
    raise CLIError(
        "Missing API key. Set GLASSNODE_API_KEY, pass --api-key, or store it in ~/.glassnode/config.json.",
        code="UNAUTHORIZED",
        status=401,
    )
