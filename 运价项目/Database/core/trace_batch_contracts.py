# -*- coding: utf-8 -*-
"""Trace batch intake contract: data rows only, never SQL text."""
from __future__ import annotations

from typing import Any, Sequence

TRACE_BATCH_ROUTE = "/api/trace/v1/batch"
MAX_ROWS = 500
CLIENT_ID_MAX = 128

RUN_FIELDS = ("id", "trigger_key", "lane", "mode", "created", "input", "priority")
TASK_FIELDS = ("id", "run_id", "stage", "position", "status", "attempt", "generation",
               "result", "error", "failure_kind", "recoveries")
EVENT_FIELDS = ("run_id", "seq", "at", "stage", "message")


def _rows(payload: dict, name: str, fields: Sequence[str]) -> list[dict]:
    raw = payload.get(name) or []
    if not isinstance(raw, list):
        raise ValueError(f"{name} must be a list")
    rows = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError(f"{name} items must be objects")
        row = {field: item.get(field) for field in fields}
        key = "run_id" if name == "events" else "id"
        if not row.get(key):
            raise ValueError(f"{name} item missing {key}")
        rows.append(row)
    return rows


def validate(payload: Any) -> dict:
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