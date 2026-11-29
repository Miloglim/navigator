"""Persistence and database reads for the customer-facing partner API."""
from __future__ import annotations

import hashlib
import json
import secrets
from collections import defaultdict
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from core.contracts import ACCOUNT_ROLES, ok
from core.partner_api_contracts import PARTNER_API_MAX_KEYS
from services import partner_api as rules


class PartnerApiAuthError(PermissionError):
    """The partner credential is missing, revoked, or no longer usable."""


def migrate_legacy_credentials(connection) -> int:
    """Move the short-lived single-credential shape into the named key list once."""
    if getattr(connection, "engine", "") == "postgres":
        exists = int(connection.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=current_schema() "
            "AND table_name='partner_api_credentials'"
        ).fetchone()[0])
    else:
        exists = bool(connection.execute("PRAGMA table_info(partner_api_credentials)").fetchall())
    if not exists:
        return 0
    rows = connection.execute(
        "SELECT client_id,user_id,secret_hash,active,scopes_json,request_count,last_used_at,"
        "created_at,updated_at,revoked_at FROM partner_api_credentials"
    ).fetchall()
    migrated = 0
    for row in rows:
        row = dict(row)
        client_id = str(row.get("client_id") or "")
        if not client_id or not row.get("active", 1) or connection.execute(
                "SELECT 1 FROM partner_api_keys WHERE client_id=?", (client_id,)).fetchone():
            continue
        credential_id = "key_legacy_" + hashlib.sha256(client_id.encode("utf-8")).hexdigest()[:20]
        connection.execute(
            "INSERT INTO partner_api_keys(credential_id,user_id,name,client_id,secret_hash,"
            "secret_prefix,active,scopes_json,request_count,last_used_at,created_at,updated_at,revoked_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (credential_id, row["user_id"], "迁移的接口密钥", client_id, row["secret_hash"], "",
             row.get("active", 1), row.get("scopes_json", "{}"), row.get("request_count", 0),
             row.get("last_used_at"), row["created_at"], row["updated_at"], row.get("revoked_at")),
        )
        migrated += 1
    if migrated:
        connection.commit()
    return migrated


def _summary(row) -> dict:
    try:
        scopes = json.loads(str(row.get("scopes_json") or "{}"))
    except (TypeError, ValueError):
        scopes = {}
    return {
        "credential_id": str(row.get("credential_id") or ""),
        "name": str(row.get("name") or ""),
        "active": bool(row.get("active")),
        "client_id": str(row.get("client_id") or ""),
        "secret_prefix": str(row.get("secret_prefix") or ""),
        "request_count": int(row.get("request_count") or 0),
        "last_used_at": str(row.get("last_used_at") or ""),
        "created_at": str(row.get("created_at") or ""),
        "updated_at": str(row.get("updated_at") or ""),
        "scopes": scopes if isinstance(scopes, dict) else {},
    }


def list_credentials(connection, user_id: str) -> dict:
    user_id = str(user_id or "").strip()
    if not user_id:
        raise PermissionError("请先登录")
    rows = connection.execute(
        "SELECT credential_id,name,active,client_id,secret_prefix,request_count,scopes_json,"
        "last_used_at,created_at,updated_at FROM partner_api_keys "
        "WHERE user_id=? AND active=1 ORDER BY created_at DESC, credential_id DESC",
        (user_id,),
    ).fetchall()
    return ok({"items": [_summary(dict(row)) for row in rows], "max_keys": PARTNER_API_MAX_KEYS})


def change_credential(connection, user_id: str, request: dict, now: str) -> dict:
    user_id = str(user_id or "").strip()
    if not user_id:
        raise PermissionError("请先登录")
    action = request["action"]
    if action == "create":
        active_count = int(connection.execute(
            "SELECT COUNT(*) FROM partner_api_keys WHERE user_id=? AND active=1", (user_id,)
        ).fetchone()[0])
        if active_count >= PARTNER_API_MAX_KEYS:
            raise ValueError(f"最多只能创建 {PARTNER_API_MAX_KEYS} 个有效密钥")
        credential_id, client_id, secret, prefix = rules.new_credential()
        connection.execute(
            "INSERT INTO partner_api_keys(credential_id,user_id,name,client_id,secret_hash,"
            "secret_prefix,active,scopes_json,request_count,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (credential_id, user_id, request["name"], client_id, rules.secret_digest(secret),
             prefix, 1, "{}", 0, now, now),
        )
        result = ok({"credential": None, "secret": secret})
        row = connection.execute(
            "SELECT credential_id,name,active,client_id,secret_prefix,request_count,"
            "last_used_at,created_at,updated_at FROM partner_api_keys WHERE credential_id=?",
            (credential_id,),
        ).fetchone()
        result["data"]["credential"] = _summary(dict(row))
    elif action == "revoke":
        deleted = connection.execute(
            "DELETE FROM partner_api_keys WHERE credential_id=? AND user_id=?",
            (request["credential_id"], user_id),
        )
        if deleted.rowcount != 1:
            raise ValueError("密钥不存在")
        result = ok({"credential_id": request["credential_id"], "deleted": True})
    else:
        raise ValueError("不支持的凭证操作")
    connection.commit()
    return result


