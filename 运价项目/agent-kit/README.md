# Navigator MCP

`navigator-mcp` exposes the read-only Navigator Agent API to MCP-compatible
agents. It uses the standard library only and talks to Navigator over HTTPS.

## Configure

```bash
export NAVIGATOR_BASE_URL="https://pro-22125.iyunquna.com"
export NAVIGATOR_API_TOKEN="nav_sec_..."
```

The token must be created in Navigator account settings with at least
`rates:read`, `master:read` and `pending:read`.

## Run

```bash
python -m navigator_mcp
```

The server speaks MCP JSON-RPC over stdio. It exposes:

- `navigator_rates_search`
- `navigator_rate_detail`
- `navigator_rate_changes`
- `navigator_rate_facets`
- `navigator_master_search`
- `navigator_pending_list`

No browser cookie is used and no write operation is exposed in this P0 server.

