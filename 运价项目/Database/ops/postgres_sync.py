# -*- coding: utf-8 -*-
"""Synchronize SQLite master configuration into the local PostgreSQL staging database.

This is a pre-cutover safety mirror, not a runtime database adapter. It never
copies sessions or business rows, and refuses to overwrite PostgreSQL after
business data appears there.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

HERE = Path(__file__).resolve().parent
DATABASE_DIR = HERE.parent
sys.path.insert(0, str(DATABASE_DIR))

import manualdb  # noqa: E402
from ops.postgres_migrate import BUSINESS_TABLES, POSTGRES_DSN_ENV, _load_psycopg, migrate  # noqa: E402

DEFAULT_ENV_FILE = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "FreightRate" / "freight-postgres.env"
POSTGRES_HOST_ENV = "FREIGHT_POSTGRES_HOST"
POSTGRES_PORT_ENV = "FREIGHT_POSTGRES_PORT"
POSTGRES_DATABASE_ENV = "FREIGHT_POSTGRES_DATABASE"
POSTGRES_USER_ENV = "FREIGHT_POSTGRES_USER"
POSTGRES_PASSWORD_ENV = "FREIGHT_POSTGRES_PASSWORD"
POSTGRES_APPLICATION_NAME_ENV = "FREIGHT_POSTGRES_APPLICATION_NAME"
POSTGRES_SCHEMA_ENV = "FREIGHT_POSTGRES_SCHEMA"
DEFAULT_POSTGRES_PORT = "5432"
POSTGRES_SCHEMA_PATTERN = re.compile(r"^[a-z_][a-z0-9_]*$")


def _with_search_path(dsn: str) -> str:
    schema = os.environ.get(POSTGRES_SCHEMA_ENV, "").strip()
    if not schema:
        return dsn
    if not POSTGRES_SCHEMA_PATTERN.fullmatch(schema):
        raise RuntimeError("PostgreSQL schema 名称无效")
    if not dsn.startswith(("postgres://", "postgresql://")):
        raise RuntimeError("启用 FREIGHT_POSTGRES_SCHEMA 时 DSN 必须是 PostgreSQL URL")
    parsed = urlsplit(dsn)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query["options"] = f"-c search_path={schema},public"
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(query, quote_via=quote), parsed.fragment))


def load_dsn(env_file: Path) -> str:
    """Read the DSN from process environment or the controlled fallback file."""
    direct = os.environ.get(POSTGRES_DSN_ENV, "").strip()
    if direct:
        return _with_search_path(direct)
    components = {
        "host": os.environ.get(POSTGRES_HOST_ENV, "").strip(),
        "database": os.environ.get(POSTGRES_DATABASE_ENV, "").strip(),
        "user": os.environ.get(POSTGRES_USER_ENV, "").strip(),
        "password": os.environ.get(POSTGRES_PASSWORD_ENV, ""),
    }
    if any(components.values()):
        if not all(components.values()):
            raise RuntimeError("PostgreSQL 环境变量必须完整配置主机、数据库、用户和密码")
        port = os.environ.get(POSTGRES_PORT_ENV, DEFAULT_POSTGRES_PORT).strip()
        if not port.isdigit() or not 1 <= int(port) <= 65535:
            raise RuntimeError("PostgreSQL 端口无效")
        dsn = "postgresql://%s:%s@%s:%s/%s" % (
            quote(components["user"], safe=""), quote(components["password"], safe=""),
            components["host"], port, quote(components["database"], safe=""),
        )
        application_name = os.environ.get(POSTGRES_APPLICATION_NAME_ENV, "").strip()
        return _with_search_path(dsn + ("?" + urlencode({"application_name": application_name}, quote_via=quote)
                                        if application_name else ""))
    try:
        lines = env_file.read_text(encoding="ascii").splitlines()
    except OSError as exc:
        raise RuntimeError("PostgreSQL 本机连接配置不可读：%s" % env_file) from exc
    values = [line.partition("=")[2].strip() for line in lines
              if line.partition("=")[0].strip() == POSTGRES_DSN_ENV]
    if len(values) != 1 or not values[0]:
        raise RuntimeError("连接配置必须且只能包含一个 %s" % POSTGRES_DSN_ENV)
    return _with_search_path(values[0])


def target_has_business_data(dsn: str) -> bool:
    """Do not turn a configuration mirror into destructive production sync."""
    psycopg, sql = _load_psycopg()
    with psycopg.connect(dsn) as target:
        with target.cursor() as cur:
            for table in BUSINESS_TABLES:
                cur.execute(sql.SQL("SELECT EXISTS (SELECT 1 FROM {} LIMIT 1)").format(sql.Identifier(table)))
                if cur.fetchone()[0]:
                    return True
    return False


def sync_configuration(sqlite_path: Path, dsn: str) -> dict[str, Any]:
    if target_has_business_data(dsn):
        raise RuntimeError("PostgreSQL 已有业务数据，拒绝配置镜像覆盖；请走正式适配器发布流程。")
    return migrate(sqlite_path, dsn, include_business_data=False, replace_target=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="自动同步 SQLite 主数据到 PostgreSQL 预切换镜像")
    parser.add_argument("--sqlite", type=Path, default=manualdb.DEFAULT_DB)
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV_FILE)
    args = parser.parse_args()
    if not args.sqlite.is_file():
        raise SystemExit("SQLite 文件不存在：%s" % args.sqlite)
    result = sync_configuration(args.sqlite, load_dsn(args.env_file))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
