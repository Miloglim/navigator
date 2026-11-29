# -*- coding: utf-8 -*-
"""db_client.py — 运价心跳对「运价台账」(freight_manual.db / manual_server.py) 的唯一对接层。

对齐 docs/agent-input-contract.md：
  · 本机兼容写：POST /api/pending + x-push-token；公司 Agent 写：POST /api/agent/intake/v1 + Bearer。
  · 两条路径都只进待审核，人工放行才落业务表；解析阻塞写 /api/review-issues。
    绝不碰 /api/push、/api/record/*、/api/master/save。
  · 预校验：POST /api/validate（采集凭据鉴权、只读不写库），传前跑一次，拿每条 {ok, resolved, errors}。
  · 主数据：GET /api/master?full=1，港口/船司/航线/港群合法值以它为准（skill 不自拼第二套归一）。

manual_server 是本机 HTTP（默认 127.0.0.1:8795），python urllib 可直连，无需像 dws 那样由宿主逐条跑。
连接参数读 heartbeat/spec.json 的 db_conn；本机模式可被 FRT_DB_URL / FRT_DB_TOKEN 覆盖。
公司 Agent 模式设置 FRT_TRANSPORT=agent、NAVIGATOR_AGENT_API_URL、NAVIGATOR_AGENT_API_TOKEN。
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request
import paths as P

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = P.CONTRACT
_CONN = _spec.get("db_conn", {})
BATCH_LIMIT = int(_spec.get("batch_limit", 1000))
AGENT_SCHEMA_VERSION = "1.0"
AGENT_INTAKE_PATH = "/api/agent/intake/v1"
PENDING_PATH = "/api/pending"
PENDING_REPAIR_PATH = "/api/agent/pending/repair"
MASTER_ENSURE_PATH = "/api/agent/master/ensure"
REVIEW_ISSUES_PATH = "/api/review-issues"
REVIEW_ISSUES_BATCH_LIMIT = 200


def _base():
    return (os.environ.get("FRT_DB_URL") or _CONN.get("server_url") or "http://127.0.0.1:8795").rstrip("/")


def _token():
    t = os.environ.get("FRT_DB_TOKEN")
    if t:
        return t.strip()
    p = P.resolve(_CONN.get("token_file"))
    if p and os.path.exists(p):
        return open(p, encoding="utf-8").read().strip()
    return ""


def _agent_mode():
    configured = (os.environ.get("FRT_TRANSPORT", "").strip().lower()
                  or str(_CONN.get("transport") or "").strip().lower())
    if configured in {"agent", "legacy"}:
        return configured == "agent"
    return bool(_agent_api_url()
                or os.environ.get("NAVIGATOR_AGENT_API_TOKEN", "").strip()
                or os.environ.get("FRT_AGENT_TOKEN", "").strip())


def _agent_token():
    value = (os.environ.get("NAVIGATOR_AGENT_API_TOKEN", "").strip()
             or os.environ.get("FRT_AGENT_TOKEN", "").strip())
    if value:
        return value
    path = P.resolve(_CONN.get("agent_token_file"))
    if path and os.path.exists(path):
        return open(path, encoding="utf-8").read().strip()
    return ""


def _agent_api_url():
    return (os.environ.get("NAVIGATOR_AGENT_API_URL", "").strip()
            or str(_CONN.get("agent_api_url") or "").strip())


def _agent_intake_url():
    explicit = _agent_api_url()
    return explicit or _base() + AGENT_INTAKE_PATH


def _agent_root():
    explicit = _agent_api_url()
    if not explicit:
        return _base()
    parsed = urllib.parse.urlsplit(explicit)
    path = parsed.path.rstrip("/")
    if path.endswith(AGENT_INTAKE_PATH):
        path = path[:-len(AGENT_INTAKE_PATH)].rstrip("/")
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, path, "", "")).rstrip("/")


def _root():
    return _agent_root() if _agent_mode() else _base()


def origin():
    return _CONN.get("origin") or "agent"


def images_dir():
    return P.resolve(_CONN.get("images_dir")) or ""


def _request(method, path, body=None, token=True, timeout=120, url=None):
    if url is None:
        url = _root() + path
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        if _agent_mode():
            value = _agent_token()
            if value:
                req.add_header("Authorization", "Bearer " + value)
        else:
            req.add_header("x-push-token", _token())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "ignore")
        try:
            return json.loads(raw)
        except Exception:  # noqa: BLE001 - 非 JSON 错误体也归一成结构化
            return {"ok": False, "error": raw or ("HTTP %d" % e.code), "code": e.code}
    except Exception as e:  # noqa: BLE001 - 连不上服务等情况
        return {"ok": False, "error": "%s: %s" % (type(e).__name__, e), "unreachable": True}


def master(full=True):
    """港口/船司/航线/港群主数据。归一以它为准，skill 不再自拼映射。"""
    return _request("GET", "/api/master" + ("?full=1" if full else ""))


def validate(kind, records):
    """服务端权威预校验（不写库）。返回 {ok, results:[{ok,resolved,errors}, ...]} 或结构化错误。"""
    return _request("POST", "/api/validate", {"table": kind, "records": records})


def resolve_names(source_group, items):
    """Read-only unified name resolution; never creates master rows."""
    return _request("POST", "/api/master/resolve", {"source_group": source_group, "items": items})


def submit(kind, records):
    """提交待审核；公司模式自动使用版本化 Agent Intake Bearer。"""
    if _agent_mode():
        return _agent_result(_request("POST", AGENT_INTAKE_PATH, _agent_body(kind, records), token=True,
                                      url=_agent_intake_url()))
    return _request("POST", PENDING_PATH,
                    {"table": kind, "origin": origin(), "records": records}, token=True)


def submit_missing(kind, records):
    """同一来源修复后的补行入口：保留已有行及审计，只新增缺失产品。"""
    if _agent_mode():
        return _agent_result(_request("POST", AGENT_INTAKE_PATH,
                                      _agent_body(kind, records, preserve_existing_source_rows=True),
                                      token=True, url=_agent_intake_url()))
    return _request("POST", PENDING_PATH, {
        "table": kind,
        "origin": origin(),
        "records": records,
        "preserve_other_sources": True,
        "preserve_existing_source_rows": True,
    }, token=True)


def _agent_result(response):
    """Keep existing callers on the legacy top-level receipt shape."""
    data = response.get("data") if isinstance(response, dict) else None
    if response.get("ok") is True and isinstance(data, dict):
        return {**data, "ok": True}
    return response


def _agent_body(kind, records, preserve_existing_source_rows=False):
    return {
        "schema_version": AGENT_SCHEMA_VERSION,
        "kind": kind,
        "agent": {
            "name": os.environ.get("NAVIGATOR_AGENT_NAME", "").strip() or "freight-rate-heartbeat",
            "version": os.environ.get("NAVIGATOR_AGENT_VERSION", "").strip() or str(_spec.get("version") or ""),
        },
        "records": records,
        "preserve_other_sources": True,
        "preserve_existing_source_rows": bool(preserve_existing_source_rows),
    }


def pending(status="awaiting", kind=None, limit=200):
    """Read pending rows with the same token transport; read-only and never approves."""
    query = {"status": status, "limit": max(1, min(int(limit), 1000))}
    if kind:
        query["kind"] = kind
    return _request("GET", PENDING_PATH + "?" + urllib.parse.urlencode(query), token=True)


def report_review_issues(issues):
    """Persist source-level parsing blockers for operator review."""
    return _request("POST", REVIEW_ISSUES_PATH, {"issues": issues}, token=True)


def settle_review_issue(source_group, message_id, pending_ids):
    return _request("POST", "/api/agent/review-issues/settle", {
        "source_group": source_group, "message_id": message_id,
        "pending_ids": pending_ids, "expected_count": len(pending_ids)}, token=True)


def dismiss_review_issue(source_group, message_id):
    return _request("POST", "/api/agent/review-issues/noise", {
        "source_group": source_group, "message_id": message_id}, token=True)


def chunks(records):
    """按台账单次上限（1000 条）切片，供上层逐批 submit。"""
    n = max(1, min(BATCH_LIMIT, BATCH_LIMIT))
    for i in range(0, len(records), n):
        yield records[i:i + n]


if __name__ == "__main__":  # 冒烟：python db_client.py 打一发主数据 + 一条预校验（不写库）
    m = master()
    print("master ok=%s ports=%d carriers=%d routes=%d groups=%d" % (
        m.get("ok"), len(m.get("ports") or []), len(m.get("carriers") or []),
        len(m.get("routes") or []), len(m.get("portGroups") or [])))
    probe = validate("rates", [{"起运港": "青岛", "目的港": "Santos", "船司": "MSK",
                                "柜型": "40HQ/HC", "海运费USD": 2850,
                                "有效期起": "2026-09-10", "有效期止": "2026-09-16",
                                "消息原文": "db_client smoke", "消息时间": "2026-09-10 10:00"}])
    print("validate:", json.dumps(probe, ensure_ascii=False)[:300])


def ensure_master(body):
    """Evidence-backed additive port/scoped-alias repair; cannot overwrite masters."""
    return _request("POST", MASTER_ENSURE_PATH, body)


def repair_pending(body):
    """Repair an unreviewed Agent row without changing source or review decisions."""
    return _request("POST", PENDING_REPAIR_PATH, body)
