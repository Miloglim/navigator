"""Pure validation and serialization for the customer-facing rate API."""
from __future__ import annotations

import hashlib
import re
import secrets
from datetime import date, datetime
from zoneinfo import ZoneInfo

from core.partner_api_contracts import (
    PARTNER_ADMIN_ACCOUNT,
    PARTNER_API_DEFAULT_LIMIT,
    PARTNER_API_MAX_CURSOR,
    PARTNER_CREDENTIAL_ID_MAX_LENGTH,
    PARTNER_API_MAX_LIMIT,
    PARTNER_API_MAX_RATE_ID_LENGTH,
    PARTNER_API_MAX_UPDATED_SINCE_LENGTH,
    PARTNER_RATE_CHANGES_ROUTE,
    PARTNER_RATE_DETAIL_PREFIX,
    PARTNER_RATE_FACETS_ROUTE,
    PARTNER_RATE_SUGGEST_ROUTE,
    PARTNER_RATES_ROUTE,
    PARTNER_CLIENT_PREFIX,
    PARTNER_CREDENTIAL_ACTIONS,
    PARTNER_API_MAX_CARRIERS,
    PARTNER_API_MAX_CONTAINER_TYPES,
    PARTNER_API_MAX_KEYWORD_LENGTH,
    PARTNER_API_MAX_LANES,
    PARTNER_API_MAX_PORTS,
    PARTNER_CONTAINER_TYPES,
    PARTNER_FACET_DEFAULT_LIMIT,
    PARTNER_FACET_DIMENSIONS,
    PARTNER_FACET_MAX_LIMIT,
    PARTNER_KEY_NAME_MAX_LENGTH,
    PARTNER_SECRET_PREFIX,
    PARTNER_SORT_FIELDS,
    PARTNER_PORT_GROUP_ALIASES,
    PARTNER_PORT_GROUP_LABELS,
    PARTNER_TRADE_LANE_ALIASES,
    PARTNER_TRADE_LANES,
)

CJK_PATTERN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


def has_cjk(value) -> bool:
    return bool(CJK_PATTERN.search(str(value or "")))


def port_label(value) -> str:
    """English label for a port or port-group value; empty when untranslatable."""
    raw = str(value or "").strip()
    if not raw:
        return ""
    if not has_cjk(raw):
        return raw
    return PARTNER_PORT_GROUP_LABELS.get(raw, "")


def secret_digest(secret: str) -> str:
    return hashlib.sha256(str(secret or "").encode("utf-8")).hexdigest()


def new_credential() -> tuple[str, str, str, str]:
    credential_id = "key_" + secrets.token_hex(10)
    client_id = PARTNER_CLIENT_PREFIX + secrets.token_hex(12)
    secret = PARTNER_SECRET_PREFIX + secrets.token_urlsafe(32)
    return credential_id, client_id, secret, secret[:16]


def credential_action(body) -> str:
    if not isinstance(body, dict):
        raise ValueError("request body must be an object")
    action = str(body.get("action") or "").strip().lower()
    if action not in PARTNER_CREDENTIAL_ACTIONS:
        raise ValueError("action must be create or revoke")
    return action


def credential_request(body) -> dict[str, str]:
    if not isinstance(body, dict):
        raise ValueError("请求格式无效")
    action = credential_action(body)
    result = {"action": action}
    if action == "create":
        name = str(body.get("name") or "").strip()
        if not name or len(name) > PARTNER_KEY_NAME_MAX_LENGTH or any(ord(ch) < 32 for ch in name):
            raise ValueError(f"密钥名称须为 1 至 {PARTNER_KEY_NAME_MAX_LENGTH} 个字符")
        result["name"] = name
    if action == "revoke":
        credential_id = str(body.get("credential_id") or "").strip()
        if (not credential_id or len(credential_id) > PARTNER_CREDENTIAL_ID_MAX_LENGTH
                or not re.fullmatch(r"[A-Za-z0-9_-]+", credential_id)):
            raise ValueError("密钥编号无效")
        result["credential_id"] = credential_id
    return result


