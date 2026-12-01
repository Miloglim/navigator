"""按消息ID从台账导出最终产品集，写成用例的 actual.json。

只读：只用 SELECT，不写库、不改状态、不推进任何水位。
需要 psycopg（与 `Database/requirements-postgres.txt` 同一环境），因此要在服务机/生产机跑。

用法：
  python export_actual.py --mid "msgXXX==" --case ops/review-bench/cases/<slug>/<msg>
  python export_actual.py --mid "msgXXX==" --out some/actual.json --review-status any

连接串优先级：--dsn > FREIGHT_POSTGRES_DSN > FREIGHT_POSTGRES_HOST/PORT/DATABASE/USER/PASSWORD
"""
import argparse
import json
import os
import sys
from pathlib import Path
from urllib.parse import quote


def load_psycopg():
    try:
        import psycopg
    except ModuleNotFoundError:
        raise SystemExit("缺少 psycopg：请在装过 requirements-postgres.txt 的环境运行（服务机/生产机）。")
    return psycopg


def dsn_from_args(args):
    if args.dsn:
        return args.dsn
    if os.environ.get("FREIGHT_POSTGRES_DSN"):
        return os.environ["FREIGHT_POSTGRES_DSN"]
    env = os.environ
    need = ("FREIGHT_POSTGRES_HOST", "FREIGHT_POSTGRES_DATABASE",
            "FREIGHT_POSTGRES_USER", "FREIGHT_POSTGRES_PASSWORD")
    missing = [k for k in need if not env.get(k)]
    if missing:
        raise SystemExit("缺连接参数：%s（或用 --dsn）" % "、".join(missing))
    return "host=%s port=%s dbname=%s user=%s password=%s application_name=%s" % (
        env["FREIGHT_POSTGRES_HOST"], env.get("FREIGHT_POSTGRES_PORT", "5432"),
        env["FREIGHT_POSTGRES_DATABASE"], env["FREIGHT_POSTGRES_USER"],
        env["FREIGHT_POSTGRES_PASSWORD"], "navigator-review-bench")


def msg_id_of(payload, fallback=""):
    for key in ("消息ID", "message_id"):
        v = payload.get(key)
        if v:
            return str(v)
    return fallback


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--mid", required=True)
    ap.add_argument("--case", default="", help="用例目录；给出时写到该目录的 actual.json")
    ap.add_argument("--out", default="")
    ap.add_argument("--dsn", default="")
    ap.add_argument("--review-status", default="any",
                    help="any / awaiting / passed / rejected；默认全取")
    ap.add_argument("--include-rejected", action="store_true",
                    help="默认排除已驳回（rejected）记录，它们不在有效产品集里")
    ap.add_argument("--dry-run", action="store_true", help="只打印命中条数，不写文件")
    args = ap.parse_args()

    if not args.case and not args.out:
        raise SystemExit("给 --case 或 --out")
    target = Path(args.out) if args.out else Path(args.case) / "actual.json"

    psycopg = load_psycopg()
    sql = "SELECT kind, payload, review_status, check_status FROM pending_records WHERE payload LIKE %s ORDER BY id"
    if args.review_status != "any":
        sql = ("SELECT kind, payload, review_status, check_status FROM pending_records "
               "WHERE payload LIKE %s AND review_status = %s ORDER BY id")

    params = ["%" + args.mid + "%"] + ([args.review_status] if args.review_status != "any" else [])
    dsn = dsn_from_args(args)
    with psycopg.connect(dsn, connect_timeout=15) as con:
        with con.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()

    records, seen, rejected = [], set(), 0
    for kind, payload, review_status, check_status in rows:
        try:
            body = json.loads(payload)
        except (TypeError, ValueError):
            continue
        if msg_id_of(body) != args.mid:
            continue
        if review_status == "rejected" and not args.include_rejected:
            rejected += 1
            continue
        ident = body.get("entry_id") or json.dumps(body, ensure_ascii=False, sort_keys=True)
        if ident in seen:
            continue
        seen.add(ident)
        body["_table"] = "rate" if kind == "rates" else kind
        body["_review_status"] = review_status
        body["_check_status"] = check_status
        records.append(body)

    print("命中 %d 条（消息 %s）%s" % (len(records), args.mid,
                                     "；另有 %d 条已驳回未计入" % rejected if rejected else ""))
    if args.dry_run:
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"records": records}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("已写入：%s" % target)
    if not records:
        print("提示：0 条常见于消息还在等待解析，或 payload 里没有该消息ID。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
