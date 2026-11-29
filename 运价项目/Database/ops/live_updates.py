"""Background revision broker for pending queues and personal notifications."""
from threading import Condition, Event, Lock, Thread
from typing import Callable

from core.contracts import ADMIN_ROLES, ROLE_OPERATOR
from core.live_update_contracts import LIVE_REVISION_POLL_SECONDS
from services.live_updates import notification_revision, pending_revision


EMPTY_PENDING_REVISION = {
    "awaiting_count": 0,
    "revision": "0000000000000000",
}
EMPTY_NOTIFICATION_REVISION = {
    "unread_count": 0,
    "revision": "0000000000000000",
}


class LiveRevisionBroker:
    """Poll revision inputs once and fan the latest snapshots out to SSE readers."""

    def __init__(self, connect: Callable, logger: Callable[[str, str], None],
                 poll_seconds: int = LIVE_REVISION_POLL_SECONDS):
        self._connect = connect
        self._logger = logger
        self._poll_seconds = max(1, int(poll_seconds))
        self._condition = Condition()
        self._start_lock = Lock()
        self._stop = Event()
        self._thread = None
        self._pending = dict(EMPTY_PENDING_REVISION)
        self._notifications = {}

    def start(self):
        with self._start_lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop.clear()
            self.refresh_now()
            self._thread = Thread(target=self._run, name="live-revision-broker", daemon=True)
            self._thread.start()

    def stop(self):
        self._stop.set()
        with self._condition:
            self._condition.notify_all()
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=self._poll_seconds + 1)

    def _run(self):
        while not self._stop.wait(self._poll_seconds):
            self.refresh_now()

    def refresh_now(self):
        connection = None
        try:
            connection = self._connect()
            pending_row = connection.execute(
                "SELECT COUNT(*) AS total, "
                "SUM(CASE WHEN review_status='awaiting' THEN 1 ELSE 0 END) AS awaiting, "
                "SUM(CASE WHEN review_status='awaiting' AND kind IN ('rates','space') THEN 1 ELSE 0 END) AS queue_awaiting, "
                "MAX(id) AS latest_id, MAX(created_at) AS latest_created, MAX(reviewed_at) AS latest_reviewed "
                "FROM pending_records"
            ).fetchone()
            pending = pending_revision(dict(pending_row or {}))
            notification_rows = connection.execute(
                "SELECT recipient_id, COUNT(*) AS total, "
                "SUM(CASE WHEN read_at IS NULL THEN 1 ELSE 0 END) AS unread, "
                "MAX(created_at) AS latest_created, MAX(read_at) AS latest_read, "
                "MAX(resolved_at) AS latest_resolved, MAX(notification_id) AS latest_id "
                "FROM account_notifications GROUP BY recipient_id"
            ).fetchall()
            notifications = {}
            for row in notification_rows:
                item = dict(row)
                notifications[str(item.get("recipient_id") or "")] = notification_revision(item)
        except Exception as error:  # noqa: BLE001 - the 10-minute fallback remains active
            self._logger("WARN", f"实时版本读取失败：{error}")
            return
        finally:
            if connection is not None:
                connection.close()

        with self._condition:
            changed = pending != self._pending or notifications != self._notifications
            self._pending = pending
            self._notifications = notifications
            if changed:
                self._condition.notify_all()

    def snapshot(self, role: str, user_id: str) -> dict:
        self.start()
        with self._condition:
            pending = dict(self._pending) if role == ROLE_OPERATOR or role in ADMIN_ROLES else None
            notifications = dict(self._notifications.get(str(user_id or ""), EMPTY_NOTIFICATION_REVISION))
        return {"pending": pending, "notifications": notifications}
