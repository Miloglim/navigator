# -*- coding: utf-8 -*-
"""Local SQLite -> production trace intake publisher (single writer).

The publisher starts only when FREIGHT_TRACE_REMOTE_URL is configured. It never
backfills: on startup it records the current event sequence and row fingerprints
and from then on posts only new events and changed runs/tasks.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import socket
import sqlite3
import threading
import time
import urllib.request
from pathlib import Path

from freight_flow.transport import local_env

_LOG = logging.getLogger(__name__)

RUN_FIELDS = ("id", "trigger_key", "lane", "mode", "created", "input", "priority")
TASK_FIELDS = ("id", "run_id", "stage", "position", "status", "attempt", "generation",
               "result", "error", "failure_kind", "recoveries")
EVENT_FIELDS = ("run_id", "seq", "at", "stage", "message")
BATCH_LIMIT = 500
DEFAULT_WINDOW_SECONDS = 3 * 86400
DEFAULT_INTERVAL_SECONDS = 3.0


def _fingerprint(row: sqlite3.Row, fields) -> str:
    payload = json.dumps([row[field] for field in fields], ensure_ascii=False, default=str)
    return hashlib.md5(payload.encode("utf-8")).hexdigest()


class TracePublisher(threading.Thread):
    def __init__(self, db_path, url, token, client_id, interval=DEFAULT_INTERVAL_SECONDS,
                 window_seconds=DEFAULT_WINDOW_SECONDS):
        super().__init__(name="trace-publisher", daemon=True)
        self.db_path = str(db_path)
        self.url = url
        self.token = token
        self.client_id = client_id
        self.interval = interval
        self.window_seconds = window_seconds
        self._stop_event = threading.Event()
        self._last_seq = None
        self._run_prints = {}
        self._task_prints = {}
        self._primed = False

    def stop(self):
        self._stop_event.set()

    def _connect(self):
        target = Path(self.db_path).resolve().as_uri() + "?mode=ro"
        connection = sqlite3.connect(target, uri=True, timeout=5)
        connection.row_factory = sqlite3.Row
        return connection

    def _rows(self, connection, sql, args):
        try:
            return connection.execute(sql, args).fetchall()
        except sqlite3.Error:
            return []

    def _collect(self, connection):
        cutoff = time.time() - self.window_seconds
        runs = self._rows(connection, "SELECT * FROM runs WHERE created >= ? ORDER BY created", (cutoff,))
        tasks = self._rows(connection,
                           "SELECT t.* FROM tasks t JOIN runs r ON r.id = t.run_id "
                           "WHERE r.created >= ? ORDER BY t.run_id, t.position", (cutoff,))
        changed_runs, changed_tasks = [], []
        run_prints, task_prints = {}, {}
        for row in runs:
            print_value = _fingerprint(row, RUN_FIELDS)
            run_prints[row["id"]] = print_value
            if self._run_prints.get(row["id"]) != print_value:
                changed_runs.append({field: row[field] for field in RUN_FIELDS})
        for row in tasks:
            print_value = _fingerprint(row, TASK_FIELDS)
            task_prints[row["id"]] = print_value
            if self._task_prints.get(row["id"]) != print_value:
                changed_tasks.append({field: row[field] for field in TASK_FIELDS})
        return run_prints, task_prints, changed_runs, changed_tasks

    def _collect_events(self, connection):
        if self._last_seq is None:
            return []
        rows = self._rows(connection,
                          "SELECT * FROM events WHERE seq > ? ORDER BY seq LIMIT ?",
                          (self._last_seq, BATCH_LIMIT))
        return [{field: row[field] for field in EVENT_FIELDS} for row in rows]

    def _post(self, payload):
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        request = urllib.request.Request(
            self.url, data=body, method="POST",
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.token})
        with urllib.request.urlopen(request, timeout=15) as response:
            response.read()
            return 200 <= response.status < 300

    def _send(self, runs, tasks, events):
        if runs or tasks:
            if not self._post({"client_id": self.client_id, "runs": runs, "tasks": tasks, "events": []}):
                return False
        for start in range(0, len(events), BATCH_LIMIT):
            if not self._post({"client_id": self.client_id, "runs": [], "tasks": [],
                               "events": events[start:start + BATCH_LIMIT]}):
                return False
        return True

    def cycle(self):
        connection = self._connect()
        try:
            if self._last_seq is None:
                row = self._rows(connection, "SELECT COALESCE(MAX(seq),0) AS seq FROM events", ())
                self._last_seq = int(row[0]["seq"]) if row else 0
            run_prints, task_prints, runs, tasks = self._collect(connection)
            events = self._collect_events(connection)
        finally:
            connection.close()
        if not self._primed:
            self._primed = True
            self._run_prints, self._task_prints = run_prints, task_prints
            return True
        if not (runs or tasks or events):
            return True
        if not self._send(runs, tasks, events):
            return False
        self._run_prints, self._task_prints = run_prints, task_prints
        if events:
            self._last_seq = max(event["seq"] for event in events)
        return True

    def run(self):
        delay = self.interval
        while not self._stop_event.is_set():
            try:
                delivered = self.cycle()
            except Exception as exc:  # noqa: BLE001 - publisher must never kill the service
                _LOG.warning("[trace-publisher] cycle failed: %s", type(exc).__name__)
                delivered = False
            delay = self.interval if delivered else min(max(delay * 2, 15.0), 120.0)
            self._stop_event.wait(delay)


def start_publisher(db_path):
    url = local_env.value("FREIGHT_TRACE_REMOTE_URL")
    token = local_env.value("FREIGHT_TRACE_TOKEN")
    if not url or not token:
        return None
    try:
        interval = float(os.environ.get("FREIGHT_TRACE_PUBLISH_SECONDS", "") or DEFAULT_INTERVAL_SECONDS)
    except ValueError:
        interval = DEFAULT_INTERVAL_SECONDS
    client_id = os.environ.get("FREIGHT_TRACE_CLIENT_ID", "").strip() or socket.gethostname()
    publisher = TracePublisher(db_path, url, token, client_id[:128], interval=max(1.0, interval))
    publisher.start()
    return publisher