"""Read-only heartbeat monitoring routes backed by pipeline receipt files."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List
from zoneinfo import ZoneInfo

from core.contracts import MONITORING_GROUPS_ROUTE, MONITORING_RUNS_ROUTE, MONITORING_SUMMARY_ROUTE, ok
from services.monitoring import summarize_runs

MAX_RECEIPTS = 500
LOCAL_TZ = ZoneInfo("Asia/Shanghai")
ATTENTION_STATES = frozenset({"FAILED", "HELD", "BLOCKED", "NEEDS_REVIEW"})
ACTIVE_STATES = frozenset({"RUNNING", "QUEUED", "RETRY_WAIT", "WAITING", "WAITING_CHILDREN"})


def _local_iso(epoch: Any) -> str:
    try:
        return datetime.fromtimestamp(float(epoch), LOCAL_TZ).isoformat(timespec="seconds")
    except (TypeError, ValueError, OSError):
        return ""


def _artifact_timestamp(runtime_dir: Path, run_id: str, created: Any) -> str:
    try:
        base = float(created)
    except (TypeError, ValueError):
        base = 0.0
    artifact = runtime_dir / "orchestrator" / "artifacts" / str(run_id)
    for name in ("delivery.json", "pull.json"):
        path = artifact / name
        try:
            base = max(base, path.stat().st_mtime)
        except OSError:
            continue
    return _local_iso(base)


def _orchestrator_receipts(runtime_dir: Path) -> List[Dict[str, Any]]:
    """Project group-level pull receipts from the current engine control database."""
    control = runtime_dir / "orchestrator" / "control.sqlite3"
    if not control.is_file():
        return []
    try:
        connection = sqlite3.connect(f"file:{control.as_posix()}?mode=ro", uri=True, timeout=1)
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT r.id,r.created,
                   json_extract(r.input,'$.group.slug') AS group_slug,
                   json_extract(r.input,'$.group.name') AS group_name,
                   p.status AS pull_status,
                   CASE WHEN json_valid(p.result) THEN json_extract(p.result,'$.before') END AS pull_before,
                   CASE WHEN json_valid(p.result) THEN json_extract(p.result,'$.envelope.count') END AS returned_count,
                   CASE WHEN json_valid(p.result)
                        THEN COALESCE(json_array_length(p.result,'$.envelope.messages'),
                                      json_array_length(p.result,'$.messages'),0) END AS new_count,
                   w.status AS watermark_status,
                   CASE WHEN json_valid(w.result) THEN json_extract(w.result,'$.after') END AS watermark_after,
                   (SELECT group_concat(t.status) FROM tasks t WHERE t.run_id=r.id) AS task_statuses
            FROM runs r
            LEFT JOIN tasks p ON p.run_id=r.id AND p.stage='pull'
            LEFT JOIN tasks w ON w.run_id=r.id AND w.stage='watermark'
            WHERE r.mode='production-batch'
            ORDER BY r.created DESC
            LIMIT ?
            """,
            (MAX_RECEIPTS,),
        ).fetchall()
    except (sqlite3.Error, OSError):
        # Monitoring is read-only; an unreadable control DB falls back to legacy receipts.
        return []
    finally:
        if "connection" in locals():
            connection.close()
    receipts: List[Dict[str, Any]] = []
    for row in rows:
        slug = str(row["group_slug"] or "").strip()
        if not slug:
            continue
        states = {state for state in str(row["task_statuses"] or "").split(",") if state}
        if states.intersection(ATTENTION_STATES) or row["pull_status"] in ATTENTION_STATES:
            status = "attention"
        elif states.intersection(ACTIVE_STATES) or row["pull_status"] not in (None, "SUCCEEDED"):
            status = "unknown"
        else:
            status = "ok"
        before = str(row["pull_before"] or "")
        after = str(row["watermark_after"] or "")
        returned = max(0, int(row["returned_count"] or 0))
        new_count = max(0, int(row["new_count"] or 0))
        receipts.append({
            "run_id": row["id"],
            "created_at": _artifact_timestamp(runtime_dir, row["id"], row["created"]),
            "source": "orchestrator",
            "groups": {
                slug: {
                    "group_name": row["group_name"] or slug,
                    "returned": returned,
                    "new": new_count,
                    "watermark_before": before,
                    "watermark_after": after,
                    "watermark_advanced": bool(row["watermark_status"] == "SUCCEEDED" and after and after != before),
                    "status": status,
                }
            },
        })
    return receipts


def load_receipts(runtime_dir: Path) -> List[Dict[str, Any]]:
    """Load compact receipts from the current engine, with legacy receipt fallback."""
    work = runtime_dir / ".work"
    legacy: List[Dict[str, Any]] = []
    for path in sorted(work.glob("run_*/pull_receipt_*.json"), reverse=True)[:MAX_RECEIPTS]:
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(item, dict) and isinstance(item.get("groups"), dict):
                item["run_id"] = path.stem.replace("pull_receipt_", "")
                item.setdefault("source", "legacy")
                legacy.append(item)
        except (OSError, json.JSONDecodeError):
            continue
    current = _orchestrator_receipts(runtime_dir)
    seen = {str(item.get("run_id") or "") for item in current}
    combined = current + [item for item in legacy if str(item.get("run_id") or "") not in seen]
    return sorted(combined, key=lambda item: str(item.get("created_at") or ""), reverse=True)[:MAX_RECEIPTS]


def load_group_names(project_root: Path) -> Dict[str, str]:
    cfg = project_root / "Skill" / "freight-rate-heartbeat" / "scripts" / "config" / "chat_sources.json"
    try:
        raw = json.loads(cfg.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    out: Dict[str, str] = {}
    for item in raw.get("groups") or []:
        slug = str(item.get("slug") or "").strip()
        name = str(item.get("name") or "").strip()
        if slug and name:
            out[slug] = name
    return out


def build_monitoring_get_routes(runtime_dir: Callable[[], Path]) -> Dict[str, Callable[[Dict[str, str]], Dict[str, Any]]]:
    def facts() -> Dict[str, Any]:
        runtime = runtime_dir()
        project_root = runtime.parent.parent if runtime.name == "heartbeat-data" else runtime.parent
        return summarize_runs(load_receipts(runtime), group_names=load_group_names(project_root))

    def summary(_: Dict[str, str]) -> Dict[str, Any]:
        data = facts()
        return ok({"latest_run": data["latest_run"], "totals": data["totals"],
                   "latest": data["latest"], "recent_24h": data["recent_24h"]})

    def groups(_: Dict[str, str]) -> Dict[str, Any]:
        return ok({"groups": facts()["groups"]})

    def runs(q: Dict[str, str]) -> Dict[str, Any]:
        limit = max(1, min(int(q.get("limit") or 30), 200))
        return ok({"runs": facts()["runs"][:limit]})

    return {MONITORING_SUMMARY_ROUTE: summary, MONITORING_GROUPS_ROUTE: groups,
            MONITORING_RUNS_ROUTE: runs}
