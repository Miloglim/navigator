"""Contracts for authenticated live revision snapshots."""
from typing import Final, TypedDict


LIVE_REVISION_ROUTE: Final = "/api/live-revision"
LIVE_REVISION_POLL_SECONDS: Final = 2
LIVE_REVISION_BROWSER_POLL_MILLISECONDS: Final = 3000
LIVE_REVISION_BROWSER_RETRY_MILLISECONDS: Final = 10000


class PendingLiveRevision(TypedDict):
    revision: str
    awaiting_count: int


class NotificationLiveRevision(TypedDict):
    revision: str
    unread_count: int


class LiveRevisionSnapshot(TypedDict):
    pending: PendingLiveRevision | None
    notifications: NotificationLiveRevision
