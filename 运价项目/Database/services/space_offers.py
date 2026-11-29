"""Sales-facing view of capacity records.

A capacity message ("现舱") is a state: the same vessel, port and container type
gets broadcast again every day until it is sold.  Raw ``freight_items`` rows
stay untouched as evidence; this module derives the product identity, the day a
spot offer was last broadcast, and the remaining quantity so sales see one row
per offer instead of one row per broadcast.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

SPOT_TYPE = "现舱"
STATE_TODAY = "today"
STATE_EXPIRED = "expired"

_REMAINING_QTY = re.compile(r"(?:余|剩|还有|可售|可用)\s*[:：]?\s*(\d{1,4})", re.I)
_BOX_QTY = re.compile(r"(?:^|\s)(\d{1,4})\s*[x×*]\s*(?:20|40|45)", re.I)


def _text(value: Any) -> str:
    return str(value or "").strip()


def _date_key(value: Any) -> str:
    return _text(value)[:10]


def available_quantity(row: Dict[str, Any]) -> Optional[int]:
    """Remaining boxes, preferring explicit 余/剩 wording over the printed total."""
    quantity_text = " ".join(_text(row.get(key)) for key in ("box_desc", "remark"))
    match = _REMAINING_QTY.search(quantity_text)
    if match:
        return int(match.group(1))
    raw = _text(row.get("box_qty"))
    if raw.isdigit():
        return int(raw)
    match = _BOX_QTY.search(quantity_text)
    return int(match.group(1)) if match else None


def offer_identity(row: Dict[str, Any]) -> Tuple[str, ...]:
    vessel = _text(row.get("vessel_voyage"))
    return (
        _text(row.get("carrier")), _text(row.get("pol")), _text(row.get("pod")),
        _text(row.get("container_type")), _text(row.get("container_variant")),
        vessel or ("etd:" + _date_key(row.get("etd"))),
    )


def offer_id(row: Dict[str, Any]) -> str:
    raw = "\x1f".join(offer_identity(row))
    return "spo_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def spot_label(day: str, space_type: str) -> str:
    if space_type != SPOT_TYPE or not day:
        return ""
    try:
        return "%d号现舱" % int(day[8:10])
    except ValueError:
        return ""


def decorate_offers(rows: Iterable[Dict[str, Any]], today: str = "",
                    rate_prices: Optional[Dict[Tuple[str, str, str, str], Iterable[float]]] = None
                    ) -> List[Dict[str, Any]]:
    """Attach the sales-facing fields to already collapsed space rows."""
    rate_index: Dict[Tuple[str, str, str, str], set] = {
        key: {float(price) for price in prices}
        for key, prices in (rate_prices or {}).items()
    }

    decorated: List[Dict[str, Any]] = []
    for source in rows:
        row = dict(source)
        day = _date_key(row.get("message_time")) or _date_key(row.get("synced_at"))
        space_type = _text(row.get("space_type"))
        quantity = available_quantity(row)
        price = row.get("price_usd")
        priced = price not in (None, "")
        row["offer_id"] = offer_id(row)
        row["spot_day"] = day
        row["spot_label"] = spot_label(day, space_type)
        row["spot_state"] = ("" if space_type != SPOT_TYPE else
                             (STATE_TODAY if day and day == today else STATE_EXPIRED))
        if row["spot_state"] == STATE_EXPIRED:
            row["expired"] = True
        row["available_qty"] = quantity
        row["price_state"] = "priced" if priced else "ask"
        reference_key = (_text(row.get("carrier")), _text(row.get("pol")),
                         _text(row.get("pod")), _text(row.get("container_type")))
        prices = sorted(rate_index.get(reference_key) or ())
        row["reference_price"] = None if priced or len(prices) != 1 else prices[0]
        row["reference_ambiguous"] = bool(not priced and len(prices) > 1)
        try:
            row["broadcast_count"] = int(row.get("_broadcast_count") or 1)
        except (TypeError, ValueError):
            row["broadcast_count"] = 1
        decorated.append(row)
    return decorated
