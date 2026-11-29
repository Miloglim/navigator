"""Persistence and administrator reporting for authenticated activity events."""
import hashlib
import json
import logging
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from core.activity_contracts import PAGE_OPEN_EVENT, SALES_SEARCH_EVENT, SEARCH_RESULT_KINDS
from core.contracts import ADMIN_ROLES, AUTHENTICATED_ROLES, ROLE_ADMIN, ok
from core.notification_contracts import USER_ACTIVITY_NOTIFICATION_KIND
from ops.notifications import notify_role
from services.user_activity import (
    analytics_query,
    decode_properties,
    has_business_search,
    interaction_batch,
    normalize_search_query_id,
    page_open_payload,
    quote_usage_payload,
    search_properties,
)


BUSINESS_TIMEZONE = ZoneInfo("Asia/Shanghai")
LOG = logging.getLogger("user-activity")
NOTIFICATION_ACTIVITY_ROLES = frozenset(AUTHENTICATED_ROLES - ADMIN_ROLES)
QUOTE_ACTION_LABELS = {
    "editor_opened": "打开了{quote}", "item_selected": "在{quote}选入了 {count} 条报价",
    "item_deselected": "从{quote}移出了 {count} 条报价", "row_added": "在{quote}添加了 {count} 行",
    "row_removed": "从{quote}移除了 {count} 行", "table_cleared": "清空了{quote}",
    "format_reset": "恢复了{quote}格式", "copied": "复制了{quote}，共 {count} 条",
    "cell_edited": "修改了{quote}", "column_changed": "调整了{quote}字段",
}
QUOTE_KIND_LABELS = {"rates": "运价表", "space": "舱位表", "both": "报价表"}
QUOTE_FIELD_LABELS = {
    "price": "价格", "port": "港口", "date": "日期", "route": "航线",
    "transit": "航程", "carrier": "船司", "vessel": "船名航次",
    "container": "柜型", "remark": "备注", "custom": "自定义字段",
    "format": "表格格式", "other": "其他字段",
}
TAB_LABELS = {
    "rates": "报价表", "quote": "报价表", "space": "舱位表",
    "group": "来源群", "dyn": "公告", "updates": "我的航线",
    "board": "留言板", "pending": "待审核", "audit": "已入库",
    "manage": "数据管理", "monitor": "运行中心", "account": "账号管理",
}
def _json_object_function(connection):
    return "json_build_object" if getattr(connection, "engine", "sqlite") == "postgres" else "json_object"


def _json_object_cast(connection):
    return "::text" if getattr(connection, "engine", "sqlite") == "postgres" else ""


def _stamp() -> str:
    return datetime.now(BUSINESS_TIMEZONE).isoformat(timespec="seconds")


