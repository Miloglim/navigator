"""Storage for shared quote-table field suggestions."""
import uuid
from datetime import datetime, timedelta

from core.quote_suggestion_contracts import (QUOTE_SUGGESTION_DDL, QUOTE_SUGGESTION_STALE_DAYS,
    QUOTE_SUGGESTION_TABLE)
from services.quote_suggestions import normalize_field, normalize_scope, normalize_value, rank_candidates, public_candidate

SQLITE_DDL = QUOTE_SUGGESTION_DDL
POSTGRES_DDL = QUOTE_SUGGESTION_DDL


def _row(row):
    return dict(row)


def record(conn, pol, pod, carrier, container, field, value, author_id, author_name, stamp, source="user"):
    parts, key = normalize_scope(pol, pod, carrier)
    field = normalize_field(field)
    value = normalize_value(field, value)
    container = " ".join(str(container or "").split())
    existing = conn.execute(
        "SELECT id,evidence_count FROM " + QUOTE_SUGGESTION_TABLE +
        " WHERE scope_key=? AND field=? AND value=?", (key, field, value)).fetchone()
    if existing:
        conn.execute(
            "UPDATE " + QUOTE_SUGGESTION_TABLE +
            " SET evidence_count=evidence_count+1, last_seen_at=?, updated_at=?, status='active',"
            " author_id=?, author_name=? WHERE id=?",
            (stamp, stamp, author_id, author_name, existing["id"]))
        conn.commit()
        return {"id": existing["id"], "created": False, "value": value}
    try:
        cutoff = (datetime.fromisoformat(str(stamp).replace(" ", "T")) - timedelta(days=QUOTE_SUGGESTION_STALE_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
        mark_stale(conn, cutoff)
    except (TypeError, ValueError):
        pass  # A malformed clock value must not block recording.
    suggestion_id = "qsg_" + uuid.uuid4().hex
    conn.execute(
        "INSERT INTO " + QUOTE_SUGGESTION_TABLE +
        "(id,scope_key,pol,pod,carrier,field,value,container,author_id,author_name,adopt_count,adopter_ids,"
        "evidence_count,source,status,created_at,updated_at,last_seen_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,0,'',1,?,'active',?,?,?)",
        (suggestion_id, key, parts[0], parts[1], parts[2], field, value, container,
         author_id, author_name, source, stamp, stamp, stamp))
    conn.commit()
    return {"id": suggestion_id, "created": True, "value": value}


def query(conn, items, now):
    """Return candidates for a batch of {pol,pod,carrier,field,container} items."""
    results = []
    for item in items:
        try:
            parts, key = normalize_scope(item.get("pol"), item.get("pod"), item.get("carrier"))
            field = normalize_field(item.get("field"))
        except ValueError:
            results.append([])
            continue
        rows = conn.execute(
            "SELECT id,value,author_name,adopt_count,adopter_ids,evidence_count,last_seen_at FROM "
            + QUOTE_SUGGESTION_TABLE +
            " WHERE scope_key=? AND field=? AND status='active' ORDER BY last_seen_at DESC LIMIT 20",
            (key, field)).fetchall()
        rows = [_row(row) for row in rows]
        if item.get("container"):
            container = " ".join(str(item["container"]).split())
            matching = [row for row in rows if container and row.get("container") == container]
            rows = matching or rows
        results.append([public_candidate(row) for row in rank_candidates(rows, now)])
    return results


def adopt(conn, suggestion_id, adopter_id, stamp):
    row = conn.execute("SELECT id,adopter_ids FROM " + QUOTE_SUGGESTION_TABLE + " WHERE id=?", (suggestion_id,)).fetchone()
    if not row:
        raise ValueError("候选值不存在")
    adopters = [value for value in str(row["adopter_ids"] or "").split(",") if value]
    first_adopt = bool(adopter_id) and adopter_id not in adopters
    if first_adopt:
        adopters.append(adopter_id)
    conn.execute(
        "UPDATE " + QUOTE_SUGGESTION_TABLE +
        " SET adopt_count=?, adopter_ids=?, last_adopted_at=COALESCE(?, last_adopted_at), last_seen_at=? WHERE id=?",
        (len(adopters), ",".join(adopters), stamp if first_adopt else None, stamp, suggestion_id))
    conn.commit()
    return {"id": suggestion_id, "adopt_count": len(adopters)}


def mark_stale(conn, cutoff):
    return conn.execute(
        "UPDATE " + QUOTE_SUGGESTION_TABLE + " SET status='stale' WHERE status='active' AND last_seen_at<?",
        (cutoff,)).rowcount


def purge(conn, cutoff, mode="stale"):
    if mode == "mock":
        changed = conn.execute("DELETE FROM " + QUOTE_SUGGESTION_TABLE + " WHERE source='mock'").rowcount
        conn.commit()
        return {"deleted": changed, "mode": mode}
    changed = conn.execute(
        "DELETE FROM " + QUOTE_SUGGESTION_TABLE + " WHERE status='stale' AND last_seen_at<?",
        (cutoff,)).rowcount
    conn.commit()
    return {"deleted": changed, "mode": mode}


def seed_mock(conn, rows, stamp):
    inserted = 0
    for row in rows:
        result = record(conn, row["pol"], row["pod"], row["carrier"], row.get("container", ""),
                        row["field"], row["value"], row.get("author_id", "mock_user"), row.get("author_name", "测试用户"),
                        stamp, source="mock")
        inserted += 1
        if row.get("adopt_count"):
            conn.execute("UPDATE " + QUOTE_SUGGESTION_TABLE + " SET adopt_count=?, adopter_ids=? WHERE id=?",
                         (int(row["adopt_count"]), row.get("adopter_ids", ""), result["id"]))
            conn.commit()
    return inserted
