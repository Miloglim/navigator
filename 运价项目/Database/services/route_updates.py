"""Pure validation, matching and quote-change aggregation for route updates."""
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from datetime import date

from core.route_update_contracts import ROUTE_UPDATE_EXPIRING_DAYS, ROUTE_UPDATE_HISTORY_DEPTH, ROUTE_WATCH_KINDS


CURRENT_RATE_STATUS = "当前生效"
CHANGE_PRIORITY = {"price_down": 0, "new": 1, "price_up": 2, "no_change": 3}


def _date(value) -> date | None:
    text = str(value or "").strip()[:10]
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def route_watch_request(body: Mapping, resolve: Callable[[str, str], str | None]) -> dict:
    allowed = {"kind", "pol", "pod", "route"}
    unexpected = set(body) - allowed
    if unexpected:
        raise ValueError("关注项包含未允许字段：" + "、".join(sorted(unexpected)))
    kind = str(body.get("kind") or "").strip()
    if kind not in ROUTE_WATCH_KINDS:
        raise ValueError("请选择关注类型")
    raw = {"pol": str(body.get("pol") or "").strip(), "pod": str(body.get("pod") or "").strip(),
           "route": str(body.get("route") or "").strip()}
    if kind == "lane" and (not raw["pol"] or not raw["pod"]):
        raise ValueError("常用航线需要同时选择起运港和目的港")
    if kind in {"pol", "pod", "route"} and not raw[kind]:
        raise ValueError({"pol": "请选择起运港", "pod": "请选择目的港", "route": "请选择航线"}[kind])
    resolved = {"pol": "", "pod": "", "route": ""}
    resolve_fields = {"pol": ("pol",), "pod": ("pod",), "route": ("route",), "lane": ("pol", "pod", "route")}[kind]
    for field in resolve_fields:
        if not raw[field]:
            continue
        canonical = str(resolve(field, raw[field]) or "").strip()
        if not canonical:
            raise ValueError({"pol": "起运港不在主数据", "pod": "目的港不在主数据", "route": "航线不在主数据"}[field])
        resolved[field] = canonical
    label = (" → ".join(value for value in (resolved["pol"], resolved["pod"]) if value)
             if kind == "lane" else resolved[kind])
    if kind == "lane" and resolved["route"]:
        label += " · " + resolved["route"]
    return {"kind": kind, **resolved, "label": label}


def record_matches_watch(record: Mapping, watch: Mapping) -> bool:
    kind = str(watch.get("kind") or "")
    if kind == "pol":
        return str(record.get("pol") or "") == str(watch.get("pol") or "")
    if kind == "pod":
        return str(record.get("pod") or "") == str(watch.get("pod") or "")
    if kind == "route":
        return str(record.get("route") or "") == str(watch.get("route") or "")
    if kind == "lane":
        if str(record.get("pol") or "") != str(watch.get("pol") or ""):
            return False
        if str(record.get("pod") or "") != str(watch.get("pod") or ""):
            return False
        wanted_route = str(watch.get("route") or "")
        return not wanted_route or str(record.get("route") or "") == wanted_route
    return False


def matching_watch_labels(record: Mapping, watches: Iterable[Mapping]) -> list[str]:
    return [str(watch.get("label") or watch.get("watch_id") or "") for watch in watches
            if record_matches_watch(record, watch)]


def price_history(row: Mapping, previous_by_key: Mapping[str, Mapping], max_depth: int) -> list[dict]:
    chain = [dict(row)]
    seen = {str(row.get("content_key") or "")}
    supersedes = str(row.get("supersedes") or "")
    while supersedes and supersedes not in seen and len(chain) < max_depth:
        previous = previous_by_key.get(supersedes)
        if previous is None:
            break
        version = dict(previous)
        chain.append(version)
        seen.add(supersedes)
        supersedes = str(version.get("supersedes") or "")
    points = []
    for version in reversed(chain):
        point = {
            "at": str(version.get("synced_at") or version.get("valid_from") or ""),
            "price": version.get("price_usd"),
            "currency": str(version.get("currency") or "USD"),
            "valid_from": str(version.get("valid_from") or ""),
            "valid_to": str(version.get("valid_to") or ""),
            "entry_id": str(version.get("entry_id") or ""),
            "is_current": str(version.get("content_key") or "") == str(row.get("content_key") or ""),
        }
        marker = (point["at"], point["price"], point["currency"])
        if points and (points[-1]["at"], points[-1]["price"], points[-1]["currency"]) == marker:
            points[-1] = point
        else:
            points.append(point)
    return points


