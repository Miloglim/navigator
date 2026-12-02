# Navigator API Reference

Read-only endpoints used by this skill:

- `GET /api/partner/v1/rates`
- `GET /api/partner/v1/rates/{rate_id}`
- `GET /api/partner/v1/rates/changes`
- `GET /api/partner/v1/rates/facets`
- `GET /api/agent/v1/master?full=1`
- `GET /api/agent/v1/pending`

All require `Authorization: Bearer <credential>`.

Minimum scopes:

- `rates:read`
- `master:read`
- `pending:read`

Write endpoints exist in the unified OpenAPI but are intentionally not exposed
by this skill or the P0 MCP server.

