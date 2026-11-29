"""Thin HTTP adapter for account-scoped sales port habits."""
from core.contracts import ok
from core.sales_port_habit_contracts import (
    SALES_PORT_HABITS_LIMIT_PARAM,
    SALES_PORT_HABITS_ROUTE,
)
from ops import sales_port_habits


def build_sales_port_habit_routes(connect):
    def listing(query):
        user_id = str(query.get("_actor_id") or "")
        if not user_id:
            raise PermissionError("请先登录")
        connection = connect()
        try:
            return ok(sales_port_habits.read(
                connection,
                user_id,
                query.get(SALES_PORT_HABITS_LIMIT_PARAM),
            ))
        finally:
            connection.close()

    return {SALES_PORT_HABITS_ROUTE: listing}