def ensure_prospector_credential(connection, user_id: str, now: str) -> dict:
    """Rotate and return one Prospector-scoped partner key for the current account."""
    user_id = str(user_id or "").strip()
    if not user_id:
        raise PermissionError("请先登录")
    rows = connection.execute(
        "SELECT credential_id,scopes_json FROM partner_api_keys WHERE user_id=? AND active=1",
        (user_id,),
    ).fetchall()
    for row in rows:
        try:
            scopes = json.loads(str(row["scopes_json"] or "{}"))
        except (TypeError, ValueError):
            scopes = {}
        if isinstance(scopes, dict) and scopes.get("prospector"):
            connection.execute(
                "UPDATE partner_api_keys SET active=0,revoked_at=?,updated_at=? WHERE credential_id=?",
                (now, now, row["credential_id"]),
            )
    credential_id, client_id, secret, prefix = rules.new_credential()
    connection.execute(
        "INSERT INTO partner_api_keys(credential_id,user_id,name,client_id,secret_hash,"
        "secret_prefix,active,scopes_json,request_count,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (credential_id, user_id, "Prospector", client_id, rules.secret_digest(secret),
         prefix, 1, json.dumps({"prospector": True}), 0, now, now),
    )
    row = connection.execute(
        "SELECT credential_id,name,active,client_id,secret_prefix,request_count,scopes_json,"
        "last_used_at,created_at,updated_at FROM partner_api_keys WHERE credential_id=?",
        (credential_id,),
    ).fetchone()
    connection.commit()
    return ok({"credential": _summary(dict(row)), "secret": secret})


def authenticate(connection, authorization: str) -> dict:
    try:
        secret = rules.bearer_secret(authorization)
    except PermissionError as error:
        raise PartnerApiAuthError(str(error)) from error
    row = connection.execute(
        "SELECT c.credential_id,c.client_id,c.user_id,c.scopes_json,o.name,o.display_name,o.role,o.active,"
        "COALESCE(s.must_change_password,0) AS must_change_password "
        "FROM partner_api_keys c JOIN operators o ON o.user_id=c.user_id "
        "LEFT JOIN account_security s ON s.user_id=o.user_id "
        "WHERE c.secret_hash=? AND c.active=1",
        (rules.secret_digest(secret),),
    ).fetchone()
    if not row:
        raise PartnerApiAuthError("invalid or revoked partner credential")
    account = dict(row)
    try:
        account["scopes"] = json.loads(str(account.pop("scopes_json", "{}")) or "{}")
    except (TypeError, ValueError):
        account["scopes"] = {}
    if (not account.get("active") or account.get("must_change_password")
            or account.get("role") not in ACCOUNT_ROLES):
        raise PartnerApiAuthError("partner account is unavailable")
    from manualdb import now_cn
    connection.execute(
        "UPDATE partner_api_keys SET last_used_at=?,request_count=request_count+1 "
        "WHERE credential_id=? AND active=1",
        (now_cn(), account["credential_id"]),
    )
    connection.commit()
    return account


def record_request(connection, account: dict, endpoint: str, status: int, error_code: str,
                   duration_ms: int, client_ip: str, audit: dict | None = None) -> None:
    audit = audit or {}
    connection.execute(
        "INSERT INTO partner_api_request_events(event_id,credential_id,client_id,user_id,"
        "endpoint,status,error_code,duration_ms,client_ip,query_json,result_count,"
        "quality_json,result_preview_json,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("pae_" + secrets.token_hex(12), account["credential_id"], account["client_id"],
         account["user_id"], endpoint, int(status), str(error_code or ""), max(0, int(duration_ms)),
         str(client_ip or ""), json.dumps(audit.get("query") or {}, ensure_ascii=False),
         int(audit.get("result_count") or 0), json.dumps(audit.get("quality") or {}, ensure_ascii=False),
         json.dumps(audit.get("preview") or [], ensure_ascii=False), _now()),
    )
    connection.commit()


