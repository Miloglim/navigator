"""Read account query-selection habits from the authenticated search event log."""
import json
from datetime import date, timedelta

import manualdb
from core.activity_contracts import SALES_SEARCH_EVENT
from core.sales_port_habit_contracts import (
    SALES_PORT_HABIT_KIND_CARRIER,
    SALES_PORT_HABIT_KIND_GROUP,
    SALES_PORT_HABIT_KIND_PORT,
    SALES_PORT_HABITS_DAYS,
)
from services.sales_port_habits import port_habit_limit, summarize_port_habits


def read(connection, user_id: str, limit=None, now: str | None = None) -> dict:
    if not user_id:
        raise PermissionError("请先登录")
    limit = port_habit_limit(limit)
    current_date = date.fromisoformat(str(now or manualdb.now_cn())[:10])
    cutoff = (current_date - timedelta(days=SALES_PORT_HABITS_DAYS - 1)).isoformat()
    rows = connection.execute(
        "SELECT properties_json,event_date,created_at FROM user_activity_events "
        "WHERE user_id=? AND event_type=? AND event_date>=? "
        "ORDER BY created_at DESC",
        (user_id, SALES_SEARCH_EVENT, cutoff),
    ).fetchall()
    events = []
    for row in rows:
        try:
            properties = json.loads(row["properties_json"] or "{}")
        except (TypeError, ValueError, json.JSONDecodeError):
            # Legacy malformed analytics rows are skipped; a read must not fail all habits.
            continue
        events.append({"properties": properties, "event_date": row["event_date"],
                       "created_at": row["created_at"]})

    master = manualdb.get_master(connection)

    def resolve(side, token):
        decision = master.name_resolver.resolve(side, token)
        if decision["status"] != "resolved" or not decision.get("canonical"):
            return None
        name = decision["canonical"]
        kind = {
            "port": SALES_PORT_HABIT_KIND_PORT,
            "port_group": SALES_PORT_HABIT_KIND_GROUP,
            "carrier": SALES_PORT_HABIT_KIND_CARRIER,
        }.get(decision["entity"], "")
        return name, kind

    return summarize_port_habits(events, resolve, limit=limit, as_of=current_date)