def _clip(value, limit=220) -> str:
    text = " ".join(str(value or "").split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _notify_managers(connection, *, event_id, event_type, user_id, role,
                     actor_name, title, summary, payload, stamp):
    if role not in NOTIFICATION_ACTIVITY_ROLES:
        return 0
    event = {
        "actor_id": user_id,
        "actor_name": actor_name,
        "kind": USER_ACTIVITY_NOTIFICATION_KIND,
        "title": title,
        "summary": summary,
        "entity_type": "user_activity",
        "entity_id": event_id,
        "payload": {"event_type": event_type, "user_id": user_id, "role": role, **payload},
        "dedupe_key": "user-activity:" + event_id,
    }
    try:
        return notify_role(connection, ROLE_ADMIN, event, stamp)
    except Exception:  # noqa: BLE001 - analytics must survive a notification failure
        LOG.exception("用户行为通知写入失败 actor=%s event=%s", user_id, event_id)
        return 0


def _insert(connection, user_id, role, event_type, properties, result_count,
            client_ip, client_event_id=None, stamp=None, actor_name=""):
    stamp = stamp or _stamp()
    event_id = "act_" + uuid.uuid4().hex
    stored_properties = {key: value for key, value in properties.items() if not str(key).startswith("_")}
    inserted = connection.execute(
        "INSERT INTO user_activity_events(event_id,user_id,role,event_type,event_date,"
        "properties_json,result_count,client_ip,client_event_id,created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(client_event_id) DO NOTHING",
        (event_id, user_id, role, event_type, stamp[:10],
         json.dumps(stored_properties, ensure_ascii=False, sort_keys=True), result_count,
         str(client_ip or "")[:64], client_event_id, stamp),
    )
    if inserted.rowcount == 1 and event_type != PAGE_OPEN_EVENT:
        route = " → ".join(str(value) for value in (stored_properties.get("pol"), stored_properties.get("pod")) if value)
        title = "用户行为 · 业务查询"
        summary = f"{actor_name or user_id} 查询 {route or stored_properties.get('q') or '运价'}"
        if result_count is not None:
            summary += f"，返回 {int(result_count)} 条"
        _notify_managers(
            connection, event_id=event_id, event_type=event_type, user_id=user_id,
            role=role, actor_name=actor_name or user_id, title=title, summary=summary,
            payload=stored_properties, stamp=stamp,
        )
    connection.commit()
    return {"recorded": inserted.rowcount == 1, "event_id": event_id if inserted.rowcount == 1 else None}


def record_page_open(connection, body):
    public = {key: value for key, value in body.items() if not str(key).startswith("_")}
    payload = page_open_payload(public)
    result = _insert(
        connection, body["_actor_id"], body["_role"], PAGE_OPEN_EVENT,
        {"page": payload["page"]}, None, body.get("_client_ip"),
        payload["client_event_id"], actor_name=body.get("_actor_display") or body.get("_actor") or "",
    )
    return ok(result)


def record_quote_usage(connection, body):
    public = {key: value for key, value in body.items() if not str(key).startswith("_")}
    payload = quote_usage_payload(public)
    stamp = _stamp()
    event_id = "quote_" + uuid.uuid4().hex
    connection.execute(
        "INSERT INTO quote_usage_events(event_id,user_id,role,action,quote_kind,item_count,"
        "field_type,event_date,client_ip,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
        (event_id, body["_actor_id"], body["_role"], payload["action"],
         payload["quote_kind"], payload["item_count"], payload["field_type"],
         stamp[:10], str(body.get("_client_ip") or "")[:64], stamp),
    )
    actor_name = body.get("_actor_display") or body.get("_actor") or body["_actor_id"]
    if payload["action"] != "cell_edited":
        quote_name = QUOTE_KIND_LABELS.get(payload["quote_kind"], "报价表")
        field_name = QUOTE_FIELD_LABELS.get(payload["field_type"], "")
        action = QUOTE_ACTION_LABELS.get(payload["action"], "修改了{quote}")
        detail = f" {field_name}" if field_name else ""
        _notify_managers(
            connection, event_id=event_id, event_type="quote_usage", user_id=body["_actor_id"],
            role=body["_role"], actor_name=actor_name, title="用户行为 · 报价表操作",
            summary=f"{actor_name} {action.format(quote=quote_name, count=payload['item_count'])}{detail}",
            payload=payload, stamp=stamp,
        )
    connection.commit()
    return ok({"recorded": True, "event_id": event_id})


def record_interactions(connection, body):
    public = {key: value for key, value in body.items() if not str(key).startswith("_")}
    events = interaction_batch(public)
    stamp = _stamp()
    inserted = 0
    for event in events:
        event_id = "ixn_" + uuid.uuid4().hex
        properties = {
            "page": event["page"], "component": event["component"], "action": event["action"],
        }
        for key in ("component_label", "target", "field_label", "before", "after"):
            if event[key] != "":
                properties[key] = event[key]
        properties.update({key: value for key, value in event["metadata"].items() if value})
        result = connection.execute(
            "INSERT INTO user_interaction_events(event_id,user_id,role,event_type,event_date,"
            "properties_json,client_ip,client_event_id,created_at) VALUES(?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(client_event_id) DO NOTHING",
            (event_id, body["_actor_id"], body["_role"], event["event_type"],
             stamp[:10], json.dumps(properties, ensure_ascii=False, sort_keys=True),
             str(body.get("_client_ip") or "")[:64], event["client_event_id"], stamp),
        )
        inserted_now = max(0, result.rowcount)
        inserted += inserted_now
        if inserted_now and event["component"] == "sales_missing_rate":
            metadata = event["metadata"]
            labels = (("pol", "起运港"), ("pod", "目的港"), ("carrier", "船司"),
                      ("sender", "发送人"), ("route", "航线"), ("ctype", "柜型"), ("group", "来源群"),
                      ("valid_since", "有效期从"), ("etd_since", "船期从"))
            conditions = "；".join(label + " " + metadata[key] for key, label in labels if metadata.get(key))
            if metadata.get("global_query") == "1":
                conditions = (conditions + "；" if conditions else "") + "全局查询 是"
            actor_name = str(body.get("_actor_display") or body["_actor_id"])
            summary = actor_name + " 报告未查到预期价格" + ("：" + conditions if conditions else "")
            search_payload = {
                "event_type": "sales_search", "endpoint": "/api/rates_grouped",
                **{key: metadata.get(key, "") for key in
                   ("query_id", "pol", "pod", "carrier", "sender", "route", "ctype", "group", "global_query", "valid_since", "etd_since")},
                "missing_rate_report": True,
            }
            _notify_managers(
                connection, event_id=event_id, event_type="sales_search",
                user_id=body["_actor_id"], role=body["_role"], actor_name=actor_name,
                title="用户报告未查到预期价格", summary=summary,
                payload=search_payload, stamp=stamp,
            )
        elif inserted_now and event["event_type"] in ("ui_click", "page_view", "field_change"):
            quote_kind = str(event["metadata"].get("quote_kind") or "")
            if event["event_type"] == "field_change" and not quote_kind:
                continue
            actor_name = str(body.get("_actor_display") or body["_actor_id"])
            label = _clip(event["component_label"] or event["component"], 80)
            page = TAB_LABELS.get(str(event["metadata"].get("tab") or ""), "")
            if event["event_type"] == "page_view":
                title = "用户行为 · 页面查看"
                summary = f"{actor_name} 打开了 {label}"
            elif event["event_type"] == "field_change":
                quote_name = QUOTE_KIND_LABELS.get(quote_kind, "报价表")
                title = "用户行为 · 报价表修改"
                field_label = _clip(event["field_label"] or "字段", 60)
                before = _clip(event["before"], 50) or "空"
                after = _clip(event["after"], 50) or "空"
                row_label = _clip(event["metadata"].get("quote_row_label") or "", 90)
                target = f"“{row_label}”的" if row_label else ""
                summary = f"{actor_name} 在{quote_name}把{target}{field_label}从 {before} 改为 {after}"
            else:
                title = "用户行为 · 点击"
                where = f"在{page}" if page else ""
                summary = f"{actor_name} {where}点击了{label or event['target'] or '功能'}"
            _notify_managers(
                connection, event_id=event_id, event_type=event["event_type"],
                user_id=body["_actor_id"], role=body["_role"], actor_name=actor_name,
                title=title, summary=_clip(summary, 235), payload=properties, stamp=stamp,
            )
    connection.commit()
    return ok({"recorded": inserted, "received": len(events)})


def record_sales_search(connection, query, endpoint, result):
    properties = search_properties(query, endpoint)
    if (not query.get("_actor_id") or query.get("activity") != "intentional"
            or (query.get('_client_app') != 'prospector' and not has_business_search(properties))):
        return {"recorded": False}
    client_event_id = None
    if query.get('_client_app') == 'prospector':
        from services.prospector_auth import query_identity
        query_id = query_identity(query.get('query_id'))
        properties['client_app'] = 'prospector'
        properties['query_id'] = query_id
        client_event_id = 'prospector:' + query['_actor_id'] + ':' + query_id
    else:
        query_id = normalize_search_query_id(query.get('query_id'))
        if query_id:
            properties['query_id'] = query_id
            identity = hashlib.sha256((query['_actor_id'] + '\0' + query_id).encode('utf-8')).hexdigest()
            client_event_id = 'web:' + identity
    result_count = int(result.get("total") or len(result.get("rows") or result.get("groups") or []))
    return _insert(
        connection, query["_actor_id"], query.get("_role") or "",
        SALES_SEARCH_EVENT, properties, result_count, query.get("_client_ip"), client_event_id,
        actor_name=query.get("_actor_display") or query.get("_actor") or "",
    )


def _attach_search_result_counts(connection, rows):
    """Attach local/company/realtime counts from the server-side task records."""
    candidates = []
    for row in rows:
        if (row.get('event_type') or row.get('action')) != SALES_SEARCH_EVENT:
            continue
        details = row.get('details') or row.get('properties')
        if not isinstance(details, dict):
            details = decode_properties(row.get('properties_json'))
        query_id = str(details.get('query_id') or '').strip()
        candidates.append((row, details, query_id))

    task_columns = {str(row['name']) for row in connection.execute('PRAGMA table_info(company_rate_tasks)')}
    latest_tasks = {}
    results_by_task = {}
    if candidates and 'activity_query_id' in task_columns:
        query_ids = sorted({query_id for _, _, query_id in candidates if query_id})
    else:
        query_ids = []
    if query_ids:
        placeholders = ','.join('?' for _ in query_ids)
        task_rows = connection.execute(
            "SELECT activity_query_id,user_id,kind,task_id,status,created_at "
            f"FROM company_rate_tasks WHERE activity_query_id IN ({placeholders}) "
            "ORDER BY created_at DESC,task_id DESC", query_ids,
        ).fetchall()
        pairs = {(row['user_id'], query_id) for row, _, query_id in candidates}
        for task in task_rows:
            key = (task['user_id'], task['activity_query_id'], task['kind'])
            if (task['user_id'], task['activity_query_id']) in pairs:
                latest_tasks.setdefault(key, dict(task))
        task_ids = [task['task_id'] for task in latest_tasks.values()]
        if task_ids:
            placeholders = ','.join('?' for _ in task_ids)
            for result in connection.execute(
                    "SELECT task_id,items_json FROM company_rate_results "
                    f"WHERE task_id IN ({placeholders})", task_ids):
                try:
                    items = json.loads(result['items_json'])
                except (TypeError, ValueError, json.JSONDecodeError):
                    items = []
                results_by_task.setdefault(result['task_id'], []).extend(
                    items if isinstance(items, list) else [])

    for row, _, query_id in candidates:
        counts = {'local': {'status': 'complete', 'count': max(0, int(row.get('result_count') or 0))}}
        for kind in SEARCH_RESULT_KINDS[1:]:
            task = latest_tasks.get((row['user_id'], query_id, kind)) if query_id else None
            if task is None:
                counts[kind] = {'status': 'not_requested', 'count': None}
                continue
            items = results_by_task.get(task['task_id'], [])
            if kind == 'company':
                count = len(items)
            else:
                count = sum(len(item.get('result') or []) for item in items if isinstance(item, dict))
            counts[kind] = {
                'status': task['status'],
                'count': None if task['status'] in ('queued', 'running') else count,
            }
        row['result_counts'] = counts


def enrich_sales_search_notifications(connection, rows):
    """Restore per-source result counts on stored search notifications."""
    result_labels = {'local': '钉钉群聊', 'company': '内询单', 'realtime': '船司线上'}
    status_labels = {'queued': '查询中', 'running': '查询中', 'failed': '失败',
                     'timeout': '超时'}
    candidates = []
    for row in rows:
        payload = row.get('payload') if isinstance(row, dict) else None
        if (not isinstance(payload, dict) or row.get('kind') != USER_ACTIVITY_NOTIFICATION_KIND
                or payload.get('event_type') != SALES_SEARCH_EVENT):
            continue
        event_id = str(row.get('entity_id') or '').strip()
        if event_id:
            candidates.append((row, event_id))
    if not candidates:
        return
    event_ids = sorted({event_id for _, event_id in candidates})
    placeholders = ','.join('?' for _ in event_ids)
    events = [dict(row) for row in connection.execute(
        "SELECT event_id,user_id,event_type,properties_json,result_count "
        f"FROM user_activity_events WHERE event_id IN ({placeholders})", event_ids)]
    _attach_search_result_counts(connection, events)
    by_event = {str(event['event_id']): event for event in events}
    for row, event_id in candidates:
        event = by_event.get(event_id)
        if not event:
            continue
        details = decode_properties(event.get('properties_json'))
        counts = event.get('result_counts') or {}
        fragments = []
        total = 0
        pending = False
        for kind in SEARCH_RESULT_KINDS:
            item = counts.get(kind) or {}
            status = str(item.get('status') or 'not_requested')
            if status == 'not_requested':
                continue
            count = item.get('count')
            if count is None:
                fragments.append(result_labels[kind] + ' ' + status_labels.get(status, '未完成'))
                pending = pending or status in ('queued', 'running')
            else:
                value = max(0, int(count or 0))
                total += value
                fragments.append(result_labels[kind] + f' {value} 条')
        if not fragments:
            continue
        route = ' → '.join(str(value) for value in (details.get('pol'), details.get('pod')) if value)
        base = f"{row.get('actor_name') or event.get('user_id') or '用户'} 查询 {route or details.get('q') or '运价'}"
        row['result_counts'] = counts
        row['summary'] = _clip(base + '，' + ' / '.join(fragments) + (f'，已返回 {total} 条' if pending else f'，共 {total} 条'), 235)


def _recent_rows(connection, since, hide_admin=False):
    json_object = _json_object_function(connection)
    json_cast = _json_object_cast(connection)
    admin_clause = (" AND e.role NOT IN ('superadmin','admin') AND e.user_id NOT IN "
                    "(SELECT user_id FROM operators WHERE role IN ('superadmin','admin'))") if hide_admin else ""
    rows = [dict(row) for row in connection.execute(
        "SELECT e.event_id,e.user_id,e.role,e.event_type,e.event_date,e.properties_json,"
        "e.result_count,e.client_ip,e.created_at,COALESCE(o.display_name,o.name,e.user_id) AS display_name "
        "FROM user_activity_events e LEFT JOIN operators o ON o.user_id=e.user_id "
        "WHERE e.event_date>=?" + admin_clause +
        " ORDER BY e.created_at DESC,e.event_id DESC", (since,))]
    rows.extend(dict(row) for row in connection.execute(
        "SELECT e.event_id,e.user_id,e.role,'quote_usage' AS event_type,e.event_date,"
        f"{json_object}('quote_kind',e.quote_kind,'item_count',e.item_count,'field_type',e.field_type){json_cast} AS properties_json,"
        "NULL AS result_count,e.client_ip,e.created_at,COALESCE(o.display_name,o.name,e.user_id) AS display_name "
        "FROM quote_usage_events e LEFT JOIN operators o ON o.user_id=e.user_id WHERE e.event_date>=?" + admin_clause,
        (since,)))
    return rows


def summary(connection, query):
    options = analytics_query(query)
    today = datetime.now(BUSINESS_TIMEZONE).date()
    since = (today - timedelta(days=options["days"] - 1)).isoformat()
    metric_since = (today - timedelta(days=max(options["days"], 30) - 1)).isoformat()
    metric_rows = _recent_rows(connection, metric_since, options["hide_admin"])
    rows = [row for row in metric_rows if row["event_date"] >= since]
    _attach_search_result_counts(connection, rows)
    daily_users = defaultdict(set)
    daily_events = Counter()
    daily_searches = Counter()
    daily_page_opens = Counter()
    daily_zero_results = Counter()
    top_pods = Counter()
    top_pols = Counter()
    top_routes = Counter()
    zero_results = 0
    search_users = set()
    for row in rows:
        daily_users[row["event_date"]].add(row["user_id"])
        daily_events[row["event_date"]] += 1
        if row["event_type"] == PAGE_OPEN_EVENT:
            daily_page_opens[row["event_date"]] += 1
        if row["event_type"] != SALES_SEARCH_EVENT:
            continue
        search_users.add(row["user_id"])
        daily_searches[row["event_date"]] += 1
        props = decode_properties(row["properties_json"])
        for field, counter in (("pod", top_pods), ("pol", top_pols), ("route", top_routes)):
            for value in str(props.get(field) or "").split(","):
                if value.strip():
                    counter[value.strip()] += 1
        result_counts = row.get('result_counts') or {}
        result_values = [item.get('count') for item in result_counts.values()
                         if item.get('count') is not None]
        pending = any(item.get('status') in ('queued', 'running') for item in result_counts.values())
        if result_values and sum(result_values) == 0 and not pending:
            zero_results += 1
            daily_zero_results[row["event_date"]] += 1
    dates = [(today - timedelta(days=offset)).isoformat()
             for offset in reversed(range(options["days"]))]
    daily = [{"date": day, "active_users": len(daily_users[day]),
              "events": daily_events[day], "page_opens": daily_page_opens[day],
              "searches": daily_searches[day],
              "zero_result_searches": daily_zero_results[day]}
             for day in dates]
    return ok({
        "days": options["days"], "since": since, "through": today.isoformat(),
        "dau": len({row["user_id"] for row in metric_rows if row["event_date"] == today.isoformat()}),
        "wau": len({row["user_id"] for row in metric_rows if row["event_date"] >= (today - timedelta(days=6)).isoformat()}),
        "mau": len({row["user_id"] for row in metric_rows if row["event_date"] >= (today - timedelta(days=29)).isoformat()}),
        "search_users": len(search_users),
        "events": len(rows), "page_opens": sum(daily_page_opens.values()),
        "searches": sum(daily_searches.values()),
        "zero_result_searches": zero_results, "daily": daily,
        "top": {
            "pods": [{"value": value, "count": count} for value, count in top_pods.most_common(10)],
            "pols": [{"value": value, "count": count} for value, count in top_pols.most_common(10)],
            "routes": [{"value": value, "count": count} for value, count in top_routes.most_common(10)],
        },
    })


def events(connection, query):
    options = analytics_query(query)
    today = datetime.now(BUSINESS_TIMEZONE).date()
    since = (today - timedelta(days=options["days"] - 1)).isoformat()
    clauses = ["e.event_date>=?"]
    args = [since]
    if options["event_type"]:
        clauses.append("e.event_type=?")
        args.append(options["event_type"])
    if options["user_id"]:
        clauses.append("e.user_id=?")
        args.append(options["user_id"])
    if options["hide_admin"]:
        clauses.append("e.role NOT IN ('superadmin','admin')")
        clauses.append("e.user_id NOT IN (SELECT user_id FROM operators WHERE role IN ('superadmin','admin'))")
    where = " WHERE " + " AND ".join(clauses)
    total = connection.execute(
        "SELECT COUNT(*) FROM user_activity_events e" + where, args).fetchone()[0]
    rows = [dict(row) for row in connection.execute(
        "SELECT e.event_id,e.user_id,COALESCE(o.display_name,o.name,e.user_id) AS display_name,"
        "e.role,e.event_type,e.event_date,e.properties_json,e.result_count,e.client_ip,e.created_at "
        "FROM user_activity_events e LEFT JOIN operators o ON o.user_id=e.user_id" + where +
        " ORDER BY e.created_at DESC,e.event_id DESC LIMIT ? OFFSET ?",
        [*args, options["limit"], options["offset"]])]
    for row in rows:
        row["properties"] = decode_properties(row.pop("properties_json"))
    _attach_search_result_counts(connection, rows)
    return ok({"rows": rows, "total": total, **options})


def timeline(connection, query):
    options = analytics_query(query)
    today = datetime.now(BUSINESS_TIMEZONE).date()
    since = (today - timedelta(days=options["days"] - 1)).isoformat()
    json_object = _json_object_function(connection)
    json_cast = _json_object_cast(connection)
    unified = (
        "SELECT e.event_id,'activity' AS source,"
        "CASE WHEN e.event_type='page_open' THEN 'access' ELSE 'query' END AS category,"
        "e.event_type AS action,e.user_id,COALESCE(o.display_name,o.name,e.user_id) AS display_name,"
        "e.role,e.user_id AS actor_id,COALESCE(o.display_name,o.name,e.user_id) AS actor_name,"
        "e.properties_json AS detail_json,e.result_count,e.client_ip,e.created_at "
        "FROM user_activity_events e LEFT JOIN operators o ON o.user_id=e.user_id "
        "UNION ALL "
        "SELECT e.event_id,'quote' AS source,'quote' AS category,e.action,e.user_id,"
        "COALESCE(o.display_name,o.name,e.user_id),e.role,e.user_id,"
        "COALESCE(o.display_name,o.name,e.user_id),"
        f"{json_object}('quote_kind',e.quote_kind,'item_count',e.item_count,'field_type',e.field_type){json_cast},"
        "NULL,e.client_ip,e.created_at FROM quote_usage_events e "
        "LEFT JOIN operators o ON o.user_id=e.user_id "
        "UNION ALL "
        "SELECT e.event_id,'interaction' AS source,"
        "CASE WHEN e.event_type='page_view' THEN 'access' ELSE 'interaction' END AS category,e.event_type,e.user_id,"
        "COALESCE(o.display_name,o.name,e.user_id),e.role,e.user_id,"
        "COALESCE(o.display_name,o.name,e.user_id),e.properties_json,"
        "NULL,e.client_ip,e.created_at FROM user_interaction_events e "
        "LEFT JOIN operators o ON o.user_id=e.user_id "
        "UNION ALL "
        "SELECT e.event_id,'account' AS source,"
        "CASE WHEN e.action LIKE 'login_%' OR e.action LIKE 'security_%' "
        "OR e.action IN ('password_changed','account_registered') THEN 'security' ELSE 'management' END,"
        "e.action,e.user_id,COALESCE(o.display_name,o.name,e.user_id),COALESCE(o.role,''),"
        "e.actor_id,e.actor_name,e.detail_json,NULL,'',e.created_at "
        "FROM account_events e LEFT JOIN operators o ON o.user_id=e.user_id"
    )
    clauses = ["substr(created_at,1,10)>=?"]
    args = [since]
    if options["user_id"]:
        clauses.append("user_id=?")
        args.append(options["user_id"])
    if options["hide_admin"]:
        clauses.append("COALESCE(role,'') NOT IN ('superadmin','admin')")
        clauses.append("actor_id NOT IN (SELECT user_id FROM operators WHERE role IN ('superadmin','admin'))")
    if options["category"]:
        clauses.append("category=?")
        args.append(options["category"])
    if options["q"]:
        escaped = options["q"].replace("!", "!!").replace("%", "!%").replace("_", "!_")
        clauses.append("LOWER(COALESCE(display_name,'') || ' ' || COALESCE(actor_name,'') || ' ' || "
                       "COALESCE(action,'') || ' ' || COALESCE(detail_json,'')) LIKE LOWER(?) ESCAPE '!'")
        args.append("%" + escaped + "%")
    where = " WHERE " + " AND ".join(clauses)
    if options["display_mode"] == "account":
        grouped = "SELECT user_id,MAX(display_name) AS display_name,MAX(role) AS role," \
                  "COUNT(*) AS event_count,MAX(created_at) AS latest_at " \
                  "FROM (" + unified + ") timeline" + where + " GROUP BY user_id"
        total = connection.execute("SELECT COUNT(*) FROM (" + grouped + ") account_rows", args).fetchone()[0]
        rows = [dict(row) for row in connection.execute(
            "SELECT * FROM (" + grouped + ") account_rows "
            "ORDER BY replace(latest_at,'T',' ') DESC,user_id LIMIT ? OFFSET ?",
            [*args, options["limit"], options["offset"]])]
        return ok({"rows": rows, "total": total, **options})
    total = connection.execute("SELECT COUNT(*) FROM (" + unified + ") timeline" + where, args).fetchone()[0]
    rows = [dict(row) for row in connection.execute(
        "SELECT * FROM (" + unified + ") timeline" + where +
        " ORDER BY replace(created_at,'T',' ') DESC,event_id DESC LIMIT ? OFFSET ?",
        [*args, options["limit"], options["offset"]])]
    for row in rows:
        details = decode_properties(row.pop("detail_json"))
        row["details"] = details
        if row["source"] == "account":
            row["client_ip"] = str(details.get("client_ip") or "")
    _attach_search_result_counts(connection, rows)
    return ok({"rows": rows, "total": total, **options})

