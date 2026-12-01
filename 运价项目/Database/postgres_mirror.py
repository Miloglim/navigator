# -*- coding: utf-8 -*-
r"""Best-effort write mirror for the ledger's PostgreSQL backend.

Every committed DML statement on the whitelisted business tables is replayed
to a second PostgreSQL connection in commit order. Local commits never wait
for the mirror; failures are retried in the background and finally dropped
with a CRITICAL log entry (the local database stays the source of truth).

Configuration (environment or C:\ProgramData\FreightRate\freight-postgres.env):

    FREIGHT_MIRROR_DSN     production DSN; empty disables the mirror
    FREIGHT_MIRROR_TABLES  comma separated tables, default "pending_records,freight_items"
    FREIGHT_MIRROR_QUEUE_MAX  queued batches before new batches are dropped, default 2000
"""
from __future__ import annotations

import logging
import os
import queue
import re
import threading
import time
from pathlib import Path
from typing import Any, Iterable, Sequence

DEFAULT_ENV_FILE = Path(r"C:\ProgramData\FreightRate\freight-postgres.env")
MIRROR_DSN_KEY = "FREIGHT_MIRROR_DSN"
MIRROR_TABLES_KEY = "FREIGHT_MIRROR_TABLES"
MIRROR_QUEUE_KEY = "FREIGHT_MIRROR_QUEUE_MAX"
DEFAULT_TABLES = "pending_records,freight_items"
DEFAULT_QUEUE_MAX = 2000
MAX_DELIVERY_ATTEMPTS = 20
BACKOFF_MAX_SECONDS = 30.0

DML = re.compile(
    r"^\s*(?:INSERT\s+INTO|UPDATE|DELETE\s+FROM)\s+(?:\"?(?P<schema>[A-Za-z_][\w$]*)\"?\.)?\"?(?P<table>[A-Za-z_][\w$]*)\"?",
    re.IGNORECASE,
)

_LOG = logging.getLogger(__name__)


def _read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return values
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _setting(key: str) -> str:
    if key in os.environ:
        return os.environ.get(key, "").strip()
    return _read_env_file(DEFAULT_ENV_FILE).get(key, "").strip()


def mirror_dsn() -> str:
    return _setting(MIRROR_DSN_KEY)


def enabled() -> bool:
    return bool(mirror_dsn())


def mirror_tables() -> frozenset[str]:
    raw = _setting(MIRROR_TABLES_KEY) or DEFAULT_TABLES
    return frozenset(part.strip().lower() for part in raw.split(",") if part.strip())


def table_of(statement: str) -> str:
    match = DML.match(statement)
    if not match:
        return ""
    return match.group("table").lower()


def is_mirrorable(statement: str) -> bool:
    if not enabled():
        return False
    table = table_of(statement)
    return bool(table) and table in mirror_tables()


class MirrorWriter:
    """Single ordered background writer; one batch per local commit."""

    def __init__(self, dsn: str, maxsize: int = DEFAULT_QUEUE_MAX):
        self._dsn = dsn
        self._queue: queue.Queue = queue.Queue(maxsize=maxsize)
        self._thread = threading.Thread(target=self._run, name="pg-mirror", daemon=True)
        self._thread.start()

    def submit(self, batch: Sequence[tuple[str, tuple[Any, ...]]]) -> None:
        if not batch:
            return
        try:
            self._queue.put_nowait(list(batch))
        except queue.Full:
            _LOG.error("[pg-mirror] queue full, dropped %d statements", len(batch))

    def _connect(self):
        import psycopg
        return psycopg.connect(self._dsn)

    def _deliver(self, batch: list[tuple[str, tuple[Any, ...]]]) -> None:
        delay = 1.0
        for attempt in range(1, MAX_DELIVERY_ATTEMPTS + 1):
            try:
                connection = self._connect()
            except Exception as exc:  # noqa: BLE001 - connection errors are retried
                _LOG.warning("[pg-mirror] connect failed (attempt %d): %s", attempt, type(exc).__name__)
                time.sleep(delay)
                delay = min(delay * 2, BACKOFF_MAX_SECONDS)
                continue
            try:
                with connection.cursor() as cursor:
                    for statement, parameters in batch:
                        cursor.execute("SAVEPOINT mirror_stmt")
                        try:
                            cursor.execute(statement, parameters)
                            if cursor.description is not None:
                                cursor.fetchall()
                        except Exception as exc:  # noqa: BLE001 - duplicate keys are skipped
                            if getattr(exc, "sqlstate", "") == "23505":
                                cursor.execute("ROLLBACK TO SAVEPOINT mirror_stmt")
                            else:
                                raise
                        else:
                            cursor.execute("RELEASE SAVEPOINT mirror_stmt")
                connection.commit()
                return
            except Exception as exc:  # noqa: BLE001 - retried with backoff, then dropped
                try:
                    connection.rollback()
                except Exception:  # noqa: BLE001 - connection is being discarded
                    pass
                _LOG.warning("[pg-mirror] delivery failed (attempt %d): %s", attempt, type(exc).__name__)
                time.sleep(delay)
                delay = min(delay * 2, BACKOFF_MAX_SECONDS)
            finally:
                try:
                    connection.close()
                except Exception:  # noqa: BLE001 - close is best effort
                    pass
        _LOG.critical("[pg-mirror] dropped %d statements after %d attempts", len(batch), MAX_DELIVERY_ATTEMPTS)

    def _run(self) -> None:
        while True:
            batch = self._queue.get()
            try:
                self._deliver(batch)
            finally:
                self._queue.task_done()


_WRITER: MirrorWriter | None = None
_WRITER_LOCK = threading.Lock()


def enqueue(batch: Iterable[tuple[str, tuple[Any, ...]]]) -> None:
    """Hand a committed batch to the writer; never raises into the request path."""
    global _WRITER
    try:
        dsn = mirror_dsn()
        if not dsn:
            return
        with _WRITER_LOCK:
            if _WRITER is None:
                try:
                    maxsize = int(_setting(MIRROR_QUEUE_KEY) or DEFAULT_QUEUE_MAX)
                except ValueError:
                    maxsize = DEFAULT_QUEUE_MAX
                _WRITER = MirrorWriter(dsn, maxsize=max(1, maxsize))
            writer = _WRITER
        writer.submit(list(batch))
    except Exception as exc:  # noqa: BLE001 - mirroring must not fail the local commit
        _LOG.error("[pg-mirror] enqueue failed: %s", type(exc).__name__)