"""Safely transfer the public PostgreSQL schema into a staging schema.

The target schema is populated from a plain pg_dump stream with schema
qualifiers remapped only outside COPY data. Verification compares every table,
view, sequence and exact row digest before a caller may promote it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Iterable

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

HERE = Path(__file__).resolve().parent
DATABASE_DIR = HERE.parent
sys.path.insert(0, str(DATABASE_DIR))

from postgresdb import DEFAULT_ENV_FILE  # noqa: E402
from ops.postgres_sync import load_dsn  # noqa: E402

SOURCE_DSN_ENV = "FREIGHT_SOURCE_DSN"
TARGET_DSN_ENV = "FREIGHT_TARGET_DSN"
PG_BIN = Path(os.environ.get("PG_BIN", r"C:\Program Files\PostgreSQL\18\bin" if os.name == "nt" else "/usr/bin"))
SCHEMA_PATTERN = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")
STAGING_PREFIX = "navigator_import_"


def pg_tool(name: str) -> Path:
    return PG_BIN / (name + (".exe" if os.name == "nt" else ""))


def dsn_from_env(name: str, fallback_env_file: Path | None = None) -> str:
    direct = os.environ.get(name, "").strip()
    if direct:
        return direct
    if fallback_env_file is not None:
        return load_dsn(fallback_env_file)
    raise RuntimeError(f"缺少 {name}")


def pg_environment(dsn: str) -> dict[str, str]:
    params = conninfo_to_dict(dsn)
    environment = os.environ.copy()
    for key in ("PGDATABASE", "PGHOST", "PGPORT", "PGUSER", "PGPASSWORD"):
        environment.pop(key, None)
    for key, variable in (("dbname", "PGDATABASE"), ("host", "PGHOST"), ("port", "PGPORT"),
                          ("user", "PGUSER"), ("password", "PGPASSWORD")):
        if key in params:
            environment[variable] = str(params[key])
    environment["PGCONNECT_TIMEOUT"] = "10"
    return environment


def validate_schema(name: str, *, staging: bool = False, allow_system: bool = False) -> str:
    if not SCHEMA_PATTERN.fullmatch(name):
        raise ValueError("schema 名称无效")
    if staging and not name.startswith(STAGING_PREFIX):
        raise ValueError(f"临时目标 schema 必须以 {STAGING_PREFIX} 开头")
    if not allow_system and name in {"public", "pg_catalog", "information_schema"}:
        raise ValueError("拒绝覆盖系统 schema")
    return name


def rewrite_dump(data: bytes, source_schema: str, target_schema: str) -> bytes:
    """Rewrite schema-qualified SQL while leaving COPY data byte-for-byte unchanged."""
    source = source_schema.encode("utf-8")
    target = target_schema.encode("utf-8")
    qualifier = re.compile(rb"(?<![A-Za-z0-9_])" + re.escape(source) + rb"\.")
    output: list[bytes] = []
    in_copy = False
    for line in data.splitlines(keepends=True):
        if in_copy:
            output.append(line)
            if line.strip() == b"\\.":
                in_copy = False
            continue
        if line.startswith(b"CREATE SCHEMA " + source + b";") or line.startswith(
                b"COMMENT ON SCHEMA " + source + b" "):
            continue
        rewritten = qualifier.sub(target + b".", line)
        output.append(rewritten)
        if rewritten.startswith(b"COPY " + target + b".") and b"FROM stdin;" in rewritten:
            in_copy = True
    return b"".join(output)


def _relation_names(connection: psycopg.Connection, schema: str, kind: str) -> list[str]:
    query = {
        "BASE TABLE": "SELECT table_name FROM information_schema.tables "
                      "WHERE table_schema=%s AND table_type='BASE TABLE' ORDER BY 1",
        "VIEW": "SELECT table_name FROM information_schema.views "
                "WHERE table_schema=%s ORDER BY 1",
        "SEQUENCE": "SELECT sequence_name FROM information_schema.sequences "
                    "WHERE sequence_schema=%s ORDER BY 1",
    }[kind]
    return [row[0] for row in connection.execute(query, (schema,)).fetchall()]


def _table_digest(connection: psycopg.Connection, schema: str, table: str) -> tuple[int, str]:
    query = sql.SQL(
        "SELECT count(*)::bigint, md5(coalesce(string_agg(row_to_json(t)::text, E'\\n' "
        "ORDER BY row_to_json(t)::text), '')) FROM {}.{} t"
    ).format(sql.Identifier(schema), sql.Identifier(table))
    count, digest = connection.execute(query).fetchone()
    return int(count), str(digest)


def verify(source_dsn: str, target_dsn: str, source_schema: str, target_schema: str) -> dict:
    result = {"ok": True, "source_schema": source_schema, "target_schema": target_schema,
              "tables": {}, "views": {}, "sequences": {}}
    with psycopg.connect(source_dsn) as source, psycopg.connect(target_dsn) as target:
        for kind in ("BASE TABLE", "VIEW", "SEQUENCE"):
            source_names = _relation_names(source, source_schema, kind)
            target_names = _relation_names(target, target_schema, kind)
            key = {"BASE TABLE": "tables", "VIEW": "views", "SEQUENCE": "sequences"}[kind]
            result[key] = {"source": len(source_names), "target": len(target_names),
                           "ok": source_names == target_names}
            result["ok"] = result["ok"] and source_names == target_names
        for table in _relation_names(source, source_schema, "BASE TABLE"):
            source_count, source_digest = _table_digest(source, source_schema, table)
            target_count, target_digest = _table_digest(target, target_schema, table)
            ok = source_count == target_count and source_digest == target_digest
            result["tables"][table] = {"source_rows": source_count, "target_rows": target_count,
                                       "source_digest": source_digest, "target_digest": target_digest,
                                       "ok": ok}
            result["ok"] = result["ok"] and ok
    return result


def stage(source_dsn: str, target_dsn: str, source_schema: str, target_schema: str,
          *, replace_target: bool = False) -> dict:
    validate_schema(source_schema, allow_system=True)
    validate_schema(target_schema, staging=True)
    started = time.monotonic()
    with psycopg.connect(target_dsn) as target:
        exists = target.execute(
            "SELECT 1 FROM information_schema.schemata WHERE schema_name=%s", (target_schema,)
        ).fetchone()
        if exists and not replace_target:
            raise RuntimeError("目标临时 schema 已存在；确认后使用 --replace-target")
        if exists:
            target.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(target_schema)))
            target.commit()

    environment = pg_environment(source_dsn)
    with tempfile.TemporaryDirectory(prefix="navigator-schema-transfer-") as folder:
        raw = Path(folder) / "source.sql"
        staged = Path(folder) / "staged.sql"
        with raw.open("wb") as output:
            dumped = subprocess.run(
                [str(pg_tool("pg_dump")), "--format=plain", "--no-owner", "--no-acl",
                 "--encoding=UTF8", "--schema", source_schema],
                env=environment, stdout=output, stderr=subprocess.PIPE, timeout=600,
            )
        if dumped.returncode:
            raise RuntimeError("pg_dump 失败：" + dumped.stderr.decode("utf-8", "replace")[:300])
        staged.write_bytes(b"CREATE SCHEMA IF NOT EXISTS " + target_schema.encode("ascii") + b";\n"
                           + rewrite_dump(raw.read_bytes(), source_schema, target_schema))
        restored = subprocess.run(
            [str(pg_tool("psql")), "--set", "ON_ERROR_STOP=1", "--file", str(staged)],
            env=pg_environment(target_dsn), capture_output=True, timeout=900,
        )
        if restored.returncode:
            raise RuntimeError("psql 导入失败：" + restored.stderr.decode("utf-8", "replace")[:300])
    report = verify(source_dsn, target_dsn, source_schema, target_schema)
    report["elapsed_seconds"] = round(time.monotonic() - started, 3)
    return report


def promote(target_dsn: str, staging_schema: str, current_schema: str, backup_schema: str) -> dict:
    validate_schema(staging_schema, staging=True)
    validate_schema(current_schema)
    validate_schema(backup_schema, staging=True)
    with psycopg.connect(target_dsn) as target:
        exists = target.execute(
            "SELECT schema_name FROM information_schema.schemata WHERE schema_name=ANY(%s)",
            ([staging_schema, current_schema, backup_schema],),
        ).fetchall()
        names = {row[0] for row in exists}
        if staging_schema not in names or current_schema not in names:
            raise RuntimeError("切换前 schema 不完整")
        if backup_schema in names:
            raise RuntimeError("备份 schema 已存在，拒绝覆盖")
        target.execute(sql.SQL("ALTER SCHEMA {} RENAME TO {}").format(
            sql.Identifier(current_schema), sql.Identifier(backup_schema)))
        target.execute(sql.SQL("ALTER SCHEMA {} RENAME TO {}").format(
            sql.Identifier(staging_schema), sql.Identifier(current_schema)))
        target.commit()
    return {"ok": True, "current_schema": current_schema, "backup_schema": backup_schema}


def main() -> int:
    parser = argparse.ArgumentParser(description="PostgreSQL public schema 到临时 schema 的受控迁移")
    parser.add_argument("--source-schema", default="public")
    parser.add_argument("--target-schema", required=True)
    parser.add_argument("--source-env-file", type=Path, default=DEFAULT_ENV_FILE)
    parser.add_argument("--replace-target", action="store_true")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--promote-current-schema", choices=["navigator"])
    parser.add_argument("--backup-schema", default="")
    args = parser.parse_args()
    source_dsn = dsn_from_env(SOURCE_DSN_ENV, args.source_env_file)
    target_dsn = dsn_from_env(TARGET_DSN_ENV)
    if args.promote_current_schema:
        if not args.backup_schema:
            raise SystemExit("--promote-current-schema 必须同时提供 --backup-schema")
        result = promote(target_dsn, args.target_schema, args.promote_current_schema, args.backup_schema)
    else:
        result = stage(source_dsn, target_dsn, args.source_schema, args.target_schema,
                       replace_target=args.replace_target)
    if args.report:
        args.report.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
