"""Account-scoped route watch persistence and published quote refresh aggregation."""
import json
import math
import uuid
from collections import Counter, defaultdict
from collections.abc import Mapping
from datetime import date, datetime, timedelta

import manualdb
from core.route_update_contracts import (
    ROUTE_UPDATE_DEFAULT_DAYS,
    ROUTE_UPDATE_DEFAULT_LIMIT,
    ROUTE_UPDATE_EXPIRING_DAYS,
    ROUTE_UPDATE_HISTORY_DEPTH,
    ROUTE_INQUIRY_TASK_LIMIT,
    ROUTE_UPDATE_MAX_DAYS,
    ROUTE_UPDATE_MAX_LIMIT,
    ROUTE_UPDATE_SOURCE_ROW_LIMIT,
    ROUTE_UPDATE_SUGGESTION_LIMIT,
    ROUTE_WATCH_MAX,
)
from services.route_updates import (CURRENT_RATE_STATUS, aggregate_route_updates,
                                    record_matches_watch, route_watch_request)
from services.sales_port_habits import split_port_query
from core.sales_port_habit_contracts import SALES_PORT_HABITS_HALF_LIFE_DAYS


def _today(now=None) -> date:
    return date.fromisoformat(str(now or manualdb.now_cn())[:10])


def _limit(value, default, maximum):
    try:
        return max(1, min(int(value or default), maximum))
    except (TypeError, ValueError) as error:
        raise ValueError("数量必须是整数") from error


def _watch_dict(row: Mapping | dict) -> dict:
    value = dict(row)
    kind = str(value.get("kind") or "")
    if kind == "lane":
        label = f'{value.get("pol") or ""} → {value.get("pod") or ""}'
        if value.get("route"):
            label += " · " + str(value["route"])
    else:
        label = str(value.get(kind) or "")
    return {"watch_id": str(value.get("watch_id") or ""), "kind": kind,
            "pol": str(value.get("pol") or ""), "pod": str(value.get("pod") or ""),
            "route": str(value.get("route") or ""), "label": label,
            "created_at": str(value.get("created_at") or "")}


def _resolver(connection):
    master = manualdb.get_master(connection)
    def resolve(field, name):
        decision = master.name_resolver.resolve(field, str(name or ""))
        return decision.get("canonical") if decision.get("status") == "resolved" else None
    return master, resolve


def watches(connection, user_id):
    return [_watch_dict(row) for row in connection.execute(
        "SELECT watch_id,kind,pol,pod,route,created_at FROM sales_route_watches "
        "WHERE user_id=? ORDER BY created_at,watch_id", (user_id,)).fetchall()]


