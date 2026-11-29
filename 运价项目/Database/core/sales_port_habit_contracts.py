"""Contracts for account-scoped sales query selection ranking."""
from typing import Final, TypedDict


SALES_PORT_HABITS_ROUTE: Final = "/api/sales/port-habits"
SALES_PORT_HABITS_LIMIT_PARAM: Final = "limit"
SALES_PORT_HABITS_DAYS: Final = 30
SALES_PORT_HABITS_HALF_LIFE_DAYS: Final = 7
SALES_PORT_HABITS_RECENT_DAYS: Final = 1
SALES_PORT_HABITS_RECENT_BURST_MIN: Final = 3
SALES_PORT_HABITS_DEFAULT_LIMIT: Final = 8
SALES_PORT_HABITS_MAX_LIMIT: Final = 20
SALES_PORT_HABIT_SIDES: Final = ("pol", "pod", "carrier")
SALES_PORT_HABIT_KIND_PORT: Final = "port"
SALES_PORT_HABIT_KIND_GROUP: Final = "port_group"
SALES_PORT_HABIT_KIND_CARRIER: Final = "carrier"


class SalesPortHabitRow(TypedDict):
    name: str
    kind: str
    count: int
    recent_count: int
    score: float
    last_searched_at: str


class SalesPortHabitsData(TypedDict):
    window_days: int
    half_life_days: int
    recent_days: int
    recent_burst_min: int
    pol: list[SalesPortHabitRow]
    pod: list[SalesPortHabitRow]
    carrier: list[SalesPortHabitRow]
