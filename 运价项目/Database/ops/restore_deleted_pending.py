# -*- coding: utf-8 -*-
"""Restore exact physically deleted pending rows from a verified orchestrator submission."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import manualdb  # noqa: E402
import postgresdb  # noqa: E402


def _snapshots(path: Path, ids: set[int]) -> list[dict]:
    submission = json.loads(path.read_text(encoding="utf-8"))
    found: dict[int, dict] = {}
    for receipt in submission.get("receipts") or []:
        for failure in receipt.get("validation_failures") or []:
            pending_id = int(failure.get("pending_id") or 0)
            if pending_id in ids:
                found[pending_id] = {
                    "id": pending_id,
                    "entry_id": failure.get("entry_id") or "",
                    "record": failure.get("record") or {},
                }
    missing = sorted(ids - set(found))
    if missing:
        raise ValueError(f"artifact missing pending ids: {missing}")
    return [found[pending_id] for pending_id in sorted(found)]


def restore(database, artifact: Path, ids: set[int], created_at: str) -> dict:
    snapshots = _snapshots(artifact, ids)
    conn = database()
    try:
        existing = {row[0] for row in conn.execute(
            "SELECT id FROM pending_records WHERE id IN (%s)" % ",".join("?" for _ in ids), tuple(sorted(ids)))}
        if existing:
            return {"ok": True, "already_restored": sorted(existing), "created": []}
        entry_ids = [item["entry_id"] for item in snapshots]
        occupied = {row[0] for row in conn.execute(
            "SELECT entry_id FROM pending_records WHERE entry_id IN (%s)" % ",".join("?" for _ in entry_ids), tuple(entry_ids))}
        if occupied:
            raise ValueError("artifact entry_id already exists: " + ", ".join(sorted(occupied)))
        master = manualdb.get_master(conn)
        records = [item["record"] for item in snapshots]
        temporary_ids = manualdb.stage_pending(conn, master, "rates", records, origin="agent", auto_suggest=False)
        if len(temporary_ids) != len(snapshots):
            raise ValueError("restored row count differs from artifact")
        for temporary_id, item in zip(temporary_ids, snapshots):
            conn.execute("UPDATE pending_records SET id=?,entry_id=?,created_at=? WHERE id=?",
                         (item["id"], item["entry_id"], created_at, temporary_id))
        conn.commit()
        rows = conn.execute(
            "SELECT id,entry_id,kind,check_status,review_status,action,errors,payload,created_at "
            "FROM pending_records WHERE id IN (?,?) ORDER BY id", tuple(sorted(ids))).fetchall()
        return {"ok": True, "created": [dict(row) for row in rows]}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--ids", required=True, help="comma-separated original pending ids")
    parser.add_argument("--created-at", required=True)
    args = parser.parse_args()
    ids = {int(value.strip()) for value in args.ids.split(",") if value.strip()}
    result = restore(postgresdb.connect, args.artifact, ids, args.created_at)
    print(json.dumps(result, ensure_ascii=False, default=str, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
