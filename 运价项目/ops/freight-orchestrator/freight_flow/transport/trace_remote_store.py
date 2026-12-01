# -*- coding: utf-8 -*-
"""Production trace intake: validation plus PostgreSQL upserts.

The endpoint accepts data rows (never SQL text) from a single local writer.
Configuration lives in the process environment:

    FREIGHT_TRACE_DSN    production PostgreSQL DSN (required)
    FREIGHT_TRACE_TOKEN  bearer token required by the endpoint
"""
from __future__ import annotations

import hmac
import os
from typing import Any, Dict, Iterable, Sequence

from freight_flow.transport import local_env

TRACE_WRITE_PATH = "/api/trace/v1/batch"
MAX_ROWS = 500
MAX_BODY_BYTES = 2 * 1024 * 1024
CLIENT_ID_MAX = 128

RUN_FIELDS = ("id", "trigger_key", "lane", "mode", "created", "input", "priority")
TASK_FIELDS = ("id", "run_id", "stage", "position", "status", "attempt", "generation",
               "result", "error", "failure_kind", "recoveries")
EVENT_FIELDS = ("run_id", "seq", "at", "stage", "message")

RUN_UPDATE = ", ".join(f"{name}=EXCLUDED.{name}" for name in RUN_FIELDS if name != "id")
TASK_UPDATE = ", ".join(f"{name}=EXCLUDED.{name}" for name in TASK_FIELDS if name != "id")

RUN_SQL = (
    f"INSERT INTO navigator.trace_runs (id, trigger_key, lane, mode, created, input, priority, client_id) "
    f"VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (id) DO UPDATE SET {RUN_UPDATE}, client_id=EXCLUDED.client_id, "
    f"updated_at=now()"
)
TASK_SQL = (
    f"INSERT INTO navigator.trace_tasks (id, run_id, stage, position, status, attempt, generation, result, "
    f"error, failure_kind, recoveries) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
    f"ON CONFLICT (id) DO UPDATE SET {TASK_UPDATE}, updated_at=now()"
)
EVENT_SQL = (
    "INSERT INTO navigator.trace_events (run_id, seq, at, stage, message, client_id) "
    "VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (run_id, seq) DO UPDATE SET "
    "at=EXCLUDED.at, stage=EXCLUDED.stage, message=EXCLUDED.message"
)


def authorized(header: str) -> bool:
    expected = local_env.value("FREIGHT_TRACE_TOKEN")
    if not expected:
        return False
    prefix = "Bearer "
    value = (header or "").strip()
    if not value.startswith(prefix):
        return False
    return hmac.compare_digest(value[len(prefix):].strip(), expected)


def _rows(payload: Dict[str, Any], name: str, fields: Sequence[str]) -> list[dict]:
    raw = payload.get(name) or []
    if not isinstance(raw, list):
        raise ValueError(f"{name} must be a list")
    rows = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError(f"{name} items must be objects")
        row = {field: item.get(field) for field in fields}
        if not row.get("id" if name != "events" else "run_id"):
            raise ValueError(f"{name} item missing id")
        rows.append(row)
    return rows


def validate(payload: Any) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("body must be an object")
    client_id = str(payload.get("client_id") or "local")[:CLIENT_ID_MAX]
    runs = _rows(payload, "runs", RUN_FIELDS)
    tasks = _rows(payload, "tasks", TASK_FIELDS)
    events = _rows(payload, "events", EVENT_FIELDS)
    total = len(runs) + len(tasks) + len(events)
    if total == 0:
        raise ValueError("empty batch")
    if total > MAX_ROWS:
        raise ValueError(f"batch exceeds {MAX_ROWS} rows")
    return {"client_id": client_id, "runs": runs, "tasks": tasks, "events": events}


def _dsn() -> str:
    dsn = local_env.value("FREIGHT_TRACE_DSN") or local_env.value("FREIGHT_POSTGRES_DSN")
    if not dsn:
        raise RuntimeError("trace database is not configured")
    return dsn


def write(batch: Dict[str, Any]) -> Dict[str, int]:
    import psycopg

    client_id = batch["client_id"]
    with psycopg.connect(_dsn()) as connection:
        with connection.cursor() as cursor:
            for row in batch["runs"]:
                cursor.execute(RUN_SQL, (row["id"], row["trigger_key"] or "", row["lane"] or "", row["mode"] or "",
                                         row["created"] or 0, row["input"] or "", row["priority"] or 0, client_id))
            for row in batch["tasks"]:
                cursor.execute(TASK_SQL, (row["id"], row["run_id"] or "", row["stage"] or "", row["position"] or 0,
                                          row["status"] or "", row["attempt"] or 0, row["generation"] or 0,
                                          row["result"], row["error"] or "", row["failure_kind"] or "",
                                          row["recoveries"] or 0))
            for row in batch["events"]:
                cursor.execute(EVENT_SQL, (row["run_id"], row["seq"], row["at"] or 0, row["stage"] or "",
                                           row["message"] or "", client_id))
    return {"runs": len(batch["runs"]), "tasks": len(batch["tasks"]), "events": len(batch["events"])}