def bearer_secret(authorization: str) -> str:
    scheme, separator, token = str(authorization or "").partition(" ")
    token = token.strip()
    if not separator or scheme.lower() != "bearer" or not token.startswith(PARTNER_SECRET_PREFIX):
        raise PermissionError("valid partner bearer token required")
    return token


def _cursor(value) -> int:
    try:
        cursor = int(str(value or "0"))
    except (TypeError, ValueError) as error:
        raise ValueError("cursor must be a non-negative integer") from error
    if cursor < 0 or cursor > PARTNER_API_MAX_CURSOR:
        raise ValueError("cursor is out of range")
    return cursor


def _limit(value) -> int:
    try:
        limit = int(str(value or PARTNER_API_DEFAULT_LIMIT))
    except (TypeError, ValueError) as error:
        raise ValueError("limit must be an integer") from error
    if not 1 <= limit <= PARTNER_API_MAX_LIMIT:
        raise ValueError(f"limit must be between 1 and {PARTNER_API_MAX_LIMIT}")
    return limit


def trade_lane(route: str) -> str:
    raw = str(route or "").strip()
    if not raw:
        return ""
    values = [part.strip() for part in re.split(r"[,，;；]", raw) if part.strip()]
    for english, chinese in PARTNER_TRADE_LANES.items():
        targets = [part.strip() for part in re.split(r"[,，;；]", chinese) if part.strip()]
        if any(target in values for target in targets) or raw in targets:
            return english
    return ""


def _multi_values(value, limit: int, label: str) -> list[str]:
    parts = [part.strip() for part in re.split(r"[,，;；]", str(value or "")) if part.strip()]
    unique = list(dict.fromkeys(parts))
    if len(unique) > limit:
        raise ValueError(f"{label} supports at most {limit} values")
    return unique


def _iso_date(value, label: str) -> str:
    try:
        return datetime.strptime(str(value or "").strip(), "%Y-%m-%d").date().isoformat()
    except ValueError as error:
        raise ValueError(f"{label} must be an ISO date YYYY-MM-DD") from error


def _iso_timestamp(value, label: str) -> str:
    text = str(value or "").strip()
    if not text or len(text) > PARTNER_API_MAX_UPDATED_SINCE_LENGTH:
        raise ValueError(f"{label} must be an ISO date or date-time")
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"{label} must be an ISO date or date-time") from error
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)
    return parsed.strftime("%Y-%m-%d %H:%M:%S")


