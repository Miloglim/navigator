"""Routes for shared quote-table field suggestions."""
from datetime import datetime, timedelta

from core.contracts import ADMIN_ROLES, ok
from core.quote_suggestion_contracts import (QUOTE_SUGGESTION_ADOPT_ROUTE, QUOTE_SUGGESTION_MAX_SCOPES,
    QUOTE_SUGGESTION_PURGE_DAYS, QUOTE_SUGGESTION_PURGE_ROUTE, QUOTE_SUGGESTION_QUERY_ROUTE,
    QUOTE_SUGGESTION_RECORD_ROUTE, QUOTE_SUGGESTION_STALE_DAYS)
from ops import quote_suggestions


def build_quote_suggestion_routes(connect, now, log):
    def _stamp():
        return now()

    def query(body):
        items = body.get("items")
        if not isinstance(items, list) or len(items) > QUOTE_SUGGESTION_MAX_SCOPES:
            raise ValueError("请求条目过多")
        clean = []
        for item in items:
            if not isinstance(item, dict):
                clean.append({})
                continue
            clean.append({key: item.get(key) for key in ("pol", "pod", "carrier", "field", "container")})
        moment = datetime.fromisoformat(str(_stamp()).replace(" ", "T"))
        conn = connect()
        try:
            return ok({"results": quote_suggestions.query(conn, clean, moment)})
        finally:
            conn.close()

    def record(body):
        actor_id = str(body.get("_actor_id") or "").strip()
        actor_name = str(body.get("_actor_display") or body.get("_actor") or "").strip() or "未知用户"
        if not actor_id:
            raise PermissionError("请先登录")
        conn = connect()
        try:
            result = quote_suggestions.record(conn, body.get("pol"), body.get("pod"), body.get("carrier"),
                                              body.get("container"), body.get("field"), body.get("value"),
                                              actor_id, actor_name, _stamp())
        finally:
            conn.close()
        log("INFO", "报价表字段补充记录 %s %s by %s" % (body.get("field"), result.get("value"), actor_name))
        return ok(result)

    def adopt(body):
        actor_id = str(body.get("_actor_id") or "").strip()
        suggestion_id = str(body.get("id") or "").strip()
        if not actor_id or not suggestion_id:
            raise ValueError("采纳请求不完整")
        conn = connect()
        try:
            result = quote_suggestions.adopt(conn, suggestion_id, actor_id, _stamp())
        finally:
            conn.close()
        return ok(result)

    def purge(body):
        if str(body.get("_role") or "") not in ADMIN_ROLES:
            raise PermissionError("仅管理员可清理候选")
        mode = "mock" if str(body.get("mode") or "") == "mock" else "stale"
        days = QUOTE_SUGGESTION_STALE_DAYS if mode == "stale" else QUOTE_SUGGESTION_PURGE_DAYS
        cutoff = (datetime.fromisoformat(str(_stamp()).replace(" ", "T")) - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
        conn = connect()
        try:
            result = quote_suggestions.purge(conn, cutoff, mode)
        finally:
            conn.close()
        log("INFO", "报价表候选清理 %s deleted=%s" % (mode, result.get("deleted")))
        return ok(result)

    return ({}, {QUOTE_SUGGESTION_QUERY_ROUTE: query, QUOTE_SUGGESTION_RECORD_ROUTE: record,
                 QUOTE_SUGGESTION_ADOPT_ROUTE: adopt, QUOTE_SUGGESTION_PURGE_ROUTE: purge})