def admin_overview(connection, days: int = 30, hide_admin: bool = True) -> dict:
    days = max(1, min(int(days or 30), 90))
    hide = 1 if hide_admin else 0
    current = datetime.now(ZoneInfo("Asia/Shanghai"))
    cutoff = (current - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    cutoff_24h = (current - timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")
    cutoff_7d = (current - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
    keys = [dict(row) for row in connection.execute(
        "SELECT k.credential_id,k.client_id,k.name,k.user_id,k.request_count,k.last_used_at,"
        "k.created_at,o.name AS account_name,o.display_name "
        "FROM partner_api_keys k LEFT JOIN operators o ON o.user_id=k.user_id "
        "WHERE k.active=1 AND (?=0 OR COALESCE(o.role,'') NOT IN ('admin','superadmin')) "
        "ORDER BY k.last_used_at DESC, k.created_at DESC",
        (hide,),
    )]
    events = [dict(row) for row in connection.execute(
        "SELECT event_id,credential_id,client_id,user_id,endpoint,status,error_code,duration_ms,"
        "client_ip,created_at FROM partner_api_request_events WHERE created_at>=? "
        "AND (?=0 OR user_id NOT IN (SELECT user_id FROM operators WHERE role IN ('admin','superadmin'))) "
        "ORDER BY created_at DESC",
        (cutoff, hide),
    )]
    by_user = defaultdict(lambda: {
        "requests": 0, "requests_24h": 0, "requests_7d": 0, "failures": 0, "last_event_at": "",
    })
    endpoint_counts = defaultdict(lambda: {"requests": 0, "failures": 0})
    daily = {((current.date() - timedelta(days=offset)).isoformat()): {"requests": 0, "failures": 0}
             for offset in range(13, -1, -1)}
    for event in events:
        created = str(event.get("created_at") or "")
        failed = int(event.get("status") or 0) >= 400
        user_stats = by_user[event["user_id"]]
        user_stats["requests"] += 1
        user_stats["failures"] += int(failed)
        if created >= cutoff_24h:
            user_stats["requests_24h"] += 1
        if created >= cutoff_7d:
            user_stats["requests_7d"] += 1
        if not user_stats["last_event_at"] or created > user_stats["last_event_at"]:
            user_stats["last_event_at"] = created
        endpoint = str(event.get("endpoint") or "")
        endpoint_counts[endpoint]["requests"] += 1
        endpoint_counts[endpoint]["failures"] += int(failed)
        day = created[:10]
        if day in daily:
            daily[day]["requests"] += 1
            daily[day]["failures"] += int(failed)
    key_users = defaultdict(lambda: {
        "active_keys": 0, "total_requests": 0, "last_used_at": "", "account": "", "display_name": "",
    })
    for key in keys:
        item = key_users[key["user_id"]]
        item["active_keys"] += 1
        item["total_requests"] += int(key.get("request_count") or 0)
        item["last_used_at"] = max(item["last_used_at"], str(key.get("last_used_at") or ""))
        item["account"] = key.get("account_name") or key["user_id"]
        item["display_name"] = key.get("display_name") or item["account"]
    customers = []
    seen_users = set()
    for user_id, key_stats in key_users.items():
        stats = by_user[user_id]
        customers.append({
            "user_id": user_id,
            "account": key_stats["account"] or user_id,
            "display_name": key_stats["display_name"] or user_id,
            "active_keys": key_stats["active_keys"],
            "total_requests": key_stats["total_requests"],
            "requests_24h": stats["requests_24h"],
            "requests_7d": stats["requests_7d"],
            "failures": stats["failures"],
            "last_used_at": max(key_stats["last_used_at"], stats["last_event_at"]),
        })
        seen_users.add(user_id)
    for user_id, stats in by_user.items():
        if user_id in seen_users:
            continue
        customers.append({
            "user_id": user_id, "account": user_id, "display_name": user_id, "active_keys": 0,
            "total_requests": stats["requests"], "requests_24h": stats["requests_24h"],
            "requests_7d": stats["requests_7d"], "failures": stats["failures"],
            "last_used_at": stats["last_event_at"],
        })
    customers.sort(key=lambda item: (item["requests_7d"], item["requests_24h"], item["total_requests"]), reverse=True)
    recent = [dict(row) for row in connection.execute(
        "SELECT e.event_id,e.user_id,e.client_id,e.endpoint,e.status,e.error_code,e.duration_ms,"
        "e.client_ip,e.query_json,e.result_count,e.quality_json,e.result_preview_json,e.created_at,o.role AS account_role,"
        "COALESCE(o.display_name,o.name,e.user_id) AS account,"
        "COALESCE(k.name,'已删除密钥') AS key_name FROM partner_api_request_events e "
        "LEFT JOIN operators o ON o.user_id=e.user_id LEFT JOIN partner_api_keys k ON k.credential_id=e.credential_id "
        "WHERE (?=0 OR COALESCE(o.role,'') NOT IN ('admin','superadmin')) "
        "ORDER BY e.created_at DESC,e.event_id DESC LIMIT 100",
        (hide,),
    )]
    for event in recent:
        for source, target, fallback in (
                ("query_json", "query", {}), ("quality_json", "quality", {}),
                ("result_preview_json", "preview", [])):
            try:
                event[target] = json.loads(event.pop(source, "null") or "null")
            except (TypeError, ValueError):
                event[target] = fallback
    return ok({
        "generated_at": current.strftime("%Y-%m-%d %H:%M:%S"),
        "days": days,
        "totals": {
            "active_keys": len(keys),
            "accounts": len({key["user_id"] for key in keys}),
            "requests_total": sum(int(key.get("request_count") or 0) for key in keys),
            "requests_24h": sum(item["requests_24h"] for item in customers),
            "requests_7d": sum(item["requests_7d"] for item in customers),
            "failures_24h": sum(1 for event in events if event["created_at"] >= cutoff_24h and int(event["status"]) >= 400),
        },
        "trend": [{"date": day, **values} for day, values in daily.items()],
        "customers": customers,
        "endpoints": [{"endpoint": endpoint, **values} for endpoint, values in sorted(
            endpoint_counts.items(), key=lambda item: item[1]["requests"], reverse=True)],
        "recent_events": recent,
    })


def list_rates(connection, master, query, include_internal: bool = False) -> dict:
    q = rules.rate_query(query)
    result = manual_query(connection, master, q)
    items = [item for item in (rules.public_rate(row, include_internal=include_internal) for row in result.get("rows") or []) if item]
    offset = int(q.get("offset") or 0)
    limit = int(q.get("limit") or 0)
    consumed = offset + len(result.get("rows") or [])
    total = int(result.get("total") or 0)
    return ok({
        "items": items,
        "total": total,
        "next_cursor": str(consumed) if consumed < total else None,
        "limit": limit,
        "generated_at": _now(),
    })


def _facet_sort_key(item, term: str):
    value = item["value"].casefold()
    needle = term.casefold()
    if not needle:
        rank = 0
    elif value == needle:
        rank = 0
    elif value.startswith(needle):
        rank = 1
    elif any(part.startswith(needle) for part in value.replace("/", " ").replace("-", " ").split()):
        rank = 2
    else:
        rank = 3
    return rank, -item["count"], value


def _facet_page(items, term: str, limit: int, offset: int) -> dict:
    if term:
        needle = term.casefold()
        items = [item for item in items if needle in item["value"].casefold()]
    ordered = sorted(items, key=lambda item: _facet_sort_key(item, term))
    page = ordered[offset:offset + limit]
    return {
        "items": page,
        "total": len(ordered),
        "limit": limit,
        "next_cursor": str(offset + len(page)) if offset + len(page) < len(ordered) else None,
    }


def _rate_facet_counts(connection, master, filters) -> tuple[dict, int]:
    import manualdb

    where, args = manualdb.query_condition(connection, master, "rates", filters)
    public_fields = (
        "COALESCE(pol,'') <> '' AND COALESCE(pod,'') <> '' "
        "AND COALESCE(carrier,'') <> '' AND COALESCE(container_type,'') <> '' "
        "AND COALESCE(currency,'') <> '' AND price_usd > 0"
    )
    rows = connection.execute(
        "SELECT pol,pod,carrier,container_type,currency,route,COUNT(*) AS row_count "
        "FROM freight_items " + where + " AND " + public_fields +
        " GROUP BY pol,pod,carrier,container_type,currency,route",
        args,
    ).fetchall()
    groups = getattr(master, "group_by_name", {}) or {}
    counts = {dimension: {} for dimension in rules.PARTNER_FACET_DIMENSIONS}
    visible_rates = 0

    def add(dimension: str, value: str, count: int, kind: str | None = None) -> None:
        if not value:
            return
        current = counts[dimension].get(value)
        if current:
            current["count"] += count
            if kind == "port_group":
                current["kind"] = kind
        else:
            item = {"value": value, "count": count}
            if kind:
                item["kind"] = kind
            counts[dimension][value] = item

    for row in rows:
        row = dict(row)
        carrier = str(row.get("carrier") or "").strip()
        container_type = str(row.get("container_type") or "").strip()
        currency = str(row.get("currency") or "").strip()
        origin_raw = str(row.get("pol") or "").strip()
        destination_raw = str(row.get("pod") or "").strip()
        origin = rules.port_label(origin_raw)
        destination = rules.port_label(destination_raw)
        if (not origin or not destination or not carrier or not container_type or not currency
                or rules.has_cjk(carrier) or rules.has_cjk(container_type) or rules.has_cjk(currency)):
            continue
        count = int(row.get("row_count") or 0)
        visible_rates += count
        add("trade_lane", rules.trade_lane(row.get("route")) or "OTHER", count)
        add("origin", origin, count, "port_group" if origin_raw in groups else "port")
        add("destination", destination, count, "port_group" if destination_raw in groups else "port")
        add("carrier", carrier, count)
        add("container_type", container_type, count)
    return counts, visible_rates


def list_facets(connection, master, query) -> dict:
    filters, dimension, term = rules.facet_query(query)
    counts, visible_rates = _rate_facet_counts(connection, master, filters)
    limit = int(filters["limit"])
    offset = int(filters["offset"])
    dimensions = [dimension] if dimension else sorted(rules.PARTNER_FACET_DIMENSIONS)
    payload = {
        name: _facet_page(list(counts[name].values()), term, limit, offset)
        for name in dimensions
    }
    return ok({
        "dimensions": payload,
        "visible_rates": visible_rates,
        "generated_at": _now(),
    })


def suggest_rates(connection, master, query) -> dict:
    filters, dimension, term = rules.facet_query(
        query, require_dimension=True, suggest=True
    )
    counts, visible_rates = _rate_facet_counts(connection, master, filters)
    page = _facet_page(list(counts[dimension].values()), term, int(filters["limit"]),
                       int(filters["offset"]))
    return ok({
        "dimension": dimension,
        "query": term,
        "items": page["items"],
        "total": page["total"],
        "next_cursor": page["next_cursor"],
        "limit": page["limit"],
        "visible_rates": visible_rates,
        "generated_at": _now(),
    })


def get_rate(connection, rate_id: str, include_internal: bool = False) -> dict:
    row = connection.execute(
        "SELECT * FROM freight_items WHERE entry_id=? AND record_type='rates' LIMIT 1",
        (rate_id,),
    ).fetchone()
    item = rules.public_rate(row, include_internal=include_internal) if row else None
    if not item:
        raise LookupError("rate not found")
    return ok({"item": item, "generated_at": _now()})


def list_changes(connection, query) -> dict:
    q = rules.changes_query(query)
    rows = connection.execute(
        "SELECT * FROM freight_items WHERE record_type='rates' "
        "AND COALESCE(NULLIF(synced_at,''),message_time) >= ? "
        "ORDER BY COALESCE(NULLIF(synced_at,''),message_time) DESC,id DESC LIMIT ? OFFSET ?",
        (q["updated_since"], q["limit"], q["offset"]),
    ).fetchall()
    items = [item for item in (rules.public_rate(row) for row in rows) if item]
    return ok({
        "items": items,
        "next_cursor": str(int(q["offset"]) + len(rows)) if len(rows) == int(q["limit"]) else None,
        "limit": int(q["limit"]),
        "updated_since": q["updated_since"],
        "generated_at": _now(),
    })


def manual_query(connection, master, query):
    import manualdb
    return manualdb.query(connection, master, "rates", query)


def _now() -> str:
    from manualdb import now_cn
    return now_cn()
