"""Pure revision signatures for live UI updates."""
import hashlib
from typing import Mapping


def live_revision_digest(*values: object) -> str:
    text = "\x1f".join(str(value or "") for value in values)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def pending_revision(row: Mapping) -> dict:
    total = int(row.get("total") or 0)
    awaiting = int(row.get("awaiting") or 0)
    queue_awaiting = int(row.get("queue_awaiting") or 0)
    revision = live_revision_digest(
        total, awaiting, queue_awaiting, row.get("latest_id"), row.get("latest_created"),
        row.get("latest_reviewed"),
    )
    return {"awaiting_count": queue_awaiting, "revision": revision}


def notification_revision(row: Mapping) -> dict:
    total = int(row.get("total") or 0)
    unread = int(row.get("unread") or 0)
    revision = live_revision_digest(
        total, unread, row.get("latest_created"), row.get("latest_read"),
        row.get("latest_resolved"), row.get("latest_id"),
    )
    return {"unread_count": unread, "revision": revision}
