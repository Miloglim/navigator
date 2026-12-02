"""MCP tool contracts and read-only dispatch for Navigator."""
from __future__ import annotations

import json


RATE_SEARCH_SCHEMA = {
    "type": "object",
    "properties": {
        "origin": {"type": "string", "description": "Origin port or port group; comma-separated, max 3"},
        "destination": {"type": "string", "description": "Destination port or port group; comma-separated, max 3"},
        "carrier": {"type": "string", "description": "Carrier code(s), comma-separated"},
        "container_type": {"type": "string", "description": "Container type(s), comma-separated"},
        "trade_lane": {"type": "string", "description": "Trade lane name or code"},
        "keyword": {"type": "string", "description": "Free-text keyword"},
        "valid_on": {"type": "string", "description": "ISO date YYYY-MM-DD"},
        "valid_since": {"type": "string", "description": "ISO date YYYY-MM-DD"},
        "updated_since": {"type": "string", "description": "ISO date or date-time"},
        "include_expired": {"type": "boolean"},
        "sort": {"type": "string", "enum": ["price", "price_20gp", "price_40gp", "price_40hq", "price_40nor", "price_45hq", "etd", "validity", "updated_at"]},
        "direction": {"type": "string", "enum": ["asc", "desc"]},
        "cursor": {"type": "integer", "minimum": 0},
        "limit": {"type": "integer", "minimum": 1, "maximum": 100},
    },
    "additionalProperties": False,
}


TOOLS = (
    {
        "name": "navigator_rates_search",
        "description": "Search current published Navigator freight rates with filters and pagination.",
        "inputSchema": RATE_SEARCH_SCHEMA,
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "navigator_rate_detail",
        "description": "Read one published Navigator rate by rate_id.",
        "inputSchema": {"type": "object", "required": ["rate_id"],
                        "properties": {"rate_id": {"type": "string"}}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "navigator_rate_changes",
        "description": "List published rate changes since a cursor or timestamp.",
        "inputSchema": {"type": "object", "properties": {
            "updated_since": {"type": "string"}, "cursor": {"type": "integer", "minimum": 0},
            "limit": {"type": "integer", "minimum": 1, "maximum": 100}},
            "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "navigator_rate_facets",
        "description": "List values available for a rate facet.",
        "inputSchema": {"type": "object", "properties": {
            "dimension": {"type": "string", "enum": ["trade_lane", "origin", "destination", "carrier", "container_type"]}},
            "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "navigator_master_search",
        "description": "Search Navigator ports, carriers or port groups.",
        "inputSchema": {"type": "object", "properties": {
            "kind": {"type": "string", "enum": ["ports", "carriers", "port_groups", "all"], "default": "all"},
            "q": {"type": "string"}, "limit": {"type": "integer", "minimum": 1, "maximum": 200}},
            "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "navigator_pending_list",
        "description": "List pending review records for analysis.",
        "inputSchema": {"type": "object", "properties": {
            "limit": {"type": "integer", "minimum": 1, "maximum": 200},
            "offset": {"type": "integer", "minimum": 0},
            "kind": {"type": "string", "enum": ["rates", "space"]}},
            "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
)


def _filter_rows(data, kind: str, query: str, limit: int):
    q = str(query or "").strip().casefold()
    if kind == "all":
        return data
    rows = data.get(kind) if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return []
    if q:
        rows = [row for row in rows if q in json.dumps(row, ensure_ascii=False).casefold()]
    return rows[:limit]


def call_tool(client, name: str, arguments: dict):
    arguments = arguments if isinstance(arguments, dict) else {}
    if name == "navigator_rates_search":
        return client.rates_search(**arguments)
    if name == "navigator_rate_detail":
        return client.rate_detail(arguments.get("rate_id") or "")
    if name == "navigator_rate_changes":
        return client.rate_changes(**arguments)
    if name == "navigator_rate_facets":
        return client.rate_facets(arguments.get("dimension") or "")
    if name == "navigator_master_search":
        data = client.master(full=True)
        return _filter_rows(data, arguments.get("kind") or "all", arguments.get("q") or "",
                            int(arguments.get("limit") or 100))
    if name == "navigator_pending_list":
        return client.pending(**arguments)
    raise ValueError("Unknown Navigator tool: " + str(name))