def rate_query(query) -> dict[str, str]:
    result = {
        "limit": str(_limit(query.get("limit"))),
        "offset": str(_cursor(query.get("cursor"))),
        "activity": "false",
    }

    origins = _multi_values(query.get("origin"), PARTNER_API_MAX_PORTS, "origin")
    if origins:
        result["pol"] = ",".join(
            PARTNER_PORT_GROUP_ALIASES.get(value.casefold(), value) for value in origins
        )
    destinations = _multi_values(query.get("destination"), PARTNER_API_MAX_PORTS, "destination")
    if destinations:
        result["pod"] = ",".join(
            PARTNER_PORT_GROUP_ALIASES.get(value.casefold(), value) for value in destinations
        )

    carriers = _multi_values(query.get("carrier"), PARTNER_API_MAX_CARRIERS, "carrier")
    if carriers:
        normalized = []
        for carrier in carriers:
            if has_cjk(carrier) or not re.fullmatch(r"[A-Za-z0-9&./_-]{1,20}", carrier):
                raise ValueError("carrier must use English or an international code")
            normalized.append(carrier.upper())
        result["carrier"] = ",".join(dict.fromkeys(normalized))

    container_types = _multi_values(
        query.get("container_type"), PARTNER_API_MAX_CONTAINER_TYPES, "container_type"
    )
    if container_types:
        normalized = []
        for container_type in container_types:
            canonical = PARTNER_CONTAINER_TYPES.get(container_type.upper().replace(" ", ""))
            if not canonical:
                raise ValueError("unsupported container_type")
            normalized.append(canonical)
        result["ctype"] = ",".join(dict.fromkeys(normalized))

    lanes = _multi_values(query.get("trade_lane"), PARTNER_API_MAX_LANES, "trade_lane")
    if lanes:
        tokens = []
        for raw_lane in lanes:
            code = PARTNER_TRADE_LANE_ALIASES.get(raw_lane, raw_lane.upper())
            if code == "OTHER":
                tokens.append("OTHER")
                continue
            chinese = PARTNER_TRADE_LANES.get(code)
            if not chinese:
                raise ValueError("unsupported trade_lane")
            tokens.extend(part.strip() for part in re.split(r"[,，;；]", chinese) if part.strip())
        result["route"] = ",".join(dict.fromkeys(tokens))

    valid_on = str(query.get("valid_on") or "").strip()
    if valid_on:
        result["valid"] = _iso_date(valid_on, "valid_on")
    valid_since = str(query.get("valid_since") or "").strip()
    if valid_since:
        result["valid_since"] = _iso_date(valid_since, "valid_since")

    include_expired = str(query.get("include_expired") or "").strip().lower()
    if include_expired:
        if include_expired in {"1", "true", "yes"}:
            result["include_expired"] = "1"
        elif include_expired not in {"0", "false", "no"}:
            raise ValueError("include_expired must be 1 or 0")

    updated_since = str(query.get("updated_since") or "").strip()
    if updated_since:
        result["updated_since"] = _iso_timestamp(updated_since, "updated_since")

    keyword = str(query.get("keyword") or query.get("q") or "").strip()
    if keyword:
        if len(keyword) > PARTNER_API_MAX_KEYWORD_LENGTH or any(ord(ch) < 32 for ch in keyword):
            raise ValueError(
                f"keyword must be 1 to {PARTNER_API_MAX_KEYWORD_LENGTH} printable characters"
            )
        result["q"] = keyword

    sort = str(query.get("sort") or "").strip().lower()
    if sort:
        field = PARTNER_SORT_FIELDS.get(sort)
        if not field:
            raise ValueError("unsupported sort")
        direction = str(query.get("direction") or "asc").strip().lower()
        if direction not in {"asc", "desc"}:
            raise ValueError("direction must be asc or desc")
        result["sort"] = field
        result["direction"] = direction

    return result


def _facet_limit(value, default: int) -> int:
    try:
        limit = int(str(value or default))
    except (TypeError, ValueError) as error:
        raise ValueError("limit must be an integer") from error
    if not 1 <= limit <= PARTNER_FACET_MAX_LIMIT:
        raise ValueError(f"limit must be between 1 and {PARTNER_FACET_MAX_LIMIT}")
    return limit


def facet_query(query, *, require_dimension: bool = False, suggest: bool = False):
    """Validate discovery parameters and reuse the exact rate-filter rules."""
    dimension = str(query.get("dimension") or "").strip().lower()
    if require_dimension and not dimension:
        raise ValueError("dimension is required")
    if dimension and dimension not in PARTNER_FACET_DIMENSIONS:
        raise ValueError("unsupported dimension")

    term = str(query.get("query") or query.get("prefix") or "").strip()
    if suggest and not term:
        raise ValueError("query is required")
    if term and (len(term) > PARTNER_API_MAX_KEYWORD_LENGTH
                 or any(ord(ch) < 32 for ch in term)):
        raise ValueError(
            f"query must be 1 to {PARTNER_API_MAX_KEYWORD_LENGTH} printable characters"
        )

    filters = rate_query(query)
    filters["limit"] = str(_facet_limit(
        query.get("limit"), 20 if suggest else PARTNER_FACET_DEFAULT_LIMIT
    ))
    filters["offset"] = str(_cursor(query.get("cursor")))
    return filters, dimension, term


def changes_query(query) -> dict[str, str | int]:
    updated_since = str(query.get("updated_since") or "").strip()
    if not updated_since or len(updated_since) > PARTNER_API_MAX_UPDATED_SINCE_LENGTH:
        raise ValueError("updated_since is required in ISO date or date-time format")
    try:
        parsed = datetime.fromisoformat(updated_since.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("updated_since is required in ISO date or date-time format") from error
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)
    return {
        "updated_since": parsed.strftime("%Y-%m-%d %H:%M:%S"),
        "limit": _limit(query.get("limit")),
        "offset": _cursor(query.get("cursor")),
    }