def add_watch(connection, user_id, body):
    _, resolve = _resolver(connection)
    watch = route_watch_request(body, resolve)
    existing = connection.execute(
        "SELECT watch_id,created_at FROM sales_route_watches WHERE user_id=? AND kind=? AND pol=? AND pod=? AND route=?",
        (user_id, watch["kind"], watch["pol"], watch["pod"], watch["route"]),
    ).fetchone()
    if existing:
        return _watch_dict({"watch_id": existing["watch_id"], "created_at": existing["created_at"], **watch})
    count = connection.execute("SELECT COUNT(*) FROM sales_route_watches WHERE user_id=?", (user_id,)).fetchone()[0]
    if int(count) >= ROUTE_WATCH_MAX:
        raise ValueError(f"最多关注 {ROUTE_WATCH_MAX} 个港口、航线或常用航线")
    stamp = manualdb.now_cn()
    watch_id = "watch_" + uuid.uuid4().hex
    try:
        connection.execute(
            "INSERT INTO sales_route_watches(watch_id,user_id,kind,pol,pod,route,created_at) VALUES(?,?,?,?,?,?,?)",
            (watch_id, user_id, watch["kind"], watch["pol"], watch["pod"], watch["route"], stamp),
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    return _watch_dict({"watch_id": watch_id, "created_at": stamp, **watch})


def delete_watch(connection, user_id, watch_id):
    result = connection.execute("DELETE FROM sales_route_watches WHERE user_id=? AND watch_id=?", (user_id, watch_id))
    connection.commit()
    if result.rowcount != 1:
        raise ValueError("关注项不存在")
    return {"deleted": True}


def suggestions(connection, user_id, limit=ROUTE_UPDATE_SUGGESTION_LIMIT):
    cutoff = (_today() - timedelta(days=29)).isoformat()
    rows = connection.execute(
        "SELECT properties_json,created_at,event_date FROM user_activity_events WHERE user_id=? AND event_type='sales_search' "
        "AND event_date>=? ORDER BY created_at DESC", (user_id, cutoff),
    ).fetchall()
    _, resolve = _resolver(connection)
    scores = defaultdict(float)
    counts = Counter()
    last_seen = {}
    for row in rows:
        try:
            properties = json.loads(row["properties_json"] or "{}")
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
        try:
            age_days = max(0, (_today() - date.fromisoformat(str(row["event_date"] or "")[:10])).days)
        except ValueError:
            continue  # Legacy rows without a valid event date cannot be ranked by recency.
        weight = math.pow(0.5, age_days / SALES_PORT_HABITS_HALF_LIFE_DAYS)
        pols = [resolve("pol", value) for value in split_port_query(properties.get("pol"))]
        pods = [resolve("pod", value) for value in split_port_query(properties.get("pod"))]
        route = resolve("route", properties.get("route")) if properties.get("route") else None
        pols = list(dict.fromkeys(value for value in pols if value))
        pods = list(dict.fromkeys(value for value in pods if value))
        targets = set()
        if pols and pods:
            for pol in pols:
                for pod in pods:
                    targets.add(("lane", pol, pod, route or ""))
        searched_at = str(row["created_at"] or "")
        for target in targets:
            scores[target] += weight
            counts[target] += 1
            last_seen[target] = max(last_seen.get(target, ""), searched_at)
    output = []
    ranked = sorted(scores, key=lambda target: (scores[target], counts[target], last_seen.get(target, "")),
                    reverse=True)[:limit]
    for kind, pol, pod, route in ranked:
        label = f"{pol} → {pod}" + (f" · {route}" if route else "")
        output.append({
            "kind": kind,
            "pol": pol,
            "pod": pod,
            "route": route,
            "label": label,
            "count": counts[(kind, pol, pod, route)],
            "score": round(scores[(kind, pol, pod, route)], 3),
            "last_searched_at": last_seen.get((kind, pol, pod, route), ""),
        })
    return output


def _record_conditions(watches):
    clauses, args = [], []
    for watch in watches:
        kind = watch["kind"]
        if kind == "pol":
            clauses.append("pol=?"); args.append(watch["pol"])
        elif kind == "pod":
            clauses.append("pod=?"); args.append(watch["pod"])
        elif kind == "route":
            clauses.append("route=?"); args.append(watch["route"])
        elif kind == "lane":
            clause = "pol=? AND pod=?"
            values = [watch["pol"], watch["pod"]]
            if watch["route"]:
                clause += " AND route=?"
                values.append(watch["route"])
            clauses.append("(" + clause + ")"); args.extend(values)
    return " OR ".join(clauses), args


def _history_rows(connection, rows):
    keys = list(dict.fromkeys(str(row.get("supersedes") or "") for row in rows if row.get("supersedes")))
    output = {}
    seen = set(keys)
    pending = keys
    for _ in range(ROUTE_UPDATE_HISTORY_DEPTH):
        if not pending:
            break
        next_keys = []
        for start in range(0, len(pending), 300):
            chunk = pending[start:start + 300]
            placeholders = ",".join("?" for _ in chunk)
            for row in connection.execute(
                "SELECT content_key,pol,pod,route,carrier,container_type,price_usd,currency,valid_from,valid_to,"
                "entry_id,synced_at,supersedes FROM freight_items "
                f"WHERE content_key IN ({placeholders})", chunk,
            ):
                value = dict(row)
                output[str(value["content_key"])] = value
                parent = str(value.get("supersedes") or "")
                if parent and parent not in seen:
                    seen.add(parent)
                    next_keys.append(parent)
        pending = next_keys
    return output


def _epoch_iso(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    if number <= 0:
        return ""
    if number > 10_000_000_000:
        number /= 1000
    try:
        return datetime.fromtimestamp(number).strftime("%Y-%m-%d %H:%M:%S")
    except (OSError, OverflowError, ValueError):
        return ""


def _company_container(unit):
    value = str(unit or "").strip().upper()
    if value in ("40DC", "40DV"):
        return "40GP"
    if value in ("40HQ", "40HC"):
        return "40HQ/HC"
    if value in ("NOR", "40NOR"):
        return "40NOR"
    if value in ("45HQ", "45HC", "45HQ/HC"):
        return "45HQ/HC"
    return value


def _company_inquiries(connection, user_id, watch_rows, now_epoch):
    """Attach current-year company inquiry prices to matching route watches."""
    if not watch_rows:
        return {}
    cutoff = int(datetime.fromtimestamp(now_epoch).replace(
        month=1, day=1, hour=0, minute=0, second=0, microsecond=0).timestamp())
    rows = connection.execute(
        "SELECT t.task_id,t.created_at,t.query_json,r.pair_key,r.items_json "
        "FROM company_rate_tasks t JOIN company_rate_results r ON r.task_id=t.task_id "
        "WHERE t.user_id=? AND t.kind='company' AND t.status IN ('complete','partial') "
        "AND t.created_at>=? ORDER BY t.created_at DESC,r.created_at DESC LIMIT ?",
        (user_id, cutoff, ROUTE_INQUIRY_TASK_LIMIT),
    ).fetchall()
    if not rows:
        return {}
    _, resolve = _resolver(connection)
    output = {}
    seen = set()
    for row in rows:
        try:
            query = json.loads(row["query_json"] or "{}")
            items = json.loads(row["items_json"] or "[]")
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
        if not isinstance(query, dict) or not isinstance(items, list):
            continue
        canonical_by_id = {}
        for mapping in query.get("resolved_mappings") or []:
            if not isinstance(mapping, dict):
                continue
            side = str(mapping.get("kind") or "")
            field = "pol" if side == "起运港" else "pod" if side == "目的港" else ""
            if not field:
                continue
            canonical = resolve(field, mapping.get("input"))
            if canonical:
                canonical_by_id[(field, str(mapping.get("id") or ""))] = canonical
        try:
            pol_id, pod_id = str(row["pair_key"] or "").split(":", 1)
        except ValueError:
            continue
        pol = canonical_by_id.get(("pol", pol_id), "")
        pod = canonical_by_id.get(("pod", pod_id), "")
        if not pol or not pod:
            continue
        query_at = _epoch_iso(row["created_at"])
        for item in items:
            if not isinstance(item, dict):
                continue
            valid_from = _epoch_iso(item.get("valid_from"))
            valid_to = _epoch_iso(item.get("valid_to"))
            try:
                valid_to_epoch = float(item.get("valid_to") or 0)
            except (TypeError, ValueError):
                valid_to_epoch = 0
            active = True
            if valid_to_epoch > 0:
                valid_to_epoch = valid_to_epoch / 1000 if valid_to_epoch > 10_000_000_000 else valid_to_epoch
                active = valid_to_epoch >= now_epoch
            carrier_info = item.get("carrier_info") or item.get("carrierInfo") or {}
            carrier = str(carrier_info.get("carrier_code") or carrier_info.get("carrierCode")
                          or carrier_info.get("name") or carrier_info.get("carrier_name") or "未标船司")
            route = str(item.get("route") or item.get("route_name") or "")
            for price in item.get("product_price") or []:
                if not isinstance(price, dict) or price.get("show_price") in (None, ""):
                    continue
                try:
                    amount = float(str(price.get("show_price")).replace(",", ""))
                except (TypeError, ValueError):
                    continue
                container = _company_container(price.get("price_unit"))
                if not container:
                    continue
                record = {"pol": pol, "pod": pod, "route": route,
                          "carrier": carrier, "container_type": container}
                for watch in watch_rows:
                    if not record_matches_watch(record, watch):
                        continue
                    key = (watch["watch_id"], row["task_id"], pol, pod, route, carrier,
                           container, amount, str(price.get("currency_code") or "USD"),
                           valid_from, valid_to)
                    if key in seen:
                        continue
                    seen.add(key)
                    inquiry = output.setdefault(watch["watch_id"], {
                        "task_id": str(row["task_id"]), "queried_at": query_at,
                        "prices": [], "active_prices": [], "lowest_by_container": {},
                    })
                    point = {"task_id": str(row["task_id"]), "queried_at": query_at,
                             "pol": pol, "pod": pod, "route": route, "carrier": carrier,
                             "container_type": container, "price": amount,
                             "currency": str(price.get("currency_code") or "USD"),
                             "valid_from": valid_from, "valid_to": valid_to}
                    inquiry["prices"].append(point)
                    if not active:
                        continue
                    inquiry["active_prices"].append(point)
                    current = inquiry["lowest_by_container"].get(container)
                    if current is None or amount < current["price"]:
                        inquiry["lowest_by_container"][container] = point
    return output


def updates(connection, user_id, days=None, limit=None, now=None):
    window_days = _limit(days, ROUTE_UPDATE_DEFAULT_DAYS, ROUTE_UPDATE_MAX_DAYS)
    result_limit = _limit(limit, ROUTE_UPDATE_DEFAULT_LIMIT, ROUTE_UPDATE_MAX_LIMIT)
    watch_rows = watches(connection, user_id)
    if not watch_rows:
        return {"rows": [], "total": 0, "unread": 0, "watches": [], "suggestions": suggestions(connection, user_id),
                "window_days": window_days}
    where, args = _record_conditions(watch_rows)
    sql = ("SELECT id,entry_id,content_key,pol,pod,route,carrier,container_type,price_usd,currency,"
           "valid_from,valid_to,etd,service_name,destination_terminal,synced_at,source_group,supersedes,status "
           "FROM freight_items "
           "WHERE record_type='rates' AND status=? AND (" + where + ") "
           "ORDER BY synced_at DESC,id DESC LIMIT ?")
    records = [dict(row) for row in connection.execute(
        sql, [CURRENT_RATE_STATUS, *args, ROUTE_UPDATE_SOURCE_ROW_LIMIT]).fetchall()]
    today = _today(now)
    now_text = str(now or manualdb.now_cn())
    try:
        now_epoch = datetime.strptime(now_text[:19], "%Y-%m-%d %H:%M:%S").timestamp()
    except ValueError:
        now_epoch = datetime.now().timestamp()
    inquiries = _company_inquiries(connection, user_id, watch_rows, now_epoch)
    watch_rows = [{**watch, "inquiry": inquiries.get(watch["watch_id"], {
        "queried_at": "", "prices": [], "active_prices": [], "lowest_by_container": {},
    })} for watch in watch_rows]
    rows = aggregate_route_updates(records, watch_rows, _history_rows(connection, records),
                                   today, today - timedelta(days=window_days - 1))
    total = len(rows)
    read = connection.execute("SELECT last_viewed_at FROM sales_route_update_reads WHERE user_id=?", (user_id,)).fetchone()
    last_viewed = str(read["last_viewed_at"] or "") if read else ""
    unread = sum(1 for row in rows if not last_viewed or row["updated_at"] > last_viewed)
    return {"rows": rows[:result_limit], "total": total, "unread": unread, "watches": watch_rows,
            "suggestions": suggestions(connection, user_id), "window_days": window_days,
            "last_viewed_at": last_viewed, "expiring_days": ROUTE_UPDATE_EXPIRING_DAYS}


def mark_read(connection, user_id, now=None):
    stamp = str(now or manualdb.now_cn())
    connection.execute(
        "INSERT INTO sales_route_update_reads(user_id,last_viewed_at,updated_at) VALUES(?,?,?) "
        "ON CONFLICT(user_id) DO UPDATE SET last_viewed_at=excluded.last_viewed_at,updated_at=excluded.updated_at",
        (user_id, stamp, stamp),
    )
    connection.commit()
    return {"last_viewed_at": stamp}
