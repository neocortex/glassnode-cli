# Agent Examples

This file is the long-form cookbook for AI agents and automation systems.

The main README stays compact on purpose. Use this file when building wrappers, workflows, or autonomous jobs.

## Core Discovery Flow

Inspect the local command contract:

```bash
glassnode schema
glassnode schema --command-name "metric bulk"
glassnode schema endpoint /v1/metrics/market/mvrv
glassnode schema metric market/mvrv
```

List all metric metadata:

```bash
glassnode metrics list
glassnode metrics list --asset BTC
glassnode metrics list --supports-bulk
glassnode metrics list --path-prefix market/
```

Describe a single metric:

```bash
glassnode metrics describe market/mvrv
glassnode --pretty metrics describe market/price_usd_close
```

## Asset Discovery

List stable asset metadata:

```bash
glassnode assets list
glassnode assets list --limit 25
```

Show only experimental assets:

```bash
glassnode assets list --experimental-only
```

Include experimental assets in the default list:

```bash
glassnode assets list --include-experimental
```

## Single Metric Pulls

Basic metric fetch:

```bash
glassnode metric get market/mvrv --asset BTC
```

Specific interval:

```bash
glassnode metric get market/mvrv --asset BTC --interval 24h
glassnode metric get market/mvrv --asset BTC --interval 1h
```

Time-bounded:

```bash
glassnode metric get market/mvrv \
  --asset BTC \
  --interval 24h \
  --since 2025-01-01 \
  --until 2025-02-01
```

Explicit unix timestamps:

```bash
glassnode metric get market/mvrv \
  --asset BTC \
  --interval 24h \
  --since 1735689600 \
  --until 1738368000
```

Currency selection:

```bash
glassnode metric get market/price_usd_close --asset BTC --currency USD
glassnode metric get market/price_usd_close --asset BTC --currency EUR
```

Raw param passthrough:

```bash
glassnode metric get addresses/active_count \
  --asset BTC \
  --interval 24h \
  --param f=JSON
```

## Bulk Metric Pulls

Multi-asset pull:

```bash
glassnode metric bulk market/mvrv \
  --asset BTC \
  --asset ETH \
  --interval 24h
```

Multi-asset pull over a larger range:

```bash
glassnode metric bulk market/mvrv \
  --asset BTC \
  --asset ETH \
  --interval 24h \
  --since 2025-01-01 \
  --until 2025-03-15
```

Disable auto window chunking:

```bash
glassnode metric bulk market/mvrv \
  --asset BTC \
  --asset ETH \
  --interval 24h \
  --since 2025-01-01 \
  --until 2025-03-15 \
  --window none
```

Dry-run the bulk plan before execution:

```bash
glassnode --dry-run metric bulk market/mvrv \
  --asset BTC \
  --asset ETH \
  --interval 24h \
  --since 2025-01-01 \
  --until 2025-03-15
```

## Generic Endpoint Calls

Read any GET endpoint through one uniform command:

```bash
glassnode call /v1/metadata/metrics --params '{"limit": 10}'
glassnode call /v1/metrics/market/mvrv --params '{"a": ["BTC"], "i": "24h"}'
```

Dry-run first:

```bash
glassnode --dry-run call /v1/metrics/market/mvrv --params '{"a": ["BTC"], "i": "24h"}'
```

## Metadata Cache

Inspect and manage local metadata cache:

```bash
glassnode cache status
glassnode cache refresh
glassnode cache clear
glassnode --cache-ttl 300 metrics list
```

## Agent Patterns

### Pattern: Discover, validate, execute

```bash
glassnode schema --command-name "metric get"
glassnode metrics describe market/mvrv
glassnode --dry-run metric get market/mvrv --asset BTC --interval 24h --since 2025-01-01
glassnode metric get market/mvrv --asset BTC --interval 24h --since 2025-01-01
```

### Pattern: Build a metric inventory

```bash
glassnode --format csv metrics list --supports-bulk > glassnode_metrics.csv
glassnode --format ndjson metrics list --asset BTC > glassnode_metrics_btc.ndjson
```

### Pattern: Stable JSON contract

Success:

```json
{"success":true,"data":[{"t":1735689600,"v":2.1}],"meta":{"command":"metric get"}}
```

Error:

```json
{"success":false,"error":"Missing API key. Set GLASSNODE_API_KEY, pass --api-key, or store it in ~/.glassnode/config.json.","code":"UNAUTHORIZED","status":401}
```

### Pattern: Operator inspection with table output

```bash
glassnode --format table metrics list --supports-bulk --limit 15
glassnode --format table assets list --include-experimental
```

### Pattern: Stream into another program

```bash
glassnode --format ndjson metric get market/mvrv --asset BTC --interval 24h \
  | jq -c '.v'
```

### Pattern: Wrap in Python

```python
import json
import subprocess

cmd = [
    "glassnode",
    "metric",
    "get",
    "market/mvrv",
    "--asset",
    "BTC",
    "--interval",
    "24h",
]
result = subprocess.run(cmd, capture_output=True, text=True, check=False)
payload = json.loads(result.stdout)
if not payload["success"]:
    raise RuntimeError(payload["error"])
rows = payload["data"]
```

### Pattern: Wrap in shell with dry-run guard

```bash
PLAN=$(glassnode --dry-run metric bulk market/mvrv \
  --asset BTC \
  --asset ETH \
  --interval 24h \
  --since 2025-01-01 \
  --until 2025-03-15)

echo "$PLAN" | jq .

glassnode metric bulk market/mvrv \
  --asset BTC \
  --asset ETH \
  --interval 24h \
  --since 2025-01-01 \
  --until 2025-03-15
```

## Notes For Agent Authors

- Prefer `schema` over parsing `--help` for tool discovery.
- Prefer `--dry-run` before expensive or wide pulls.
- Prefer `metric bulk` when you need repeated assets and aligned ranges.
- Prefer JSON in autonomous systems. Use table or CSV only for human review layers.
- Treat `--param` as an escape hatch for new upstream query parameters not yet promoted into first-class flags.
