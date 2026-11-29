"""Canonicalize reviewed, unambiguous port values in current data."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

DATABASE = Path(__file__).resolve().parents[1]
if str(DATABASE) not in sys.path:
    sys.path.insert(0, str(DATABASE))

import manualdb
import postgresdb
from ops.postgres_backup import backup
from services.master_resolution import fold_name


REVIEWED_TARGETS = {
    "visa": "Visakhapatnam",
    "neb": "Brazil North Ports",
    "freeport": "Freeport, Grand Bahama",
    "grand bahama": "Freeport, Grand Bahama",
    "san lorenzo": "San Lorenzo(HN)",
    "manzanillo pa": "Manzanillo",
    "南美东基本港": "ECSA",
}
FIELD_BY_SIDE = {"pol": "起运港", "pod": "目的港"}


def _canonical(token, side, source_group, master):
    expected = REVIEWED_TARGETS.get(fold_name(token))
    if not expected:
        return None
    result = master.name_resolver.resolve(side, token, source_group or "")
    if result["status"] != "resolved" or result["canonical"] != expected:
        raise ValueError("已审别名无法唯一归一，停止执行：" + json.dumps({
            "value": token, "side": side, "source_group": source_group,
            "status": result["status"], "canonical": result["canonical"],
        }, ensure_ascii=False))
    return expected


def build_plan(connection, master):
    records = {}
    for row in connection.execute(
            "SELECT entry_id,content_key,record_type,pol,pod,status FROM freight_items "
            "WHERE COALESCE(status, '') <> ? ORDER BY id", (manualdb.COVERED,)):
        item = dict(row)
        changes = {}
        for side in ("pol", "pod"):
            value = str(item.get(side) or "").strip()
            canonical = _canonical(value, side, "", master) if value else None
            if canonical and fold_name(value) != fold_name(canonical):
                changes[FIELD_BY_SIDE[side]] = canonical
        if changes:
            records[item["content_key"]] = {
                "entry_id": item["entry_id"], "content_key": item["content_key"],
                "kind": item["record_type"], "changes": changes,
            }

    pending = []
    for row in connection.execute(
            "SELECT id,entry_id,kind,payload FROM pending_records "
            "WHERE review_status='awaiting' ORDER BY id"):
        payload = json.loads(row["payload"] or "{}")
        source_group = str(payload.get("来源群") or "")
        changes = {}
        for side in ("pol", "pod"):
            value = str(payload.get(FIELD_BY_SIDE[side]) or "").strip()
            canonical = _canonical(value, side, source_group, master) if value else None
            if canonical and fold_name(value) != fold_name(canonical):
                changes[FIELD_BY_SIDE[side]] = canonical
        if changes:
            pending.append({"id": row["id"], "entry_id": row["entry_id"],
                            "kind": row["kind"], "changes": changes})
    return {"records": list(records.values()), "pending": pending}


def apply_plan(connection, master, plan):
    revised = []
    edited = []
    failures = []
    for row in plan["records"]:
        try:
            result = manualdb.revise_record(
                connection, master, row["kind"], row["content_key"], row["changes"],
                origin="mapping-canonicalization-20261027",
            )
            if not result.get("ok"):
                raise ValueError(json.dumps(result, ensure_ascii=False))
            revised.append({"entry_id": row["entry_id"], "changes": row["changes"], "result": result})
        except Exception as error:
            failures.append({"entry_id": row["entry_id"], "error": str(error)})
    if failures:
        raise ValueError("正式运价修订未全部成功：" + json.dumps(failures[:10], ensure_ascii=False))
    for row in plan["pending"]:
        result = manualdb.update_pending(
            connection, master, row["id"], row["changes"], kind=row["kind"],
            actor="mapping-canonicalization-20261027", commit=False,
        )
        if not result.get("ok") or result.get("check_status") != "passed":
            connection.rollback()
            raise ValueError("待审记录修订未通过：" + json.dumps(
                {"entry_id": row["entry_id"], "result": result}, ensure_ascii=False))
        edited.append({"entry_id": row["entry_id"], "changes": row["changes"], "result": result})
    connection.commit()
    return {"revised_records": revised, "edited_pending": edited}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--env-file", type=Path, default=postgresdb.DEFAULT_ENV_FILE)
    args = parser.parse_args()
    connection = postgresdb.connect(args.env_file)
    try:
        master = manualdb.Master(connection)
        plan = build_plan(connection, master)
        summary = {"ok": True, "apply": args.apply,
                   "records": len(plan["records"]), "pending": len(plan["pending"]),
                   "plan": plan}
        if args.apply and (plan["records"] or plan["pending"]):
            summary["backup"] = backup(args.env_file)
            summary["result"] = apply_plan(connection, master, plan)
        else:
            connection.rollback()
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
