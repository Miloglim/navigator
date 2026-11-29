"""Contracts for authenticated web-page presence."""
from typing import Final, TypedDict


PRESENCE_HEARTBEAT_ROUTE: Final = "/api/presence/heartbeat"
PRESENCE_CLOSE_ROUTE: Final = "/api/presence/close"
PAGE_SESSIONS_ROUTE: Final = "/api/admin/page-sessions"
PAGE_SESSIONS_FORCE_REFRESH_ROUTE: Final = "/api/admin/page-sessions/force-refresh"
PRESENCE_HEARTBEAT_INTERVAL_SECONDS: Final = 20
PRESENCE_SESSION_TTL_SECONDS: Final = 75
PRESENCE_RETENTION_SECONDS: Final = 30 * 24 * 60 * 60
PRESENCE_CLIENT_ID_MAX_LENGTH: Final = 96
PRESENCE_PAGE_MAX_LENGTH: Final = 160
PRESENCE_MAX_CLIENTS: Final = 5000
PRESENCE_LONG_PAGE_SECONDS: Final = 3600


class PresenceHeartbeatRequest(TypedDict):
    client_id: str
    page_instance_id: str
    page: str
    web_version: str
    web_version_time: str
    data_signature: str
    data_checked_at: str


class PresenceCloseRequest(TypedDict):
    client_id: str
    page_instance_id: str


class PageSessionRow(TypedDict):
    user_id: str
    display_name: str
    role: str
    page: str
    page_loaded_at: str
    last_seen_at: str
    page_age_seconds: int
    seconds_since_heartbeat: int
    activity_status: str
    client_ip: str
    web_version: str
    web_version_time: str
    version_status: str
    data_checked_at: str
    data_status: str
