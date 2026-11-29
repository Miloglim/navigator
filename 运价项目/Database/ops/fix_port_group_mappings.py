"""Repair reviewed port-group aliases and the ambiguous San Lorenzo mappings."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import manualdb
import postgresdb
from ops.postgres_backup import backup
from services.master_resolution import alias_list


CURRENT_STATUSES = (manualdb.DEFAULT_STATUS["rates"], manualdb.DEFAULT_STATUS["space"])
AR_EVIDENCE = ("BUENOS AIRES", "ROSARIO", "MONTEVIDEO", "ZARATE", "ECSA", "ARGENTINA")
MIDDLE_AMERICA_MEMBERS = ("Balboa", "Colón", "Puerto Quetzal", "Acajutla", "San Lorenzo(HN)", "Caldera(CR)", "Corinto")


def build_plan(connection) -> dict:
    ports = {row["name"]: dict(row) for row in connection.execute("SELECT * FROM ports")}
    groups = {row["name"]: dict(row) for row in connection.execute("SELECT * FROM port_groups")}
    old_port = ports.get("San Lorenzo")
    new_port = ports.get("San Lorenzo(AR)")
    if not ports.get("San Lorenzo(HN)") or (not old_port and not new_port):
        raise ValueError("San Lorenzo 或 San Lorenzo(HN) 主数据缺失")
    if old_port and new_port:
        raise ValueError("San Lorenzo 与 San Lorenzo(AR) 同时存在，需先核对")
    for name in ("中美洲", "AR", "BP", "全国基本港", "全口岸"):
        if name not in groups:
            raise ValueError("港群缺失：" + name)

    san_lorenzo = [dict(row) for row in connection.execute(
        "SELECT id,entry_id,content_key,record_type,status,pod,origin,message_text FROM freight_items "
        "WHERE status<>'已被覆盖' AND pod='San Lorenzo' ORDER BY id"
    )]
    ar_evidence = [row for row in san_lorenzo if any(word in (row.get("message_text") or "").upper() for word in AR_EVIDENCE)]
    if ar_evidence:
        raise ValueError("San Lorenzo 当前行出现南美东/阿根廷证据，需人工逐条确认：" + str([row["entry_id"] for row in ar_evidence[:5]]))

    full_ports = [dict(row) for row in connection.execute(
        "SELECT entry_id,record_type,status,pol,pod FROM freight_items WHERE status<>'已被覆盖' AND (pol='全口岸' OR pod='全口岸')"
    )]
    full_pending = []
    for row in connection.execute("SELECT id,payload,review_status FROM pending_records WHERE review_status='awaiting'"):
        try:
            payload = json.loads(row["payload"] or "{}")
        except json.JSONDecodeError:
            continue
        if "全口岸" in (payload.get("起运港"), payload.get("目的港")):
            full_pending.append({"id": row["id"], "review_status": row["review_status"]})
    if full_ports or full_pending:
        raise ValueError("全口岸 仍被结构化数据使用，不能直接停用")

    bp_members = alias_list(groups["BP"].get("members"))
    if "Itaguai" not in bp_members:
        bp_members.append("Itaguai")
    nationwide_aliases = alias_list(groups["全国基本港"].get("aliases"))
    if "全口岸" not in nationwide_aliases:
        nationwide_aliases.append("全口岸")
    return {
        "san_lorenzo_rows": san_lorenzo,
        "rename_port": {"old": "San Lorenzo", "new": "San Lorenzo(AR)"} if old_port else None,
        "update_ports": {
            "San Lorenzo(AR)": {"name_en": "San Lorenzo(AR)", "name_cn": "圣洛伦索(阿根廷)",
                                "aliases": "圣洛伦索(阿根廷),San Lorenzo (AR),ARSLO"},
            "San Lorenzo(HN)": {"name_cn": "圣洛伦索(洪都拉斯)", "locode_ref": "HNSLO",
                                "aliases": "圣洛伦索(洪都拉斯),San Lorenzo,HNSLO"},
        },
        "update_groups": {
            "中美洲": {"members": ",".join(MIDDLE_AMERICA_MEMBERS),
                         "note": "2026-10-27 业务复查：中美洲的 San Lorenzo 为洪都拉斯 San Lorenzo(HN)，不是阿根廷同名港"},
            "AR": {"members": "Buenos Aires,Rosario,San Lorenzo(AR),Zárate",
                   "aliases": "Argentina,Argentina Base Ports,阿根廷基本港"},
            "BP": {"members": ",".join(bp_members)},
            "全口岸": {"active": 0},
            "全国基本港": {"aliases": ",".join(nationwide_aliases)},
        },
    }


def apply_plan(connection, plan: dict) -> dict:
    master = manualdb.get_master(connection)
    revisions = []
    failures = []
    for row in plan["san_lorenzo_rows"]:
        try:
            result = manualdb.revise_record(
                connection, master, row["record_type"], row["content_key"],
                {"目的港": "San Lorenzo(HN)"}, origin=row.get("origin") or "mapping-correction",
            )
            revisions.append({"entry_id": row["entry_id"], "result": result})
        except Exception as error:  # Keep the idempotent migration report precise.
            failures.append({"entry_id": row["entry_id"], "error": str(error)})
    if failures:
        raise ValueError("港口修订未全部成功，停止修改主数据：" + json.dumps(failures[:10], ensure_ascii=False))

    if plan["rename_port"]:
        connection.execute("UPDATE port_routes SET port_name=? WHERE port_name=?", ("San Lorenzo(AR)", "San Lorenzo"))
        connection.execute("UPDATE alias_scope SET target=? WHERE target=?", ("San Lorenzo(AR)", "San Lorenzo"))
        connection.execute(
            "UPDATE ports SET name=?,name_en=?,name_cn=?,aliases=? WHERE name=?",
            ("San Lorenzo(AR)", "San Lorenzo(AR)", "圣洛伦索(阿根廷)",
             "圣洛伦索(阿根廷),San Lorenzo (AR),ARSLO", "San Lorenzo"),
        )
    connection.execute(
        "UPDATE ports SET name_en=?,name_cn=?,aliases=?,locode_ref=? WHERE name=?",
        ("San Lorenzo(HN)", "圣洛伦索(洪都拉斯)", "圣洛伦索(洪都拉斯),San Lorenzo,HNSLO", "HNSLO", "San Lorenzo(HN)"),
    )
    connection.commit()
    manualdb.invalidate_master()

    manualdb.master_save(connection, "port_groups", dict(
        plan["update_groups"]["中美洲"], name="中美洲", label=groups_label("中美洲"), kind="pod",
    ))
    manualdb.master_save(connection, "port_groups", dict(
        plan["update_groups"]["AR"], name="AR", label=groups_label("AR"), kind="pod",
    ))
    manualdb.master_save(connection, "port_groups", dict(
        plan["update_groups"]["BP"], name="BP", label=groups_label("BP"), kind="pod",
    ))
    manualdb.master_save(connection, "port_groups", {"name": "全口岸", "active": 0})
    manualdb.master_save(connection, "port_groups", dict(
        plan["update_groups"]["全国基本港"], name="全国基本港", label="全国基本港", kind="pol",
    ))
    return {"revised_rows": len(revisions), "port_renamed": True, "groups_updated": True}


def groups_label(name: str) -> str:
    return {"中美洲": "中美洲港口", "AR": "阿根廷", "BP": "巴西基础港"}[name]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    connection = postgresdb.connect()
    try:
        plan = build_plan(connection)
        summary = {"san_lorenzo_rows": len(plan["san_lorenzo_rows"]), "apply": args.apply}
        if args.apply:
            backup_result = backup(postgresdb.DEFAULT_ENV_FILE)
            summary["result"] = apply_plan(connection, plan)
            summary["backup"] = backup_result
        else:
            connection.rollback()
        print(json.dumps({"ok": True, **summary}, ensure_ascii=False, indent=2 if args.json else None))
        return 0
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
