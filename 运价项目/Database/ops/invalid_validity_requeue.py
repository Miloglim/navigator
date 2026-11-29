"""Move published rows with invalid validity back to their original pending review."""

from __future__ import annotations

import argparse
from datetime import datetime
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import manualdb
import postgresdb
from services.validity import VALIDITY_END_FIELD, VALIDITY_START_FIELD, validation_errors


TARGET_STATUSES = (manualdb.DEFAULT_STATUS["rates"], manualdb.DEFAULT_STATUS["space"])


def _log(level: str, message: str) -> None:
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    print(f"[{stamp}] [{level}] [invalid-validity-requeue] {message}", flush=True)


def _validity_errors(row: dict) -> list[dict]:
    return validation_errors({
        VALIDITY_START_FIELD: row.get("valid_from"),
        VALIDITY_END_FIELD: row.get("valid_to"),
    })


def build_plan(connection) -> dict:
    rows = [dict(row) for row in connection.execute(
        "SELECT id,entry_id,content_key,record_type,status,valid_from,valid_to "
        "FROM freight_items WHERE record_type IN ('rates','space') "
        "AND status IN (?,?) ORDER BY id",
        TARGET_STATUSES,
    )]
    actions = []
    already_reopened = 0
    conflicts = []
    for row in rows:
        errors = _validity_errors(row)
        if not errors:
            continue
        pending = [dict(item) for item in connection.execute(
            "SELECT id,review_status,check_status,errors FROM pending_records "
            "WHERE entry_id=? ORDER BY id", (row["entry_id"],),
        )]
        awaiting = [item for item in pending if item["review_status"] == "awaiting"]
        approved = [item for item in pending if item["review_status"] == "approved"]
        if len(awaiting) == 1 and awaiting[0]["check_status"] == "failed" and not approved:
            already_reopened += 1
            continue
        if len(pending) != 1 or len(approved) != 1:
            conflicts.append({
                "entry_id": row["entry_id"], "content_key": row["content_key"],
                "pending": pending, "reason": "expected exactly one approved pending row",
            })
            continue
        actions.append({"freight": row, "pending": approved[0], "errors": errors})
    return {
        "invalid_published": len(actions) + already_reopened,
        "to_reopen": actions,
        "already_reopened": already_reopened,
        "conflicts": conflicts,
    }


def apply_plan(connection, plan: dict, actor: str = "validity-migration") -> int:
    if plan["conflicts"]:
        raise ValueError(f"存在 {len(plan['conflicts'])} 条无法唯一对应原待审记录，已中止")
    changed = 0
    lock = " FOR UPDATE" if getattr(connection, "engine", "sqlite") == "postgres" else ""
    for action in plan["to_reopen"]:
        pending = action["pending"]
        current = connection.execute(
            "SELECT edit_log FROM pending_records WHERE id=?" + lock, (pending["id"],)
        ).fetchone()
        if not current:
            raise ValueError("待审记录在迁移期间消失")
        edit_log = json.loads(current["edit_log"] or "[]")
        edit_log.append({
            "ts": manualdb.now_cn(), "actor": actor, "action": "validity_reopen",
            "field": "有效期", "old": "approved", "new": "awaiting",
        })
        result = connection.execute(
            "UPDATE pending_records SET review_status='awaiting',check_status='failed',"
            "errors=?,reviewed_at=NULL,reviewed_by=NULL,final_key=NULL,action='update',"
            "target_key=?,edit_log=? WHERE id=? AND review_status='approved'",
            (json.dumps(action["errors"], ensure_ascii=False), action["freight"]["content_key"],
             json.dumps(edit_log, ensure_ascii=False), pending["id"]),
        )
        if result.rowcount != 1:
            raise ValueError("待审记录状态已变化，本次迁移已中止")
        changed += 1
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="commit the requeue transaction")
    parser.add_argument("--json", action="store_true", help="print machine-readable output")
    args = parser.parse_args()
    connection = postgresdb.connect()
    try:
        plan = build_plan(connection)
        if plan["conflicts"]:
            if args.json:
                print(json.dumps({"ok": False, **plan}, ensure_ascii=False, indent=2))
            else:
                _log("ERROR", f"conflicts={len(plan['conflicts'])}; no changes")
            return 2
        changed = apply_plan(connection, plan) if args.apply else 0
        if args.apply:
            connection.commit()
        else:
            connection.rollback()
        result = {
            "ok": True,
            "applied": args.apply,
            "invalid_published": plan["invalid_published"],
            "to_reopen": len(plan["to_reopen"]),
            "already_reopened": plan["already_reopened"],
            "changed": changed,
        }
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            _log("INFO", json.dumps(result, ensure_ascii=False))
        return 0
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
