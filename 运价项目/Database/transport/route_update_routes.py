"""Thin HTTP adapters for account-scoped route watchlists."""

from core.contracts import ok
from core.route_update_contracts import ROUTE_UPDATE_READ_ROUTE, ROUTE_UPDATES_ROUTE, ROUTE_WATCHES_ROUTE, ROUTE_WATCH_DELETE_ROUTE
from ops import route_updates


def build_route_update_routes(connect):
    def user_id(body):
        value = str(body.get("_actor_id") or "")
        if not value:
            raise PermissionError("请先登录")
        return value

    def listing(query):
        connection = connect()
        try:
            return ok(route_updates.updates(connection, user_id(query), query.get("days"), query.get("limit")))
        finally:
            connection.close()

    def add(body):
        connection = connect()
        try:
            watch = {key: body.get(key, "") for key in ("kind", "pol", "pod", "route")}
            return ok(route_updates.add_watch(connection, user_id(body), watch))
        finally:
            connection.close()

    def delete(body):
        connection = connect()
        try:
            return ok(route_updates.delete_watch(connection, user_id(body), str(body.get("watch_id") or "").strip()))
        finally:
            connection.close()

    def read(body):
        connection = connect()
        try:
            return ok(route_updates.mark_read(connection, user_id(body)))
        finally:
            connection.close()

    return ({ROUTE_UPDATES_ROUTE: listing},
            {ROUTE_WATCHES_ROUTE: add, ROUTE_WATCH_DELETE_ROUTE: delete, ROUTE_UPDATE_READ_ROUTE: read})