def rate_id(value) -> str:
    value = str(value or "").strip()
    if not value or len(value) > PARTNER_API_MAX_RATE_ID_LENGTH or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise ValueError("invalid rate id")
    return value


def request_endpoint(path: str) -> str:
    path = str(path or "")
    if path in (PARTNER_RATES_ROUTE, PARTNER_RATE_CHANGES_ROUTE,
                PARTNER_RATE_FACETS_ROUTE, PARTNER_RATE_SUGGEST_ROUTE):
        return path
    if path.startswith(PARTNER_RATE_DETAIL_PREFIX):
        return PARTNER_RATE_DETAIL_PREFIX + "{rate_id}"
    return path


def request_audit(query, result) -> dict:
    allowed = ("origin", "destination", "carrier", "container_type", "trade_lane",
               "valid_on", "valid_since", "include_expired", "updated_since",
               "keyword", "sort", "direction", "cursor", "limit",
               "dimension", "query")
    request = {key: str(query.get(key) or "") for key in allowed if str(query.get(key) or "").strip()}
    data = result.get("data") if isinstance(result, dict) and isinstance(result.get("data"), dict) else {}
    if isinstance(data.get("dimensions"), dict):
        preview = []
        total = 0
        for dimension, page in data["dimensions"].items():
            if not isinstance(page, dict):
                continue
            total += int(page.get("total") or 0)
            for item in page.get("items") or []:
                if isinstance(item, dict):
                    preview.append({"dimension": dimension, **item})
        return {
            "query": request,
            "result_count": len(preview),
            "quality": {
                "returned": len(preview),
                "complete": len(preview),
                "incomplete": 0,
                "complete_rate": 100.0 if preview else 0,
                "total": total,
            },
            "preview": preview[:20],
        }
    if data.get("dimension") and isinstance(data.get("items"), list):
        preview = [{"dimension": data.get("dimension"), **item}
                   for item in data["items"] if isinstance(item, dict)]
        return {
            "query": request,
            "result_count": len(preview),
            "quality": {
                "returned": len(preview),
                "complete": len(preview),
                "incomplete": 0,
                "complete_rate": 100.0 if preview else 0,
                "total": int(data.get("total") or len(preview)),
            },
            "preview": preview[:20],
        }
    raw_items = data.get("items") if isinstance(data.get("items"), list) else []
    if not raw_items and isinstance(data.get("item"), dict):
        raw_items = [data["item"]]
    required = ("rate_id", "trade_lane", "origin", "destination", "carrier",
                "container_type", "price", "currency", "valid_from", "valid_to")
    complete = sum(1 for item in raw_items if all(item.get(key) not in (None, "") for key in required))
    active = sum(1 for item in raw_items if item.get("lifecycle_status") == "active")
    expired = sum(1 for item in raw_items if item.get("lifecycle_status") == "expired")
    superseded = sum(1 for item in raw_items if item.get("lifecycle_status") == "superseded")
    preview = [{key: item.get(key) for key in required + ("lifecycle_status", "updated_at")}
               for item in raw_items[:20]]
    total = data.get("total")
    return {
        "query": request,
        "result_count": len(raw_items),
        "quality": {
            "returned": len(raw_items),
            "complete": complete,
            "incomplete": max(0, len(raw_items) - complete),
            "complete_rate": round(complete / len(raw_items) * 100, 1) if raw_items else 0,
            "active": active,
            "expired": expired,
            "superseded": superseded,
            "total": int(total) if total is not None else len(raw_items),
        },
        "preview": preview,
    }


def admin_overview_allowed(actor: str) -> bool:
    return str(actor or "").strip().casefold() == PARTNER_ADMIN_ACCOUNT


