"""拿已放行的真实数据扫机械闸门，量误报率。

只读：只发 SELECT。用生产库的 approved 记录当"干净样本"——如果一条规则在已放行数据上
经常报警，要么规则太严，要么那批数据真有错，都值得人看。

用法：
  python scan_ledger.py --days 7
  python scan_ledger.py --days 30 --limit 50000 --rule R-M11
"""
import argparse
import collections
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verify  # noqa: E402


def load_psycopg():
    try:
        import psycopg
    except ModuleNotFoundError:
        raise SystemExit("缺少 psycopg：请在装过 requirements-postgres.txt 的环境运行。")
    return psycopg


def dsn():
    raw = os.environ.get("FREIGHT_POSTGRES_DSN")
    if raw:
        return raw
    need = ("FREIGHT_POSTGRES_HOST", "FREIGHT_POSTGRES_DATABASE",
            "FREIGHT_POSTGRES_USER", "FREIGHT_POSTGRES_PASSWORD")
    missing = [k for k in need if not os.environ.get(k)]
    if missing:
        raise SystemExit("缺连接参数：%s" % "、".join(missing))
    return "host=%s port=%s dbname=%s user=%s password=%s application_name=%s" % (
        os.environ["FREIGHT_POSTGRES_HOST"], os.environ.get("FREIGHT_POSTGRES_PORT", "5432"),
        os.environ["FREIGHT_POSTGRES_DATABASE"], os.environ["FREIGHT_POSTGRES_USER"],
        os.environ["FREIGHT_POSTGRES_PASSWORD"], "navigator-bench-scan")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--limit", type=int, default=20000)
    ap.add_argument("--status", default="approved")
    ap.add_argument("--rule", default="", help="只看某条规则")
    args = ap.parse_args()

    psycopg = load_psycopg()
    sql = ("SELECT kind, payload FROM pending_records "
           "WHERE review_status = %s AND created_at >= to_char(now() - interval '%s days', 'YYYY-MM-DD') "
           "ORDER BY id DESC LIMIT %s") % ("%s", str(args.days), "%s")
    with psycopg.connect(dsn(), connect_timeout=20) as con:
        with con.cursor() as cur:
            cur.execute(sql, [args.status, args.limit])
            rows = cur.fetchall()

    groups = collections.OrderedDict()
    for kind, payload in rows:
        try:
            body = json.loads(payload)
        except (TypeError, ValueError):
            continue
        mid = str(body.get("消息ID") or body.get("message_id") or "")
        g = groups.setdefault(mid, {"records": [], "ctx": {"text": body.get("消息原文") or "",
                                                          "own_text": body.get("消息原文") or "",
                                                          "sender": body.get("发送人") or ""}})
        body["_table"] = "rate" if kind == "rates" else kind
        g["records"].append(body)

    counts = collections.Counter()
    samples = collections.defaultdict(list)
    bad_messages = set()
    for mid, g in groups.items():
        for v in verify.rule_violations(g["records"], g["ctx"]):
            if args.rule and v["id"] != args.rule:
                continue
            counts[v["id"]] += 1
            if len(samples[v["id"]]) < 3:
                samples[v["id"]].append((mid, v["msg"]))
            bad_messages.add(mid)

    print("扫描 %d 条已放行记录，%d 条消息，窗口 %d 天" % (len(rows), len(groups), args.days))
    if not counts:
        print("没有规则告警。")
        return 0
    print("命中消息 %d 条（%.2f%%）" % (len(bad_messages), 100.0 * len(bad_messages) / max(1, len(groups))))
    for rid, n in counts.most_common():
        print("%-7s %5d 次" % (rid, n))
        for mid, msg in samples[rid]:
            print("        例：%s | %s" % (mid[:24], msg))
    return 0


if __name__ == "__main__":
    sys.exit(main())
