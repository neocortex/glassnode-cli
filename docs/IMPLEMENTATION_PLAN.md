# Implementation Plan

This document explains the design and implementation scope of this Glassnode CLI.

## Goals

1. Make the CLI reliable for agents first.
2. Keep the command tree small and generic.
3. Use Glassnode metadata endpoints as the source of truth for discovery.
4. Preserve a stable JSON contract for both success and failure paths.
5. Add guardrails for rate-limit and credit-sensitive workflows through request planning.

## Product Shape

The CLI is intentionally centered on a few generic verbs:

- `assets list`
- `metrics list`
- `metrics describe`
- `metric get`
- `metric bulk`
- `schema`

This avoids a brittle one-command-per-metric design.

## Why Metadata-Driven

Glassnode exposes a broad and evolving metrics surface. A static command tree would:

- be expensive to maintain
- drift from upstream quickly
- force frequent releases for documentation-only changes

The metadata endpoints are a better control plane:

- `/v1/metadata/assets` for asset discovery
- `/v1/metadata/metrics` for metric discovery
- `/v1/metadata/metric` for per-metric inspection

The concrete query surface remains generic:

- `/v1/metrics/<path>`

## Output Contract

The CLI defaults to JSON because the main use case is agents.

Success wrapper:

```json
{
  "success": true,
  "data": "...",
  "meta": {
    "command": "metric get"
  }
}
```

Error wrapper:

```json
{
  "success": false,
  "error": "Missing API key",
  "code": "UNAUTHORIZED",
  "status": 401
}
```

This is stricter and more scriptable than letting each command invent its own shape.

## Request Planning

The `metric bulk` command uses a request planner that:

1. normalizes friendly flags into Glassnode query params
2. determines whether a time range exceeds known bulk window limits
3. optionally splits the range into smaller windows
4. exposes the exact plan via `--dry-run`

The initial implementation includes chunking rules for:

- `10m`
- `1h`
- `24h` / `1d`
- `1w`
- `1month`

These rules are implemented as a local policy layer and can be extended as upstream guidance changes.

## Internal Modules

- `config.py`
  - config resolution
  - API key and base URL lookup

- `client.py`
  - HTTP transport
  - query encoding
  - response decoding
  - structured upstream error mapping

- `models.py`
  - structured error type
  - request plan models
  - metadata normalization helpers

- `planner.py`
  - timestamp parsing
  - bulk window calculation
  - request plan generation

- `formatting.py`
  - stable JSON wrapper
  - table, CSV, NDJSON rendering

- `cli.py`
  - argument parsing
  - command routing
  - execution path
  - schema output

## Testing Strategy

The test suite is local-only and uses injected transports.

It covers:

- timestamp parsing
- bulk chunking
- client query encoding
- structured error mapping
- formatting modes
- CLI routing and JSON output contract

No live API calls are required for the default test path.

## Deliberate Non-Goals In This Version

This first implementation does not attempt to:

- hardcode every Glassnode metric as a dedicated subcommand
- persist credentials interactively
- auto-discover every possible query param from metadata and promote them to flags
- implement pagination or field filtering policies beyond what the CLI can do locally
- build shell completions

Those can be layered on top without changing the fundamental command contract.

## Likely Next Steps

1. Cache metadata locally with a TTL.
2. Add `metrics search` with client-side fuzzy filtering.
3. Promote more common Glassnode params into first-class flags as patterns stabilize.
4. Expose rate-limit headers and credit estimates in `meta`.
5. Add retry policy for transient 429 and 5xx responses.
