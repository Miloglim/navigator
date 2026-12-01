"""Read-only backlog projection for the growth sync outbox.""" 
from datetime import datetime, timezone

from core.growth_contracts import GROWTH_SYNC_TABLE

ALERT_PENDING_COUNT = 200
ALERT_OLDEST_PENDING_HOURS = 2


def _age_hours(value, now):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=now.tzinfo or timezone.utc)
    seconds = (now - parsed).total_seconds()
    return round(max(0, seconds) / 3600, 1)


def stats(connection, now=None):
    """Count outbox rows by status and expose the oldest pending age."""
    now = now or datetime.now(timezone.utc)
    counts = {row[0]: int(row[1]) for row in connection.execute(
        f"SELECT status,count(*) FROM {GROWTH_SYNC_TABLE} GROUP BY status")}
    oldest = connection.execute(
        f"SELECT min(created_at) FROM {GROWTH_SYNC_TABLE} WHERE status='pending'").fetchone()
    oldest_pending = oldest[0] if oldest else None
    return {
        "pending": counts.get("pending", 0),
        "held": counts.get("held", 0),
        "invalid": counts.get("invalid", 0),
        "sent": counts.get("sent", 0),
        "oldest_pending_at": oldest_pending,
        "oldest_pending_hours": _age_hours(oldest_pending, now),
    }


def alerts(snapshot):
    """Return human-readable warnings for a backlog snapshot."""
    messages = []
    if snapshot.get("pending", 0) >= ALERT_PENDING_COUNT:
        messages.append(f"积分待同步积压 {snapshot['pending']} 条")
    age = snapshot.get("oldest_pending_hours")
    if age is not None and age >= ALERT_OLDEST_PENDING_HOURS:
        messages.append(f"最老待同步记录已等待 {age} 小时")
    return messages
