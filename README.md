# Glassnode CLI

Agent-first command-line interface for the [Glassnode API](https://docs.glassnode.com/).

This project is built for automation first:

- JSON is the default output format
- successful responses use a stable wrapper: `{"success": true, "data": ..., "meta": ...}`
- failures use a stable wrapper: `{"success": false, "error": "...", "code": "...", "status": 401}`
- `--dry-run` shows the exact request plan before you spend credits
- `metric bulk` can auto-chunk long time ranges into valid windows
- `call` provides a generic endpoint primitive for agents
- `cache` manages local metadata caching with TTL controls

The CLI is metadata-driven:

- `assets list` maps to `/v1/metadata/assets`
- `metrics list` maps to `/v1/metadata/metrics`
- `metrics describe` maps to `/v1/metadata/metric`
- `metric get` and `metric bulk` map to `/v1/metrics/<path>`

## Why This Shape

Glassnode is a large read-only metrics surface. A practical CLI should not hardcode hundreds of bespoke commands.
Instead, this CLI treats the metric path as data and uses metadata endpoints to discover what exists.

That makes it easier for agents to:

- discover available metrics
- validate paths before querying
- build generic wrappers
- keep pace with API growth without rebuilding the command tree every time

## Install

### Local development

```bash
uv run python -m glassnode_cli --help
```

### Editable install

```bash
uv run pip install -e .
glassnode --help
```

## Authentication

Set an API key in one of these places:

1. `--api-key ...`
2. `GLASSNODE_API_KEY`
3. `~/.glassnode/config.json`

Example config:

```json
{
  "api_key": "your-key",
  "base_url": "https://api.glassnode.com"
}
```

## Commands

```bash
glassnode auth test
glassnode assets list
glassnode metrics list
glassnode metrics describe market/mvrv
glassnode metric get market/mvrv --asset BTC --interval 24h
glassnode metric bulk market/mvrv --asset BTC --asset ETH --interval 24h --since 2025-01-01 --until 2025-03-01
glassnode schema
glassnode schema endpoint /v1/metrics/market/mvrv
glassnode schema metric market/mvrv
glassnode call /v1/metadata/metrics --params '{"limit": 10}'
glassnode cache status
glassnode cache refresh
glassnode cache clear
```

## Output Modes

Default output is JSON:

```bash
glassnode metrics list --api-key "$GLASSNODE_API_KEY"
```

Pretty JSON:

```bash
glassnode --pretty metrics describe market/mvrv
```

Operator-focused views:

```bash
glassnode --format table metrics list --supports-bulk --limit 10
glassnode --format csv metrics list --asset BTC --limit 25
glassnode --format ndjson metric get market/mvrv --asset BTC --interval 24h
```

Errors always emit JSON so agents can parse them reliably even if `--format table` or `--format csv` was requested.

## Dry Run And Planning

Use `--dry-run` to inspect the request:

```bash
glassnode --dry-run metric bulk market/mvrv \
  --asset BTC \
  --asset ETH \
  --interval 24h \
  --since 2025-01-01 \
  --until 2025-03-15
```

This returns:

- the resolved endpoint
- normalized query params
- computed chunk windows
- metadata about whether the request is chunked

This is especially useful for agent planners and cost control.

## Cache

Discovery metadata is cached under `~/.glassnode/metadata_cache.json`.

```bash
glassnode cache status
glassnode cache refresh --api-key "$GLASSNODE_API_KEY"
glassnode --cache-ttl 300 metrics list
```

## Agent Usage

The intended agent loop is:

1. Call `glassnode schema` to inspect the command contract.
2. Use `glassnode schema endpoint ...` or `glassnode schema metric ...` before constructing calls.
3. Call `glassnode metrics list` or `glassnode metrics describe <path>` to discover valid metrics.
4. Use `glassnode --dry-run metric ...` or `glassnode --dry-run call ...` to verify the exact query.
5. Execute the actual `metric get`, `metric bulk`, or `call` command.

The README stays intentionally compact. The larger automation cookbook lives here:

- [Agent Examples](docs/EXAMPLES.md)
- [Implementation Plan](docs/IMPLEMENTATION_PLAN.md)
- [Rewrite Plan](docs/REWRITE_PLAN.md)

## Development

Run tests:

```bash
uv run pytest
```

Run the module directly:

```bash
uv run python -m glassnode_cli schema --pretty
```