def public_rate(row, today: str | None = None, include_internal: bool = False):
    row = dict(row or {})
    route = trade_lane(row.get("route")) or "OTHER"
    required = [
        str(row.get("entry_id") or ""),
        port_label(row.get("pol")),
        port_label(row.get("pod")),
        str(row.get("carrier") or ""),
        str(row.get("container_type") or ""),
        str(row.get("currency") or ""),
        str(row.get("valid_from") or ""),
        str(row.get("valid_to") or ""),
    ]
    if any(not value or has_cjk(value) for value in required):
        return None
    try:
        price = float(row.get("price_usd"))
    except (TypeError, ValueError):
        return None
    if price <= 0:
        return None
    now = today or date.today().isoformat()
    source_status = str(row.get("status") or "")
    valid_to = required[-1]
    lifecycle = "superseded" if source_status == "已被覆盖" else (
        "expired" if valid_to < now else "active"
    )
    item = {
        "rate_id": required[0],
        "trade_lane": route,
        "origin": required[1],
        "destination": required[2],
        "carrier": required[3],
        "container_type": required[4],
        "price": int(price) if price.is_integer() else price,
        "currency": required[5].upper(),
        "valid_from": required[6],
        "valid_to": required[7],
        "etd": "" if has_cjk(row.get("etd")) else str(row.get("etd") or ""),
        "transit_days": row.get("transit_days"),
        "lifecycle_status": lifecycle,
        "verification_status": "published",
        "updated_at": str(row.get("synced_at") or row.get("message_time") or ""),
    }
    if include_internal:
        item.update({
            "free_days": row.get("free_days"),
            "remark": str(row.get("remark") or ""),
            "source_group": str(row.get("source_group") or ""),
            "sender": str(row.get("sender") or ""),
            "message_time": str(row.get("message_time") or ""),
            "validity_raw": str(row.get("validity_raw") or ""),
            "dead_freight": row.get("dead_freight"),
            "dead_freight_currency": str(row.get("dead_freight_currency") or ""),
            "image_url": str(row.get("image_url") or row.get("image_file") or ""),
        })
    return item


