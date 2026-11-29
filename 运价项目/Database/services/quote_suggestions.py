"""Pure normalization and ranking for shared quote-table suggestions."""
import re
from datetime import datetime, timezone

from core.quote_suggestion_contracts import (QUOTE_SUGGESTION_FIELDS, QUOTE_SUGGESTION_FT_MAX,
    QUOTE_SUGGESTION_MAX_CANDIDATES, QUOTE_SUGGESTION_SCOPE_MAX, QUOTE_SUGGESTION_TT_MAX,
    QUOTE_SUGGESTION_VALUE_MAX)

_DAYS_RE = re.compile(r"(\d{1,3})")
_VIA_RE = re.compile(r"^VIA\s+(.{1,40})$", re.IGNORECASE)


def normalize_scope_part(value):
    text = " ".join(str(value or "").split())
    if not text or len(text) > QUOTE_SUGGESTION_SCOPE_MAX:
        raise ValueError("航线条件不完整")
    return text


def normalize_scope(pol, pod, carrier):
    parts = [normalize_scope_part(pol), normalize_scope_part(pod), normalize_scope_part(carrier)]
    key = "|".join(part.casefold() for part in parts)
    return parts, key


def normalize_field(value):
    field = str(value or "").strip().upper()
    if field not in QUOTE_SUGGESTION_FIELDS:
        raise ValueError("字段不支持智能补充")
    return field


def normalize_value(field, value):
    field = normalize_field(field)
    text = " ".join(str(value or "").split())
    if not text or len(text) > QUOTE_SUGGESTION_VALUE_MAX:
        raise ValueError("补充值无效")
    if field in ("FT", "TT"):
        match = _DAYS_RE.search(text)
        if not match:
            raise ValueError("天数格式不正确")
        days = int(match.group(1))
        limit = QUOTE_SUGGESTION_FT_MAX if field == "FT" else QUOTE_SUGGESTION_TT_MAX
        if days > limit:
            raise ValueError("天数超出合理范围")
        return str(days)
    upper = text.upper()
    if upper in ("DIRECT", "直航", "直达"):
        return "DIRECT"
    if upper in ("TRANS", "TRANSSHIP", "TRANSSHIPMENT", "中转"):
        return "TRANS"
    via = _VIA_RE.match(text)
    if via:
        return "VIA " + " ".join(part[:1].upper() + part[1:] for part in via.group(1).split())
    if upper.startswith("VIA"):
        raise ValueError("VIA 需要写明中转港")
    raise ValueError("ROUTE 只接受 DIRECT、TRANS 或 VIA 中转港")


def _as_time(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def rank_candidates(rows, now=None):
    """Order candidates by adoption, distinct adopters and evidence, with recency decay."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is not None:
        now = now.astimezone(timezone.utc).replace(tzinfo=None)
    ranked = []
    for row in rows:
        row = dict(row)
        adopters = [value for value in str(row.get("adopter_ids") or "").split(",") if value]
        seen = _as_time(row.get("last_seen_at")) or now
        age_days = max(0.0, (now - seen).total_seconds() / 86400)
        decay = 0.5 ** (age_days / 30)
        score = (0.5 * float(row.get("adopt_count") or 0)
                 + 0.3 * len(set(adopters))
                 + 0.2 * float(row.get("evidence_count") or 0)) * decay
        row["score"] = round(score, 4)
        row["adopter_count"] = len(set(adopters))
        ranked.append(row)
    ranked.sort(key=lambda item: (-item["score"], str(item.get("last_seen_at") or "")))
    return ranked[:QUOTE_SUGGESTION_MAX_CANDIDATES]


def public_candidate(row):
    return {"id": row.get("id"), "value": row.get("value"), "author_name": row.get("author_name"),
            "adopt_count": int(row.get("adopt_count") or 0), "adopter_count": int(row.get("adopter_count") or 0),
            "evidence_count": int(row.get("evidence_count") or 0), "updated_at": row.get("last_seen_at"),
            "score": row.get("score")}