def aggregate_route_updates(records: Iterable[Mapping], watches: Iterable[Mapping],
                            previous_by_key: Mapping[str, Mapping], today: date,
                            recent_since: date) -> list[dict]:
    watches = [dict(watch) for watch in watches]
    selected = defaultdict(dict)
    for source in records:
        record = dict(source)
        if str(record.get("status") or "") != CURRENT_RATE_STATUS:
            continue
        valid_to = _date(record.get("valid_to"))
        if valid_to and valid_to < today:
            continue
        matches = matching_watch_labels(record, watches)
        if not matches:
            continue
        lane_key = (str(record.get("pol") or ""), str(record.get("pod") or ""), str(record.get("route") or ""))
        offer_key = (
            lane_key,
            str(record.get("carrier") or ""),
            str(record.get("valid_from") or ""),
            str(record.get("valid_to") or ""),
            str(record.get("etd") or ""),
            str(record.get("service_name") or ""),
            str(record.get("destination_terminal") or ""),
            str(record.get("source_group") or ""),
        )
        container = str(record.get("container_type") or "其他")
        previous = selected[offer_key].get(container)
        rank = (str(record.get("synced_at") or ""), int(record.get("id") or 0))
        if previous and (str(previous.get("synced_at") or ""), int(previous.get("id") or 0)) > rank:
            continue
        record["_matches"] = matches
        selected[offer_key][container] = record

    result = []
    for offer_key, cabs in selected.items():
        rows = list(cabs.values())
        if not rows:
            continue
        changes = []
        entry_ids, source_groups = [], []
        cabs_out = {}
        histories_out = {}
        event_types = []
        for row in rows:
            container = str(row.get("container_type") or "其他")
            current_price = row.get("price_usd")
            cabs_out[container] = {
                "price": current_price,
                "currency": str(row.get("currency") or "USD"),
                "entry_id": str(row.get("entry_id") or ""),
            }
            histories_out[container] = price_history(row, previous_by_key, ROUTE_UPDATE_HISTORY_DEPTH)
            if row.get("entry_id"):
                entry_ids.append(str(row["entry_id"]))
            if row.get("source_group"):
                source_groups.append(str(row["source_group"]))
            previous = previous_by_key.get(str(row.get("supersedes") or ""))
            if previous is not None and current_price != previous.get("price_usd"):
                before = previous.get("price_usd")
                direction = "down" if current_price is not None and before is not None and current_price < before else "up"
                changes.append({
                    "container_type": container,
                    "before": before,
                    "after": current_price,
                    "direction": direction,
                    "currency": str(row.get("currency") or "USD"),
                    "before_at": str(previous.get("synced_at") or previous.get("valid_from") or ""),
                    "before_valid_from": str(previous.get("valid_from") or ""),
                    "before_valid_to": str(previous.get("valid_to") or ""),
                })
                event_types.append("price_down" if direction == "down" else "price_up")
            elif not row.get("supersedes") and (_date(row.get("synced_at")) or date.min) >= recent_since:
                event_types.append("new")
        valid_tos = [value for value in (_date(row.get("valid_to")) for row in rows) if value]
        valid_froms = [value for value in (_date(row.get("valid_from")) for row in rows) if value]
        expiring_days = min((value - today).days for value in valid_tos) if valid_tos else None
        if expiring_days is not None and expiring_days <= ROUTE_UPDATE_EXPIRING_DAYS:
            event_types.append("expiring")
        event_type = min((value for value in event_types if value != "expiring"),
                         key=lambda value: CHANGE_PRIORITY.get(value, 9), default="expiring" if "expiring" in event_types else "no_change")
        pol, pod, route = offer_key[0]
        carrier = offer_key[1]
        result.append({
            "pol": pol,
            "pod": pod,
            "route": route,
            "carrier": carrier,
            "updated_at": max(str(row.get("synced_at") or "") for row in rows),
            "valid_from": min(valid_froms).isoformat() if valid_froms else "",
            "valid_to": max(valid_tos).isoformat() if valid_tos else "",
            "etd": offer_key[4],
            "service_name": offer_key[5],
            "destination_terminal": offer_key[6],
            "expiring_days": expiring_days,
            "event_type": event_type,
            "changes": changes,
            "cabs": cabs_out,
            "price_history": histories_out,
            "entry_ids": list(dict.fromkeys(entry_ids)),
            "source_groups": list(dict.fromkeys(source_groups)),
            "matches": list(dict.fromkeys(label for row in rows for label in row.get("_matches", []))),
        })
    result.sort(key=lambda row: (row["updated_at"], row["pol"], row["pod"], row["carrier"]), reverse=True)
    return result