def openapi_spec() -> dict:
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "Navigator Partner Rates API",
            "version": "1.2.0",
            "description": "Read-only access to published, customer-visible freight rates.",
        },
        "servers": [{"url": "/api/partner/v1"}],
        "security": [{"bearerAuth": []}],
        "components": {
            "securitySchemes": {
                "bearerAuth": {"type": "http", "scheme": "bearer"},
            },
            "schemas": {
                "Rate": {
                    "type": "object",
                    "required": ["rate_id", "trade_lane", "origin", "destination", "carrier",
                                 "container_type", "price", "currency", "valid_from", "valid_to"],
                    "properties": {
                        "rate_id": {"type": "string"},
                        "trade_lane": {"type": "string"},
                        "origin": {"type": "string"},
                        "destination": {"type": "string"},
                        "carrier": {"type": "string"},
                        "container_type": {"type": "string"},
                        "price": {"type": "number"},
                        "currency": {"type": "string"},
                        "valid_from": {"type": "string", "format": "date"},
                        "valid_to": {"type": "string", "format": "date"},
                        "etd": {"type": "string"},
                        "transit_days": {"type": ["integer", "null"]},
                        "lifecycle_status": {"type": "string", "enum": ["active", "expired", "superseded"]},
                        "verification_status": {"type": "string", "enum": ["published"]},
                        "updated_at": {"type": "string"},
                    },
                },
            },
        },
        "paths": {
            "/rates": {
                "get": {
                    "summary": "List current published rates",
                    "parameters": [
                        {"name": "origin", "in": "query",
                         "description": "Port or port-group names, comma separated, up to 3.",
                         "schema": {"type": "string"}},
                        {"name": "destination", "in": "query",
                         "description": "Port or port-group names, comma separated, up to 3.",
                         "schema": {"type": "string"}},
                        {"name": "carrier", "in": "query",
                         "description": "Carrier codes, comma separated, up to 10.",
                         "schema": {"type": "string"}},
                        {"name": "container_type", "in": "query",
                         "description": "Container types, comma separated, up to 5.",
                         "schema": {"type": "string"}},
                        {"name": "trade_lane", "in": "query",
                         "description": "Trade lane codes or Chinese names, comma separated, up to 10.",
                         "schema": {"type": "string"}},
                        {"name": "valid_on", "in": "query", "schema": {"type": "string", "format": "date"}},
                        {"name": "valid_since", "in": "query", "schema": {"type": "string", "format": "date"}},
                        {"name": "include_expired", "in": "query",
                         "schema": {"type": "string", "enum": ["0", "1"]}},
                        {"name": "updated_since", "in": "query",
                         "schema": {"type": "string", "format": "date-time"}},
                        {"name": "keyword", "in": "query", "schema": {"type": "string", "maxLength": 64}},
                        {"name": "sort", "in": "query",
                         "schema": {"type": "string", "enum": list(PARTNER_SORT_FIELDS)}},
                        {"name": "direction", "in": "query",
                         "schema": {"type": "string", "enum": ["asc", "desc"]}},
                        {"name": "cursor", "in": "query", "schema": {"type": "string"}},
                        {"name": "limit", "in": "query", "schema": {"type": "integer", "maximum": 100}},
                    ],
                    "responses": {"200": {"description": "Rate page"}},
                },
            },
            "/rates/facets": {
                "get": {
                    "summary": "List rates values available to query",
                    "description": "Returns only values present in published, customer-visible rates; this is not a master-data API.",
                    "parameters": [
                        {"name": "dimension", "in": "query",
                         "schema": {"type": "string", "enum": sorted(PARTNER_FACET_DIMENSIONS)}},
                        {"name": "query", "in": "query", "schema": {"type": "string", "maxLength": 64}},
                        {"name": "origin", "in": "query", "schema": {"type": "string"}},
                        {"name": "destination", "in": "query", "schema": {"type": "string"}},
                        {"name": "carrier", "in": "query", "schema": {"type": "string"}},
                        {"name": "container_type", "in": "query", "schema": {"type": "string"}},
                        {"name": "trade_lane", "in": "query", "schema": {"type": "string"}},
                        {"name": "valid_on", "in": "query", "schema": {"type": "string", "format": "date"}},
                        {"name": "valid_since", "in": "query", "schema": {"type": "string", "format": "date"}},
                        {"name": "include_expired", "in": "query", "schema": {"type": "string", "enum": ["0", "1"]}},
                        {"name": "updated_since", "in": "query", "schema": {"type": "string", "format": "date-time"}},
                        {"name": "keyword", "in": "query", "schema": {"type": "string", "maxLength": 64}},
                        {"name": "cursor", "in": "query", "schema": {"type": "string"}},
                        {"name": "limit", "in": "query", "schema": {"type": "integer", "maximum": 100}},
                    ],
                    "responses": {"200": {"description": "Available facet values with counts"}},
                },
            },
            "/rates/suggest": {
                "get": {
                    "summary": "Suggest exact values for one rate dimension",
                    "description": "Returns matching values from published rates. Submit the returned exact value to the rates endpoint.",
                    "parameters": [
                        {"name": "dimension", "in": "query", "required": True,
                         "schema": {"type": "string", "enum": sorted(PARTNER_FACET_DIMENSIONS)}},
                        {"name": "query", "in": "query", "required": True,
                         "schema": {"type": "string", "maxLength": 64}},
                        {"name": "origin", "in": "query", "schema": {"type": "string"}},
                        {"name": "destination", "in": "query", "schema": {"type": "string"}},
                        {"name": "carrier", "in": "query", "schema": {"type": "string"}},
                        {"name": "container_type", "in": "query", "schema": {"type": "string"}},
                        {"name": "trade_lane", "in": "query", "schema": {"type": "string"}},
                        {"name": "cursor", "in": "query", "schema": {"type": "string"}},
                        {"name": "limit", "in": "query", "schema": {"type": "integer", "maximum": 100}},
                    ],
                    "responses": {"200": {"description": "Matching exact values with counts"}},
                },
            },
            "/rates/{rate_id}": {
                "get": {
                    "summary": "Get one published rate",
                    "parameters": [{"name": "rate_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                    "responses": {"200": {"description": "Rate"}, "404": {"description": "Not found"}},
                },
            },
            "/rates/changes": {
                "get": {
                    "summary": "List rates updated since a timestamp",
                    "parameters": [
                        {"name": "updated_since", "in": "query", "required": True,
                         "schema": {"type": "string", "format": "date-time"}},
                        {"name": "cursor", "in": "query", "schema": {"type": "string"}},
                        {"name": "limit", "in": "query", "schema": {"type": "integer", "maximum": 100}},
                    ],
                    "responses": {"200": {"description": "Rate changes"}},
                },
            },
        },
    }
