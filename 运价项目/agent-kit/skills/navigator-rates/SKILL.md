---
name: navigator-rates
description: Query and analyze Navigator freight rates, port/carrier master data, rate changes and pending records through the Navigator Agent API. Use for rate lookup, route comparison, price-change review and data-quality checks when the user explicitly asks about Navigator or 运价库 data. Do not use for unrelated web research.
metadata:
  short-description: Query and analyze Navigator freight rates
---

# Navigator Rates

Use Navigator as the source of truth. Return exact values and provenance; never
invent a rate, carrier, port, validity date or free time.

## Connection

Prefer the `navigator_*` MCP tools when available. If MCP is unavailable, run
the bundled CLI:

```bash
python scripts/navigator.py rates --origin Shanghai --destination Santos --container-type 40HQ
```

Configuration is read from:

- `NAVIGATOR_BASE_URL` (default `http://127.0.0.1:8795`)
- `NAVIGATOR_API_TOKEN`, or `NAVIGATOR_TOKEN_FILE`

Never print the token, put it in a repository, or ask the user to paste it into
chat. A missing or invalid token is an authentication issue, not an empty rate
result.

## Read Workflow

1. Normalize the route, carrier, container type and effective date.
2. Use `facets` when the user is unsure of a carrier, port or trade lane.
3. Query `rates` with the narrowest filters and `limit` no larger than needed.
4. For comparison, group by origin, destination, carrier and container type.
   Keep currency and validity attached to every price.
5. Use `rate_detail` for one published rate and `changes` for recent updates.
6. Use `master` to resolve a port/carrier name, and `pending` only when the user
   asks about records awaiting review.

Report:

- exact price and currency
- carrier, origin, destination and container type
- validity and update time
- missing or ambiguous fields
- whether the result came from rates, master data or pending records

The CLI and P0 MCP surface are read-only. Do not attempt approvals, master-data
writes or Trace writes.

## Commands

```bash
python scripts/navigator.py rates --origin Shanghai --destination Santos --limit 20
python scripts/navigator.py detail --rate-id frt_123
python scripts/navigator.py changes --updated-since 2026-12-01 --limit 50
python scripts/navigator.py facets --dimension carrier
python scripts/navigator.py master --kind ports --q Yangzhou
python scripts/navigator.py pending --limit 20
```

All commands return JSON on stdout. On a non-zero exit status, report the API
error and do not substitute guessed data.

