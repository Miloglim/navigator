"""Contracts for account-scoped route watchlists and quote refreshes."""
from typing import Final, Literal, TypedDict


ROUTE_UPDATES_ROUTE: Final = "/api/sales/route-updates"
ROUTE_WATCHES_ROUTE: Final = "/api/sales/route-watches"
ROUTE_WATCH_DELETE_ROUTE: Final = "/api/sales/route-watches/delete"
ROUTE_UPDATE_READ_ROUTE: Final = "/api/sales/route-updates/read"

ROUTE_WATCH_MAX: Final = 20
ROUTE_UPDATE_SUGGESTION_LIMIT: Final = 8
ROUTE_UPDATE_DEFAULT_LIMIT: Final = 50
ROUTE_UPDATE_MAX_LIMIT: Final = 100
ROUTE_UPDATE_SOURCE_ROW_LIMIT: Final = 2000
ROUTE_UPDATE_DEFAULT_DAYS: Final = 7
ROUTE_UPDATE_MAX_DAYS: Final = 30
ROUTE_UPDATE_EXPIRING_DAYS: Final = 7
ROUTE_UPDATE_HISTORY_DEPTH: Final = 12
ROUTE_INQUIRY_TASK_LIMIT: Final = 2000

ROUTE_WATCH_KINDS = frozenset({"pol", "pod", "route", "lane"})


class RouteWatchInput(TypedDict, total=False):
    kind: Literal["pol", "pod", "route", "lane"]
    pol: str
    pod: str
    route: str


ROUTE_UPDATE_DDL = {
    "sales_route_watches": """CREATE TABLE IF NOT EXISTS sales_route_watches (
        watch_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, kind TEXT NOT NULL,
        pol TEXT NOT NULL DEFAULT '', pod TEXT NOT NULL DEFAULT '', route TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        UNIQUE(user_id, kind, pol, pod, route),
        CHECK (kind IN ('pol','pod','route','lane')))""",
    "sales_route_update_reads": """CREATE TABLE IF NOT EXISTS sales_route_update_reads (
        user_id TEXT PRIMARY KEY, last_viewed_at TEXT NOT NULL, updated_at TEXT NOT NULL)""",
}

ROUTE_UPDATE_INDEXES = (
    "CREATE INDEX IF NOT EXISTS idx_sales_route_watches_user ON sales_route_watches(user_id,created_at)",
)
