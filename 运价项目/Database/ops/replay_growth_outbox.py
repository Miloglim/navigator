"""Requeue growth outbox rows once the center supports their rule version and event type."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import manualdb
import postgresdb
from core.growth_contracts import GROWTH_SYNC_TABLE


def build_parser():
    parser = argparse.ArgumentParser(description="把 held/invalid 的积分事件重新放回待同步队列")
    parser.add_argument("--backend", choices=("postgres", "sqlite"), default="postgres")
    parser.add_argument("--postgres-env-file", default=r"C:\ProgramData\FreightRate\freight-postgres.env")
    parser.add_argument("--db", help="sqlite 数据库路径（backend=sqlite 时使用）")
    parser.add_argument("--from-status", default="held", choices=("held", "invalid"))
    parser.add_argument("--user-id", help="只重放某个账号；省略则全部")
    parser.add_argument("--dry-run", action="store_true")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.backend == "postgres":
        connection = postgresdb.connect(Path(args.postgres_env_file))
    else:
        connection = manualdb.connect(args.db or str(Path(__file__).resolve().parents[1] / "freight_manual.db"))
    try:
        where = ["status=?"]
        params = [args.from_status]
        if args.user_id:
            where.append("user_id=?")
            params.append(args.user_id)
        clause = " AND ".join(where)
        total = connection.execute(f"SELECT count(*) FROM {GROWTH_SYNC_TABLE} WHERE {clause}", params).fetchone()[0]
        print(f"待重放 {total} 条（status={args.from_status}）")
        if args.dry_run or not total:
            return 0
        connection.execute(
            f"UPDATE {GROWTH_SYNC_TABLE} SET status='pending',attempts=0,next_attempt_at=NULL,last_error=NULL "
            f"WHERE {clause}", params)
        connection.commit()
        print("已重置为 pending，下一次后台巡检会重新发送")
        return 0
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
