"""Normalize port masters to ASCII title case and uppercase English names."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

DATABASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DATABASE))

import manualdb  # noqa: E402
import postgresdb  # noqa: E402
from ops.postgres_backup import backup as postgres_backup  # noqa: E402
from services.port_names import canonical_port_name, english_port_name  # noqa: E402

RUNTIME_CONFIG = DATABASE / "ops" / "runtime.json"
LOCK_TIMEOUT_SECONDS = 5


def alias_values(value: str) -> list[str]:
    return [item.strip() for item in re.split(r"[,，、;；]", str(value or "")) if item.strip()]


def append_aliases(current: str, additions: list[str], canonical: str) -> str:
    result = []
    seen = set()
    for item in alias_values(current):
        key = item.casefold()
        if key not in seen:
            result.append(item)
            seen.add(key)
    blocked = {canonical.casefold(), canonical.upper().casefold()}
    for item in additions:
        value = str(item or "").strip()
        key = value.casefold()
        if not value or key in seen or key in blocked:
            continue
        result.append(value)
        seen.add(key)
    return ",".join(result)


def replace_exact_token(value: str, old: str, new: str) -> tuple[str, int]:
    if not value or old == new:
        return value, 0
    pattern = re.compile(r"(?<![A-Za-z0-9])" + re.escape(old) + r"(?![A-Za-z0-9])")
    return pattern.subn(new, value)


def business_digest(connection) -> dict:
    result = {}
    for table in ("freight_items", "pending_records"):
        rows = [dict(row) for row in connection.execute("SELECT * FROM " + table + " ORDER BY id")]
        encoded = json.dumps(rows, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
        result[table] = {"rows": len(rows), "sha256": hashlib.sha256(encoded).hexdigest()}
    return result


def build_plan(connection, only: set[str] | None = None) -> dict:
    rows = [dict(row) for row in connection.execute("SELECT * FROM ports ORDER BY name")]
    if only:
        rows = [row for row in rows if row["name"] in only]
    proposed = [{**row, "_old_name": row["name"],
                 "_new_name": canonical_port_name(row["name"])} for row in rows]
    grouped = {}
    for row in proposed:
        grouped.setdefault(row["_new_name"].casefold(), []).append(row)

    collisions, merges, targets, aliases_by_target = [], [], {}, {}
    target_old_by_key = {}
    for key, items in grouped.items():
        active = [item for item in items if int(item.get("active") or 0) == 1]
        if len(items) > 1 and len(active) != 1:
            collisions.append({
                "target": items[0]["_new_name"],
                "rows": [{"name": item["_old_name"], "active": item.get("active")} for item in items],
            })
            continue
        target = active[0] if len(items) > 1 else items[0]
        target_name = target["_new_name"]
        target_old_by_key[key] = target["_old_name"]
        aliases = target.get("aliases") or ""
        for item in items:
            targets[item["_old_name"]] = target_name
            legacy_names = [value for value in (item["_old_name"], item.get("name_en") or "")
                            if "," not in str(value)]
            aliases = append_aliases(
                aliases,
                [*alias_values(item.get("aliases") or ""), *legacy_names],
                target_name)
            if item is not target:
                merges.append({"source": item["_old_name"], "target": target_name,
                               "active": item.get("active")})
        aliases_by_target[target_name] = aliases
    if collisions:
        raise ValueError("规范化后存在重名港口，拒绝自动合并：" + json.dumps(collisions, ensure_ascii=False))

    by_old = {item["_old_name"]: item for item in proposed}
    changes = []
    for item in proposed:
        new_name = targets[item["_old_name"]]
        is_target = item["_old_name"] == target_old_by_key[item["_new_name"].casefold()]
        aliases = aliases_by_target[new_name] if is_target else ""
        if not is_target:
            action = "merge"
        elif item["_old_name"] != new_name:
            action = "rename"
        elif (item.get("name_en") or "") != new_name.upper():
            action = "name_en"
        elif (item.get("aliases") or "") != aliases:
            action = "aliases"
        else:
            action = "unchanged"
        changes.append({
            "old_name": item["_old_name"], "new_name": new_name,
            "old_name_en": item.get("name_en") or "", "new_name_en": new_name.upper(),
            "aliases": aliases,
            "active": int(item.get("active") or 0),
            "action": action,
        })
    return {"rows": rows, "by_old": by_old, "changes": changes,
            "merges": merges, "targets": targets}


def _update_text_references(connection, mappings: list[tuple[str, str]]) -> dict:
    counts = {"port_groups": 0, "alias_scope": 0, "chat_groups": 0, "company_mappings": 0}
    for row in connection.execute("SELECT name,members,specials FROM port_groups ORDER BY name"):
        row = dict(row)
        patch = {}
        for column in ("members", "specials"):
            updated = row.get(column)
            if not isinstance(updated, str):
                continue
            for old_name, new_name in mappings:
                updated, _ = replace_exact_token(updated, old_name, new_name)
            if updated != row.get(column):
                patch[column] = updated
        if patch:
            assignments = ",".join(column + "=?" for column in patch)
            connection.execute("UPDATE port_groups SET " + assignments + " WHERE name=?",
                               [*patch.values(), row["name"]])
            counts["port_groups"] += 1

    for old_name, new_name in mappings:
        cursor = connection.execute(
            "UPDATE alias_scope SET target=? WHERE target=? AND kind IN ('pol','pod')",
            (new_name, old_name))
        counts["alias_scope"] += max(0, cursor.rowcount)
        cursor = connection.execute(
            "UPDATE chat_groups SET default_pol=? WHERE default_pol=?", (new_name, old_name))
        counts["chat_groups"] += max(0, cursor.rowcount)
        cursor = connection.execute(
            "UPDATE company_mappings SET local_name=? WHERE kind='port' AND local_name=?",
            (new_name, old_name))
        counts["company_mappings"] += max(0, cursor.rowcount)
    return counts


def normalize_port_names(connection, *, apply: bool = False, only: set[str] | None = None) -> dict:
    plan = build_plan(connection, only=only)
    report = {
        "total": len(plan["rows"]),
        "rename": sum(change["action"] == "rename" for change in plan["changes"]),
        "name_en": sum(change["action"] == "name_en" for change in plan["changes"]),
        "aliases": sum(change["action"] == "aliases" for change in plan["changes"]),
        "unchanged": sum(change["action"] == "unchanged" for change in plan["changes"]),
        "merge": len(plan["merges"]), "merges": plan["merges"],
        "changes": plan["changes"],
    }
    if not apply:
        return {"ok": True, "data": {**report, "applied": False}}

    before_business = business_digest(connection)
    for change in plan["changes"]:
        old_name, new_name = change["old_name"], change["new_name"]
        source = plan["by_old"][old_name]
        if change["action"] == "merge":
            connection.execute(
                "INSERT INTO port_routes(port_name,route_name,source,note,created_at) "
                "SELECT ?,route_name,source,note,created_at FROM port_routes WHERE port_name=? "
                "ON CONFLICT(port_name,route_name) DO NOTHING", (new_name, old_name))
            connection.execute("DELETE FROM port_routes WHERE port_name=?", (old_name,))
            connection.execute("DELETE FROM ports WHERE name=?", (old_name,))
        elif change["action"] == "rename":
            columns = [column for column in source if not column.startswith("_") and column != "name"]
            values = []
            for column in columns:
                if column == "name_en":
                    values.append(change["new_name_en"])
                elif column == "aliases":
                    values.append(change["aliases"])
                else:
                    values.append(source.get(column))
            connection.execute(
                "INSERT INTO ports(" + ",".join(["name", *columns]) + ") VALUES("
                + ",".join("?" for _ in range(len(columns) + 1)) + ")",
                [new_name, *values])
            connection.execute("UPDATE port_routes SET port_name=? WHERE port_name=?",
                               (new_name, old_name))
            connection.execute("DELETE FROM ports WHERE name=?", (old_name,))
        elif change["action"] in ("name_en", "aliases"):
            connection.execute("UPDATE ports SET name_en=?,aliases=? WHERE name=?",
                               (change["new_name_en"], change["aliases"], old_name))

    mappings = [(change["old_name"], change["new_name"])
                for change in plan["changes"] if change["old_name"] != change["new_name"]]
    reference_counts = _update_text_references(connection, mappings)
    after_business = business_digest(connection)
    if before_business != after_business:
        raise RuntimeError("business rows changed during port normalization; rolling back")
    return {"ok": True, "data": {**report, "applied": True,
                                  "reference_updates": reference_counts,
                                  "business_digest": after_business}}


def connect_runtime(runtime: dict):
    if runtime.get("backend") == "postgres":
        return postgresdb.connect(Path(runtime.get("postgres_env_file") or postgresdb.DEFAULT_ENV_FILE))
    if runtime.get("backend") == "sqlite":
        return manualdb.connect(Path(runtime.get("db") or manualdb.DEFAULT_DB))
    raise ValueError("unknown database backend")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--only", action="append", default=[])
    parser.add_argument("--runtime", type=Path, default=RUNTIME_CONFIG)
    args = parser.parse_args()
    runtime = json.loads(args.runtime.read_text(encoding="utf-8-sig"))
    args.output.mkdir(parents=True, exist_ok=True)
    backup_result = None
    if args.apply:
        env_file = Path(runtime.get("postgres_env_file") or postgresdb.DEFAULT_ENV_FILE)
        if runtime.get("backend") == "postgres":
            backup_result = postgres_backup(env_file)
        else:
            backup_result = {"path": manualdb.backup_to(Path(runtime.get("db") or manualdb.DEFAULT_DB))}
    connection = connect_runtime(runtime)
    try:
        if args.apply:
            if runtime.get("backend") == "postgres":
                connection.execute("SET LOCAL lock_timeout = '" + str(LOCK_TIMEOUT_SECONDS) + "s'")
                connection.execute(
                    "LOCK TABLE ports,port_routes,port_groups,alias_scope,chat_groups,"
                    "freight_items,pending_records IN SHARE ROW EXCLUSIVE MODE")
            elif not connection.in_transaction:
                connection.execute("BEGIN IMMEDIATE")
        result = normalize_port_names(connection, apply=args.apply, only=set(args.only) or None)
        if args.apply:
            result["data"]["database_backup"] = backup_result
            connection.commit()
            manualdb.invalidate_master()
        else:
            connection.rollback()
        target = args.output / ("receipt.json" if args.apply else "preview.json")
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({
            "ok": True, "output": str(target), "total": result["data"]["total"],
            "rename": result["data"]["rename"], "name_en": result["data"]["name_en"],
            "aliases": result["data"]["aliases"], "unchanged": result["data"]["unchanged"],
            "merge": result["data"]["merge"], "applied": result["data"]["applied"],
        }, ensure_ascii=False))
        return 0
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
