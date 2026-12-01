"""口径闸门：把一份解析产出同时过 expected.json 与 rules/mechanical.json。

用法：
  python verify.py --case cases/<slug>/<msg>            # 读该目录下 actual.json
  python verify.py --case ... --actual other.json
  python verify.py --all                               # 跑全部 ready 用例
  python verify.py --self-test                         # expected 对 expected，验证闸门本身

只读：不写库、不改产物；差异全部打印到标准输出。
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RULES_FILE = ROOT / "rules" / "mechanical.json"
CASES = HERE / "cases"

# 船名/正文出现品牌词时，船司不得落回 UNIFEEDER（避免词界误伤，见 extraction-rules #18/#46）
BRANDS = {
    "MAERSK": "MSK", "MSK": "MSK", "CMA CGM": "CMA", "CMA": "CMA", "COSCO": "COSCO",
    "ONE": "ONE", "MSC": "MSC", "OOCL": "OOCL", "EVERGREEN": "EMC", "EMC": "EMC",
    "CUL": "CUL", "PIL": "PIL", "ZIM": "ZIM", "HMM": "HMM", "WAN HAI": "WHL",
    "WHL": "WHL", "SITC": "SITC", "CNC": "CNC", "MCC": "MCC", "HPL": "HPL",
    "HAPAG": "HPL", "YML": "YML", "KMTC": "KMTC", "ESL": "ESL",
}
COUNTRY_NAMES = {
    "THAILAND", "MALAYSIA", "VIETNAM", "INDONESIA", "INDIA", "CHINA", "BRAZIL",
    "MEXICO", "PANAMA", "TURKEY", "EGYPT", "SAUDI ARABIA", "UAE", "USA", "JAPAN",
}
PLACEHOLDERS = {"未注明", "待定", "待核", "-", "--", "无", "n/a", "none", "/"}
SOURCE_ROW_RE = re.compile(
    r"^(bill:.+|image:\d+:row:\d+(?:-\d+)?|file:.+:row:\d+(?:-\d+)?|"
    r"pdf:\d+:(table:\d+:)?row:\d+(?:-\d+)?|text:\d+(?:-\d+)?)$")
TRANSPORT_RE = re.compile(r"^(DIRECT|TRANS|VIA .+|)$")

IDENTITY = ["目的港", "柜型", "柜型细分"]
COMPARE = ["船司", "ETD", "海运费USD", "currency", "运输方式", "箱量", "箱型箱量",
           "T/T航程", "目免", "船名航次", "有效期开始", "有效期截止", "目的码头",
           "亏舱费", "亏舱费币种"]


def s(v):
    return "" if v is None else str(v).strip()


def cur(p):
    """台账字段是「币种」，抽取 schema 是 currency；两边都认。"""
    return s(p.get("币种")) or s(p.get("currency"))


def products_of(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for k in ("records", "products", "rows"):
            if isinstance(payload.get(k), list):
                return payload[k]
    return []


def key_of(p):
    return tuple(s(p.get(k)) for k in IDENTITY)


def match(expected, actual):
    """同身份键内先按价格配，再按顺序配；返回 (配对, 缺失, 多余)。"""
    pairs, missing, extra = [], [], []
    by_key = {}
    for a in actual:
        by_key.setdefault(key_of(a), []).append(a)
    for e in expected:
        pool = by_key.get(key_of(e), [])
        same = [a for a in pool if s(a.get("海运费USD")) == s(e.get("海运费USD"))
                and cur(a) == cur(e)]
        pick = (same or pool or [None])[0]
        if pick is None:
            missing.append(e)
        else:
            pool.remove(pick)
            pairs.append((e, pick))
    for pool in by_key.values():
        extra.extend(pool)
    return pairs, missing, extra


# ---- 机械检查：每条返回违规说明列表 ----

def c_carrier_required(ps, ctx):
    return ["%s→%s 船司为空（无证据须填 UNIFEEDER）" % (s(p.get("起运港")), s(p.get("目的港")))
            for p in ps if not s(p.get("船司"))]


def c_carrier_brand_wins(ps, ctx):
    out = []
    text = (ctx.get("text") or "").upper()
    for p in ps:
        if s(p.get("船司")) != "UNIFEEDER":
            continue
        hay = (text + " " + s(p.get("船名航次")).upper())
        for word, code in BRANDS.items():
            if re.search(r"(?<![A-Z0-9])" + re.escape(word) + r"(?![A-Z0-9])", hay):
                out.append("%s→%s 填了 UNIFEEDER，但船名/正文命中 %s(%s)"
                           % (s(p.get("起运港")), s(p.get("目的港")), word, code))
                break
    return out


def c_carrier_alliance(ps, ctx):
    text = ctx.get("text") or ""
    m = re.search(r"(?:船司|承运人|联盟)\s*[：:]\s*(PA|OA)\b", text)
    if not m:
        return []
    want = m.group(1)
    return ["正文明确 %s 联盟，但船司写成 %s" % (want, s(p.get("船司")))
            for p in ps if s(p.get("船司")) != want]


def c_container_single(ps, ctx):
    return ["%s→%s 柜型合写：%s" % (s(p.get("起运港")), s(p.get("目的港")), s(p.get("柜型")))
            for p in ps if "/" in s(p.get("柜型")) and s(p.get("柜型")) not in ("40HQ/HC", "45HQ/HC")]


def c_container_multi_rows(ps, ctx):
    """有价无柜型：多半是同价多档没展开，或表头列没对上。"""
    return ["%s→%s 有价格但柜型为空（同价多档须逐档拆条）" % (s(p.get("起运港")), s(p.get("目的港")))
            for p in ps if s(p.get("海运费USD")) and not s(p.get("柜型"))]


def c_pod_no_via(ps, ctx):
    return ["目的港含中转串：%s" % s(p.get("目的港"))
            for p in ps if re.search(r"(?i)\bvia\b|经停|中转", s(p.get("目的港")))]


def c_transport_enum(ps, ctx):
    return ["运输方式非法：%s" % s(p.get("运输方式"))
            for p in ps if not TRANSPORT_RE.match(s(p.get("运输方式")))]


def c_no_placeholder(ps, ctx):
    out = []
    for p in ps:
        for f in ("船司", "目的港", "船名航次", "柜型"):
            if s(p.get(f)).lower() in PLACEHOLDERS:
                out.append("%s 写成占位符 %r" % (f, s(p.get(f))))
    return out


def c_price_positive(ps, ctx):
    out = []
    for p in ps:
        v = s(p.get("海运费USD"))
        if not v:
            continue
        try:
            if float(v) <= 0:
                out.append("%s→%s 海运费非正数：%s" % (s(p.get("起运港")), s(p.get("目的港")), v))
        except ValueError:
            out.append("%s→%s 海运费非数值：%s" % (s(p.get("起运港")), s(p.get("目的港")), v))
    return out


def c_currency_present(ps, ctx):
    return ["%s→%s 有价格但缺币种" % (s(p.get("起运港")), s(p.get("目的港")))
            for p in ps if s(p.get("海运费USD")) and not cur(p)]


def c_deadfreight_pair(ps, ctx):
    out = []
    for p in ps:
        amt, cur = s(p.get("亏舱费")), s(p.get("亏舱费币种"))
        if amt and not cur:
            out.append("%s→%s 亏舱费 %s 缺独立币种" % (s(p.get("起运港")), s(p.get("目的港")), amt))
        if amt:
            try:
                if float(amt) < 0:
                    out.append("亏舱费为负数：%s" % amt)
            except ValueError:
                out.append("亏舱费不是整数：%s" % amt)
    return out


def c_int_field_clean(ps, ctx):
    out = []
    for p in ps:
        for f in ("T/T航程", "目免"):
            v = s(p.get(f))
            if v and not re.fullmatch(r"\d+", v):
                out.append("%s 非纯整数：%s" % (f, v))
    return out


def c_etd_single(ps, ctx):
    date_re = re.compile(r"\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}|\d{1,2}月\d{1,2}|\d{1,2}\.\d{1,2}")
    return ["ETD 一格多值：%s" % s(p.get("ETD"))
            for p in ps if len(date_re.findall(s(p.get("ETD")))) > 1]


def c_space_consistency(ps, ctx):
    out = []
    for p in ps:
        qty, spec = s(p.get("箱量")), s(p.get("箱型箱量"))
        if (re.fullmatch(r"\d+", qty) and re.fullmatch(r"\d+\*\S+", spec)
                and not re.search(r"[；;，,+＋、]", spec) and spec.count("*") == 1):
            if spec.split("*")[0].strip() != qty:
                out.append("箱量 %s 与箱型箱量 %s 不一致" % (qty, spec))
    return out


def c_source_row_format(ps, ctx):
    out = []
    for p in ps:
        v = s(p.get("_source_row") or p.get("source_row"))
        if v and not SOURCE_ROW_RE.match(v):
            out.append("来源行格式非法：%s" % v)
    return out


def c_pod_present(ps, ctx):
    return ["目的港与目的码头同时为空（%s）" % s(p.get("起运港"))
            for p in ps if not s(p.get("目的港")) and not s(p.get("目的码头"))]


def c_pod_not_country(ps, ctx):
    return ["目的港是国家/区域名：%s" % s(p.get("目的港"))
            for p in ps if s(p.get("目的港")).upper() in COUNTRY_NAMES]


def c_pod_homonym(ps, ctx):
    out = []
    text = ctx.get("text") or ""
    if "PAMIT" not in text and "Manzanillo(PA)" not in text:
        return out
    for p in ps:
        pod = s(p.get("目的港"))
        if pod in ("Manzanillo", "MANZANILLO"):
            out.append("巴拿马 Manzanillo 未按 Manzanillo(PA) 消歧")
    return out


def c_no_suspended_rows(ps, ctx):
    bad = {"N/A", "/", "SUSPEND", "CASE BY CASE"}
    out = []
    for p in ps:
        for f in ("海运费USD", "目的港"):
            if s(p.get(f)).upper() in bad:
                out.append("%s 写成停接标记 %r" % (f, s(p.get(f))))
    return out


def c_multi_pod_split(ps, ctx):
    return ["目的港一格多港：%s" % s(p.get("目的港"))
            for p in ps if re.search(r"[/、]", s(p.get("目的港")))]


def c_message_id_uniform(ps, ctx):
    ids = {s(p.get("消息ID") or p.get("message_id")) for p in ps}
    ids.discard("")
    return ["一条消息出现多个消息ID：%s" % "、".join(sorted(ids))] if len(ids) > 1 else []


INQUIRY_RE = re.compile(r"帮忙看看报价|询个价|请报价|报个价|麻烦报一下")
QUOTE_HINT_RE = re.compile(r"以上为报价|运价更新|报价更新|价格如下|现舱|现仓|舱位更新")
PRICE_RE = re.compile(r"\d{3,}")


def c_inquiry_no_products(ps, ctx):
    """询价口吻且正文没有任何三位以上数字时，不应当产出产品。"""
    text = s(ctx.get("own_text") or ctx.get("text"))
    if not text or not INQUIRY_RE.search(text) or PRICE_RE.search(text):
        return []
    if QUOTE_HINT_RE.search(text):
        return []
    return ["询价消息无任何报价数字，却产出 %d 条产品" % len(ps)] if ps else []


CHECKS = {name[2:]: fn for name, fn in globals().items() if name.startswith("c_")}


def run_case(case_dir, actual_path=None, quiet=False):
    if (case_dir / "assertions.json").exists():
        return run_assertions(case_dir, actual_path, quiet)
    exp_file = case_dir / "expected.json"
    act_file = Path(actual_path) if actual_path else case_dir / "actual.json"
    if not exp_file.exists():
        return {"case": case_dir.name, "error": "缺 expected.json"}
    expected = products_of(json.loads(exp_file.read_text(encoding="utf-8")))
    if not act_file.exists():
        return {"case": case_dir.name, "error": "缺实际产出：%s" % act_file}
    actual = products_of(json.loads(act_file.read_text(encoding="utf-8")))
    inp = case_dir / "input.json"
    ctx = json.loads(inp.read_text(encoding="utf-8")) if inp.exists() else {}

    pairs, missing, extra = match(expected, actual)
    diffs = []
    for e, a in pairs:
        for f in COMPARE:
            if s(e.get(f)) != s(a.get(f)):
                diffs.append({"field": f, "expected": e.get(f), "actual": a.get(f),
                              "pod": s(e.get("目的港")), "ctype": s(e.get("柜型"))})

    violations = rule_violations(actual, ctx)

    result = {"case": str(case_dir.relative_to(CASES)) if CASES in case_dir.parents else str(case_dir),
              "expected": len(expected), "actual": len(actual),
              "missing": [{"pod": s(e.get("目的港")), "ctype": s(e.get("柜型")),
                           "carrier": s(e.get("船司")), "price": e.get("海运费USD")} for e in missing],
              "extra": [{"pod": s(a.get("目的港")), "ctype": s(a.get("柜型")),
                         "carrier": s(a.get("船司")), "price": a.get("海运费USD")} for a in extra],
              "field_diffs": diffs, "violations": violations}
    result["ok"] = not (missing or extra or diffs or
                        [v for v in violations if v["on_fail"] == "block"])
    if not quiet:
        print(fmt(result))
    return result


def _hits(products, where, contains):
    out = []
    for p in products:
        ok = all(s(p.get(k)) == s(v) for k, v in (where or {}).items())
        if ok and contains:
            ok = all(s(v).lower() in s(p.get(k)).lower() for k, v in contains.items())
        if ok:
            out.append(p)
    return out


def _cmp(actual, spec):
    if not isinstance(spec, dict):
        return actual == spec, "应为 %r，实际 %d" % (spec, actual)
    for op, want in spec.items():
        if op == "equals" and actual != want:
            return False, "应为 %d，实际 %d" % (want, actual)
        if op == "min" and actual < want:
            return False, "至少 %d，实际 %d" % (want, actual)
        if op == "max" and actual > want:
            return False, "至多 %d，实际 %d" % (want, actual)
    return True, ""


def run_assertions(case_dir, actual_path=None, quiet=False):
    """断言模式：只保留人工确认过的结论（条数、有无、字段包含），不要求逐行价格。"""
    act_file = Path(actual_path) if actual_path else case_dir / "actual.json"
    if not act_file.exists():
        return {"case": case_dir.name, "error": "缺实际产出：%s" % act_file}
    actual = products_of(json.loads(act_file.read_text(encoding="utf-8")))
    spec = json.loads((case_dir / "assertions.json").read_text(encoding="utf-8"))
    inp = case_dir / "input.json"
    ctx = json.loads(inp.read_text(encoding="utf-8")) if inp.exists() else {}
    checks = []
    for a in spec.get("assertions", []):
        hits = _hits(actual, a.get("where"), a.get("contains"))
        if a.get("kind") == "exists":
            ok, note = (len(hits) >= 1, "存在 %d 条" % len(hits))
        elif a.get("kind") == "absent":
            ok, note = (len(hits) == 0, "意外 %d 条" % len(hits))
        else:
            ok, note = _cmp(len(hits), a.get("count", {"min": 1}))
        checks.append({"id": a.get("id", "?"), "desc": a.get("desc", ""),
                       "ok": ok, "note": note})
    failed = [c for c in checks if not c["ok"]]
    violations = rule_violations(actual, ctx)
    blocking = [v for v in violations if v["on_fail"] == "block"]
    result = {"case": case_dir.name, "mode": "assertions", "expected": len(checks),
              "actual": len(actual), "assertions": checks,
              "violations": violations, "ok": not failed and not blocking, "failed": failed}
    if not quiet:
        print(fmt_assert(result))
    return result


def fmt_assert(r):
    if r.get("error"):
        return "%s  错误：%s" % (r["case"], r["error"])
    head = "%s  断言 %d 条 / 产品 %d 条  %s" % (
        r["case"], r["expected"], r["actual"], "通过" if r["ok"] else "不通过")
    lines = [head]
    for c in r["assertions"]:
        if not c["ok"]:
            lines.append("  ✗ %s %s（%s）" % (c["id"], c["desc"], c["note"]))
    for v in r.get("violations") or []:
        lines.append("  规则 %s[%s] %s" % (v["id"], v["on_fail"], v["msg"]))
    return "\n".join(lines)


def fmt(r):
    if r.get("error"):
        return "%s  错误：%s" % (r["case"], r["error"])
    lines = ["%s  期望 %d / 实际 %d  %s" % (r["case"], r["expected"], r["actual"],
                                          "通过" if r["ok"] else "不通过")]
    for m in r["missing"]:
        lines.append("  缺失 %s %s %s %s" % (m["pod"], m["ctype"], m["carrier"], m["price"]))
    for x in r["extra"]:
        lines.append("  多余 %s %s %s %s" % (x["pod"], x["ctype"], x["carrier"], x["price"]))
    for d in r["field_diffs"]:
        lines.append("  字段 %s %s/%s：%r → %r" % (d["field"], d["pod"], d["ctype"],
                                                  d["expected"], d["actual"]))
    for v in r["violations"]:
        lines.append("  规则 %s[%s] %s" % (v["id"], v["on_fail"], v["msg"]))
    return "\n".join(lines)


RULES_CACHE = []


def rule_violations(products, ctx):
    out, seen = [], set()
    for rule in load_rules():
        fn = CHECKS.get(rule.get("check") or "")
        if not fn:
            continue
        for msg in fn(products, ctx):
            if (rule["id"], msg) in seen:
                continue
            seen.add((rule["id"], msg))
            out.append({"id": rule["id"], "on_fail": rule["on_fail"], "msg": msg})
    return out


def load_rules():
    global RULES_CACHE
    if not RULES_CACHE and RULES_FILE.exists():
        RULES_CACHE = json.loads(RULES_FILE.read_text(encoding="utf-8"))["rules"]
    return RULES_CACHE


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--case")
    ap.add_argument("--actual")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--json", action="store_true", help="只输出 JSON 汇总")
    args = ap.parse_args()

    if args.self_test:
        bad, scanned = 0, 0
        for d in sorted(CASES.glob("*/*")):
            if (d / "expected.json").exists():
                scanned += 1
                r = run_case(d, actual_path=d / "expected.json", quiet=True)
                if not r.get("ok"):
                    bad += 1
                    print("自检不通过：%s" % d.name)
                    print(fmt(r))
        print("自检：%d 个用例，%d 个不通过" % (scanned, bad))
        return 1 if bad else 0

    targets = []
    if args.all:
        targets = [d for d in sorted(CASES.glob("*/*"))
                   if not d.parent.name.startswith("_")
                   and ((d / "expected.json").exists() or (d / "assertions.json").exists())]
    elif args.case:
        targets = [Path(args.case).resolve()]
    else:
        print("给 --case 或 --all", file=sys.stderr)
        return 2

    if args.all and not args.actual:
        pending = [d for d in targets if not (d / "actual.json").exists()]
        targets = [d for d in targets if (d / "actual.json").exists()]
        if pending:
            print("待跑 %d 个（缺 actual.json）：%s" % (
                len(pending), "、".join(d.name for d in pending)))

    results = [run_case(d, args.actual, quiet=args.json) for d in targets]
    failed = [r for r in results if not r.get("ok")]
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=1))
    print("\n合计 %d 个用例，%d 个不通过" % (len(results), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
