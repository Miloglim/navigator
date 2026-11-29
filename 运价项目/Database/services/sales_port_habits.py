"""Pure aggregation rules for account-scoped sales query selections."""
import math
import re
from collections.abc import Callable, Iterable, Mapping
from datetime import date

from core.sales_port_habit_contracts import (
    SALES_PORT_HABIT_KIND_CARRIER,
    SALES_PORT_HABIT_KIND_GROUP,
    SALES_PORT_HABIT_KIND_PORT,
    SALES_PORT_HABIT_SIDES,
    SALES_PORT_HABITS_DAYS,
    SALES_PORT_HABITS_DEFAULT_LIMIT,
    SALES_PORT_HABITS_HALF_LIFE_DAYS,
    SALES_PORT_HABITS_RECENT_BURST_MIN,
    SALES_PORT_HABITS_RECENT_DAYS,
    SALES_PORT_HABITS_MAX_LIMIT,
)


PORT_QUERY_SPLIT = re.compile(r"[,，;；\n]+")


def port_habit_limit(value) -> int:
    try:
        parsed = int(value or SALES_PORT_HABITS_DEFAULT_LIMIT)
    except (TypeError, ValueError) as error:
        raise ValueError("limit 必须是整数") from error
    return max(1, min(parsed, SALES_PORT_HABITS_MAX_LIMIT))


def split_port_query(value) -> list[str]:
    return [token.strip() for token in PORT_QUERY_SPLIT.split(str(value or "")) if token.strip()]


def summarize_port_habits(
    events: Iterable[Mapping],
    resolver: Callable[[str, str], tuple[str, str] | None],
    *,
    limit: int = SALES_PORT_HABITS_DEFAULT_LIMIT,
    as_of: date | None = None,
) -> dict:
    """Count one canonical target at most once per side and search event."""
    stats: dict[tuple[str, str, str], dict] = {}
    as_of = as_of or date.today()
    for event in events:
        properties = event.get("properties") or {}
        if not isinstance(properties, Mapping):
            continue
        searched_at = str(event.get("created_at") or "")
        try:
            age_days = max(0, (as_of - date.fromisoformat(str(event.get("event_date") or ""))).days)
        except ValueError:
            continue  # Invalid legacy dates cannot be ranked as recent usage.
        weight = math.pow(0.5, age_days / SALES_PORT_HABITS_HALF_LIFE_DAYS)
        seen = set()
        for side in SALES_PORT_HABIT_SIDES:
            for token in split_port_query(properties.get(side)):
                resolved = resolver(side, token)
                if not resolved:
                    continue
                name, kind = resolved
                if not name or kind not in (SALES_PORT_HABIT_KIND_PORT, SALES_PORT_HABIT_KIND_GROUP,
                                            SALES_PORT_HABIT_KIND_CARRIER):
                    continue
                key = (side, name, kind)
                if key in seen:
                    continue
                seen.add(key)
                item = stats.setdefault(key, {
                    "name": name,
                    "kind": kind,
                    "count": 0,
                    "recent_count": 0,
                    "score": 0.0,
                    "last_searched_at": "",
                })
                item["count"] += 1
                if age_days < SALES_PORT_HABITS_RECENT_DAYS:
                    item["recent_count"] += 1
                item["score"] += weight
                if searched_at > item["last_searched_at"]:
                    item["last_searched_at"] = searched_at

    result = {"window_days": SALES_PORT_HABITS_DAYS,
              "half_life_days": SALES_PORT_HABITS_HALF_LIFE_DAYS,
              "recent_days": SALES_PORT_HABITS_RECENT_DAYS,
              "recent_burst_min": SALES_PORT_HABITS_RECENT_BURST_MIN,
              "pol": [], "pod": [], "carrier": []}
    for side in SALES_PORT_HABIT_SIDES:
        rows = [item for (item_side, _, _), item in stats.items() if item_side == side]
        rows.sort(key=lambda item: item["name"])
        rows.sort(key=lambda item: item["count"], reverse=True)
        rows.sort(key=lambda item: item["last_searched_at"], reverse=True)
        rows.sort(key=lambda item: item["score"], reverse=True)
        rows.sort(key=lambda item: (item["recent_count"] >= SALES_PORT_HABITS_RECENT_BURST_MIN,
                                    item["recent_count"] if item["recent_count"] >= SALES_PORT_HABITS_RECENT_BURST_MIN else 0),
                  reverse=True)
        result[side] = [{**{key: value for key, value in item.items() if key != "score"},
                         "score": round(item["score"], 3)} for item in rows[:limit]]
    return result
