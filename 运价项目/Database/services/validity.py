"""Strict validity-window rules shared by ledger writes and validation."""

from datetime import datetime


VALIDITY_START_FIELD = "有效期起"
VALIDITY_END_FIELD = "有效期止"


def _parse_iso_date(value: str, field: str) -> tuple[str, dict | None]:
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return "", {"field": field, "input": value, "msg": f"{field}必须是有效的 ISO 日期 YYYY-MM-DD"}
    if parsed.isoformat() != value:
        return "", {"field": field, "input": value, "msg": f"{field}必须是有效的 ISO 日期 YYYY-MM-DD"}
    return parsed.isoformat(), None


def validation_errors(record: dict) -> list[dict]:
    """Require a complete, real, ordered ISO date interval."""
    start = str(record.get(VALIDITY_START_FIELD) or "").strip()
    end = str(record.get(VALIDITY_END_FIELD) or "").strip()
    errors = []
    if not start:
        errors.append({"field": VALIDITY_START_FIELD, "input": "", "msg": f"{VALIDITY_START_FIELD}不得为空"})
    if not end:
        errors.append({"field": VALIDITY_END_FIELD, "input": "", "msg": f"{VALIDITY_END_FIELD}不得为空"})
    normalized_start, start_error = _parse_iso_date(start, VALIDITY_START_FIELD) if start else ("", None)
    normalized_end, end_error = _parse_iso_date(end, VALIDITY_END_FIELD) if end else ("", None)
    if start_error:
        errors.append(start_error)
    if end_error:
        errors.append(end_error)
    if normalized_start and normalized_end and normalized_start > normalized_end:
        errors.append({
            "field": "有效期",
            "input": f"{normalized_start}..{normalized_end}",
            "msg": f"{VALIDITY_START_FIELD}不得晚于{VALIDITY_END_FIELD}",
        })
    return errors
