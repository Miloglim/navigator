# Navigator Agent Kit

Navigator exposes a read-first Agent API for external agents.

## Components

- `运价项目/agent-kit/navigator_mcp`: dependency-free MCP server (stdio).
- `运价项目/agent-kit/skills/navigator-rates`: installable Agent Skill with a standalone CLI fallback.
- `GET /api/agent/v1/openapi.json`: unified OpenAPI for Partner rate and Agent APIs.

## Configure

```bash
export NAVIGATOR_BASE_URL="https://pro-22125.iyunquna.com"
export NAVIGATOR_API_TOKEN="nav_sec_..."
```

Or point `NAVIGATOR_TOKEN_FILE` at a protected local file. Never commit the token.

## MCP

```bash
cd 运价项目/agent-kit
python -m navigator_mcp
```

Tools are read-only in P0:

- `navigator_rates_search`
- `navigator_rate_detail`
- `navigator_rate_changes`
- `navigator_rate_facets`
- `navigator_master_search`
- `navigator_pending_list`

## Skill

Install `skills/navigator-rates` into the agent's skill directory. The skill
prefers MCP tools and falls back to `scripts/navigator.py` when MCP is absent.

Minimum scopes: `rates:read`, `master:read`, `pending:read`. Write scopes are not
exposed by the P0 MCP server or Skill.
