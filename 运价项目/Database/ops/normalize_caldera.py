"""Normalize Costa Rica Caldera writings without merging Chile's Caldera."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import manualdb  # noqa: E402
import postgresdb  # noqa: E402
from ops.postgres_backup import backup  # noqa: E402
from services.master_resolution import member_list  # noqa: E402


TARGET = "Caldera"
COSTA_RICA_WRITINGS = (
    "Caldera(CR)",
    "Puerto Caldera",
    "CALDERA, PUNTARENAS",
    "CALDERA,PUNTARENAS",
    "PUERTO CALDERA, COSTA RICA",
    "PUERTO CALDERA,COSTA RICA",
)
ACTIVE_LEGACY_PODS = ("Caldera(CR)", "Puerto Caldera", "CALDERA, PUNTARENAS")
# These source images print "CALDERA, PUNTARENAS". Older extraction dropped the
# first half and stored the province as the port name.
PUNTARENAS_SOURCE_MIDS = (
    "msgZyH+706qNpO44VSIxzG3+Q==",
    "msgNWBSWSOGO0x3AASdAo9AOA==",
)
ALIASES = "Caldera(CR),Puerto Caldera,PUERTO CALDERA,CRCAL"
FULL_WRITINGS = (
    "CALDERA, PUNTARENAS",
    "CALDERA,PUNTARENAS",
    "PUERTO CALDERA, COSTA RICA",
    "PUERTO CALDERA,COSTA RICA",
)
ACTOR = "caldera-normalization"


def _changed_members(value: Any) -> str | None:
    members = member_list(value)
    changed = [TARGET if name in ("Caldera(CR)", "Puerto Caldera") else name for name in members]
    if changed == members:
        return None
    return "|".join(dict.fromkeys(changed))


def _pending_patch(row) -> dict[str, str] | None:
    payload = json.loads(row["payload"] or "{}")
    if row["kind"] in ("rates", "space"):
        pod = str(payload.get("目的港") or "").strip()
        if pod in COSTA_RICA_WRITINGS:
            return {"目的港": TARGET}
        if pod == "Puntarenas" and str(payload.get("消息ID") or "") in PUNTARENAS_SOURCE_MIDS:
            return {"目的港": TARGET}
    if row["kind"] == "group_suggestion":
        members = _changed_members(payload.get("成员"))
        if members:
            return {"成员": members}
    return None


def _upsert_target(conn) -> None:
    conn.execute(
        "INSERT INTO ports(name,country,name_en,name_cn,aliases,kind,locode_ref,active,source,note,created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?) "
        "ON CONFLICT(name) DO UPDATE SET country=excluded.country,name_en=excluded.name_en,"
        "name_cn=excluded.name_cn,aliases=excluded.aliases,kind=excluded.kind,"
        "locode_ref=excluded.locode_ref,active=1,source=excluded.source,note=excluded.note",
        (TARGET, "CR", "CALDERA", "卡尔德拉（哥斯达黎加）", ALIASES, "pod", "CRCAL",
         1, "normalized:caldera", "哥斯达黎加 Caldera；旧写法保留在 aliases 与 alias_scope",
         manualdb.now_cn()),
    )


def _update_company_mapping(conn) -> None:
    rows = conn.execute(
        "SELECT * FROM company_mappings WHERE kind='port' AND local_name IN (?,?,?) "
        "ORDER BY CASE WHEN local_name=? THEN 0 ELSE 1 END, revision DESC",
        (TARGET, "Caldera(CR)", "Puerto Caldera", TARGET),
    ).fetchall()
    if not rows:
        return
    base = dict(rows[0])
    conn.execute(
        "INSERT INTO company_mappings(business_user_id,kind,local_name,company_id,company_code,"
        "company_name,country,status,note,updated_by,updated_at,revision) "
        "VALUES(?,?,?,?,?,?,?,'confirmed',?,?,?,1) "
        "ON CONFLICT(business_user_id,kind,local_name) DO UPDATE SET company_id=excluded.company_id,"
        "company_code=excluded.company_code,company_name=excluded.company_name,country=excluded.country,"
        "status='confirmed',note=excluded.note,updated_by=excluded.updated_by,"
        "updated_at=excluded.updated_at,revision=company_mappings.revision+1",
        (base["business_user_id"], "port", TARGET, base["company_id"], base["company_code"],
         base["company_name"], base["country"], "Caldera 写法统一迁移", ACTOR,
         int(time.time())),
    )
    conn.execute(
        "DELETE FROM company_mappings WHERE kind='port' AND local_name IN (?,?)",
        ("Caldera(CR)", "Puerto Caldera"),
    )


def _update_groups(conn) -> int:
    changed = 0
    for row in conn.execute("SELECT name,members,specials FROM port_groups").fetchall():
        updates = {}
        for column in ("members", "specials"):
            value = _changed_members(row[column])
            if value is not None:
                updates[column] = value
        if updates:
            conn.execute(
                "UPDATE port_groups SET " + ",".join(f"{column}=?" for column in updates)
                + " WHERE name=?",
                (*updates.values(), row["name"]),
            )
            changed += 1
    return changed


def _update_scope_aliases(conn) -> int:
    changed = conn.execute(
        "UPDATE alias_scope SET target=? WHERE kind='pod' AND target IN (?,?)",
        (TARGET, "Caldera(CR)", "Puerto Caldera"),
    ).rowcount
    for alias in FULL_WRITINGS:
        conn.execute(
            "INSERT INTO alias_scope(alias,kind,target,scope_group,evidence_count,source,note,created_at) "
            "VALUES(?,?,?,?,0,'manual',?,?) "
            "ON CONFLICT(alias,kind,scope_group) DO UPDATE SET target=excluded.target,"
            "source='manual',note=excluded.note",
            (alias, "pod", TARGET, "*", "Caldera 哥斯达黎加全称写法", manualdb.now_cn()),
        )
        changed += 1
    return changed


def _migrate_items(conn) -> int:
    sql = (
        "UPDATE freight_items SET pod=? WHERE record_type IN ('rates','space') AND "
        "(pod IN (?,?,?) OR (pod='Puntarenas' AND mid IN (?,?)))"
    )
    return conn.execute(
        sql, (TARGET, *ACTIVE_LEGACY_PODS, *PUNTARENAS_SOURCE_MIDS)
    ).rowcount


def _migrate_pending(conn) -> int:
    rows = conn.execute(
        "SELECT id,kind,payload FROM pending_records "
        "WHERE review_status='awaiting' AND (payload ILIKE '%caldera%' OR payload ILIKE '%puntarenas%') "
        "ORDER BY id"
    ).fetchall()
    manualdb.invalidate_master()
    master = manualdb.get_master(conn)
    changed = 0
    for row in rows:
        patch = _pending_patch(row)
        if not patch:
            continue
        result = manualdb.update_pending(
            conn, master, row["id"], patch, actor=ACTOR, commit=False,
        )
        if not result.get("ok"):
            raise RuntimeError(f"pending {row['id']} update failed: {result}")
        changed += 1
    return changed


def _deactivate_legacy_ports(conn) -> int:
    return conn.execute(
        "UPDATE ports SET active=0,note=COALESCE(note,'') || ? WHERE name IN (?,?)",
        (" | merged into Caldera (CR); kept inactive for provenance", "Caldera(CR)", "Puerto Caldera"),
    ).rowcount


def _summary(conn) -> dict[str, Any]:
    counts = {}
    for table in ("freight_items", "pending_records"):
        column = "pod" if table == "freight_items" else "payload::jsonb->>'目的港'"
        counts[table] = {
            "caldera_cr": conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {column}='Caldera(CR)'").fetchone()[0],
            "puerto_caldera": conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {column}='Puerto Caldera'").fetchone()[0],
            "caldera": conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {column}='Caldera'").fetchone()[0],
        }
    counts["ports"] = [
        dict(row) for row in conn.execute(
            "SELECT name,country,active,aliases,locode_ref FROM ports "
            "WHERE name IN ('Caldera','Caldera(CR)','Puerto Caldera','Caldera(CL)','Puntarenas') ORDER BY name"
        )
    ]
    return counts


def run(apply: bool, do_backup: bool) -> dict[str, Any]:
    backup_result = backup(keep=20) if apply and do_backup else None
    conn = postgresdb.connect()
    try:
        if not apply:
            return {"ok": True, "apply": False, "before": _summary(conn), "backup": backup_result}
        conn.execute("LOCK TABLE ports, port_groups, alias_scope, company_mappings, freight_items, pending_records "
                     "IN SHARE ROW EXCLUSIVE MODE")
        _upsert_target(conn)
        _update_company_mapping(conn)
        group_count = _update_groups(conn)
        alias_count = _update_scope_aliases(conn)
        item_count = _migrate_items(conn)
        pending_count = _migrate_pending(conn)
        inactive_count = _deactivate_legacy_ports(conn)
        manualdb.invalidate_master()
        result = {
            "ok": True, "apply": True, "backup": backup_result,
            "groups_changed": group_count, "aliases_changed": alias_count,
            "items_changed": item_count, "pending_changed": pending_count,
            "ports_deactivated": inactive_count, "after": _summary(conn),
        }
        conn.commit()
        return result
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--no-backup", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = run(args.apply, not args.no_backup)
    print(json.dumps(result, ensure_ascii=False, indent=2 if args.json else None))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
