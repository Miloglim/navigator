"""Queue the next independent history batch for groups with remaining messages."""
import argparse
import json
import sqlite3
from datetime import datetime
from pathlib import Path

from freight_flow.transport.production import Production
from freight_flow.transport.store import Store
from preflight_history_validity import existing_message_ids


ROOT = Path(__file__).resolve().parents[2]
RUNTIME = ROOT / "Skill" / "heartbeat-data" / "orchestrator"
DEFAULT_PLAN_GLOB = "history-*/preflight.json"
CLOSED_TASK_STATUSES = ("SUCCEEDED", "SKIPPED", "PARTIAL_REVIEW", "COALESCED", "HELD")


def active_history_groups(control_db):
    with sqlite3.connect(str(control_db)) as db:
        placeholders = ",".join("?" for _ in CLOSED_TASK_STATUSES)
        rows = db.execute(f"""
            SELECT DISTINCT r.lane
            FROM runs r
            JOIN tasks t ON t.run_id=r.id
            WHERE r.mode='history-batch' AND t.status NOT IN ({placeholders})
        """, CLOSED_TASK_STATUSES)
        return {row[0] for row in rows}


def history_processed(adapter, slug, start, end):
    return set(adapter.history_state(slug, start, end).get("processed_ids") or [])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", action="append", type=Path)
    parser.add_argument("--batch-size", type=int, default=3)
    parser.add_argument("--limit-groups", type=int, default=0)
    parser.add_argument("--trigger-prefix", default="history-20261021")
    args = parser.parse_args()

    plan_paths = args.plan or sorted((ROOT / "ops" / "reports").glob(DEFAULT_PLAN_GLOB))
    if not plan_paths:
        raise ValueError("No history preflight plans found")
    control_db = RUNTIME / "control.sqlite3"
    store = Store(control_db)
    adapter = Production(ROOT, RUNTIME, store, None)
    existing = existing_message_ids(control_db)
    active = active_history_groups(control_db)
    queued = []
    for plan_path in plan_paths:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        start, end = plan["window"]["start"], plan["window"]["end"]
        for slug, group_plan in plan.get("groups", {}).items():
            lane = "history:" + slug
            if lane in active:
                continue
            include_ids = {str(item) for item in group_plan.get("include_message_ids") or []}
            remaining = include_ids - existing.get(slug, set()) - history_processed(adapter, slug, start, end)
            if not remaining:
                continue
            stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S-%f")
            trigger_key = "%s:%s:%s" % (args.trigger_prefix, slug, stamp)
            run_id = adapter.enqueue_history(trigger_key, slug, start, end, args.batch_size, plan_path)
            queued.append({"slug": slug, "run_id": run_id, "window": [start, end],
                           "remaining_before_batch": len(remaining)})
            active.add(lane)
            if args.limit_groups and len(queued) >= args.limit_groups:
                break
        if args.limit_groups and len(queued) >= args.limit_groups:
            break
    print(json.dumps({"ok": True, "queued": queued}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
