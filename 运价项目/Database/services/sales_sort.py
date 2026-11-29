"""Pure sales ordering rules; no IO and no user-supplied SQL identifiers."""
from datetime import date
from functools import cmp_to_key
from core.contracts import (SALES_SORT_PARAM, SALES_SORT_DIRECTION_PARAM,
                            SALES_SORT_FIELDS, SALES_SORT_DIRECTIONS)

PRICE_CABINETS = {"price_20gp": "20GP", "price_40hq": "40HQ/HC", "price_40gp": "40GP",
                  "price_40nor": "40NOR", "price_45hq": "45HQ/HC"}

def parse_sales_sort(query, grouped=False):
    field = str(query.get(SALES_SORT_PARAM) or "").strip()
    direction = str(query.get(SALES_SORT_DIRECTION_PARAM) or "asc").strip()
    if direction not in SALES_SORT_DIRECTIONS:
        raise ValueError("排序方向只能是 asc 或 desc")
    if not field:
        return "", direction
    if field not in SALES_SORT_FIELDS or (grouped and field == "price"):
        raise ValueError("不支持的销售排序字段")
    return field, direction

def sales_order_sql(query):
    field, direction = parse_sales_sort(query)
    if not field:
        return "message_time DESC, id DESC"  # Preserve other consumers' existing default.
    if field in PRICE_CABINETS:
        value = "CASE WHEN container_type = '" + PRICE_CABINETS[field] + "' THEN price_usd ELSE NULL END"
        ordering = "CASE WHEN (" + value + ") IS NULL THEN 1 ELSE 0 END ASC, " + value + " " + direction.upper()
        return ordering + ", message_time DESC, id DESC"
    columns = {"etd": ("etd",), "validity": ("valid_from", "valid_to"),
               "synced_at": ("synced_at",), "message_time": ("message_time",),
               "price": ("price_usd",)}[field]
    clauses = []
    for column in columns:
        value = column if column == "price_usd" else "NULLIF(" + column + ", '')"
        clauses.extend(["CASE WHEN " + value + " IS NULL THEN 1 ELSE 0 END ASC",
                        value + " " + direction.upper()])
    return ", ".join(clauses + ["message_time DESC", "id DESC"])

def _date_key(value):
    try:
        return date.fromisoformat(str(value or "")[:10]).isoformat()
    except ValueError:
        return None  # Legacy unparsed dates are unknown, never guessed.

def _group_values(group, field, price_overrides=None):
    row = group.get("current") or next(iter(group.get("history") or []), {})
    if field in PRICE_CABINETS:
        cabinet = PRICE_CABINETS[field]
        value = (row.get("cab") or {}).get(cabinet)
        entry_id = (row.get("cab_entry_id") or {}).get(cabinet)
        if price_overrides and entry_id in price_overrides:
            value = price_overrides[entry_id]
        return (value,)
    if field == "validity":
        return (_date_key(row.get("valid_from")), _date_key(row.get("valid_to")))
    if field == "etd":
        return (_date_key(row.get("etd")),)
    if field == "message_time":
        return (str(row.get("message_time") or "") or None,)
    return (str(row.get("synced_at") or "") or None,)


def _group_message_time(group):
    row = group.get("current") or next(iter(group.get("history") or []), {})
    return str(row.get("message_time") or "")

def sort_sales_groups(groups, query, price_overrides=None):
    field, direction = parse_sales_sort(query, grouped=True)
    def compare(left, right):
        if field:
            for a, b in zip(_group_values(left, field, price_overrides),
                            _group_values(right, field, price_overrides)):
                a = None if a == "" else a
                b = None if b == "" else b
                if a is None or b is None:
                    if (a is None) != (b is None):
                        return 1 if a is None else -1
                    continue
                result = (a > b) - (a < b)
                if result:
                    return result if direction == "asc" else -result
        left_time, right_time = _group_message_time(left), _group_message_time(right)
        if left_time != right_time:
            return -1 if left_time > right_time else 1
        return 0  # Stable ties retain the cached baseline order.
    return sorted(groups, key=cmp_to_key(compare))
