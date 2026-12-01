"""Session-bound, append-only account experience persistence."""
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from core.contracts import ADMIN_ROLES, ok
from core.growth_contracts import (GROWTH_APPROVAL_EVENT, GROWTH_APPROVAL_POINTS,
                                   GROWTH_CORRECTION_EVENT, GROWTH_CORRECTION_POINTS,
                                   GROWTH_DAILY_ACTIVITY_POINTS, GROWTH_DAILY_CAP,
                                   GROWTH_DETAIL_DAILY_LIMIT, GROWTH_DETAIL_EVENT,
                                   GROWTH_DETAIL_POINTS, GROWTH_DING_EVENT,
                                   GROWTH_DING_POINTS, GROWTH_EVENT_LABELS,
                                   GROWTH_GOVERNANCE_EVENT, GROWTH_GOVERNANCE_ITEM_EVENT,
                                   GROWTH_GOVERNANCE_POINTS, CENTER_GROWTH_EVENTS,
                                   GROWTH_GROUP_APPROVAL_EVENT,
                                   GROWTH_GROUP_APPROVAL_POINTS,
                                   GROWTH_SYNC_TABLE,
                                   CENTER_SUPPORTED_EVENTS, CENTER_SUPPORTED_RULE_VERSION,
                                   GROWTH_HISTORY_SIZE,
                                   GROWTH_LEGACY_SEARCH_EVENT, GROWTH_REVIEW_EVENT,
                                   GROWTH_QUOTE_EDIT_EVENT, GROWTH_QUOTE_EDIT_POINTS,
                                   GROWTH_REALTIME_EVENT, GROWTH_REALTIME_POINTS,
                                   GROWTH_ADMIN_DEBUG_UNLIMITED,
                                   GROWTH_RESET_EVENT,
                                   GROWTH_RULE_VERSION, GROWTH_SEARCH_EVENT,
                                   GROWTH_SEARCH_DAILY_LIMIT, GROWTH_SEARCH_POINTS,
                                   GROWTH_TUTORIAL_EVENT, GROWTH_TUTORIAL_POINTS)
from services.account_growth import (GROWTH_XP_PER_CYCLE, award_feedback,
                                     map_legacy_xp, pagination, summary)
from ops import center_auth

BUSINESS_TIMEZONE = ZoneInfo("Asia/Shanghai")
CENTER_SYNC_INVALID_STREAK_LIMIT = 20
CENTER_SYNC_MAX_ATTEMPTS = 24
CENTER_SYNC_BACKOFF_BASE_SECONDS = 300
CENTER_SYNC_BACKOFF_MAX_SECONDS = 3600
CENTER_EVENT_MAX_POINTS = {
    GROWTH_LEGACY_SEARCH_EVENT: 2,
    GROWTH_SEARCH_EVENT: GROWTH_SEARCH_POINTS,
    GROWTH_REVIEW_EVENT: GROWTH_DAILY_ACTIVITY_POINTS,
    GROWTH_GOVERNANCE_EVENT: GROWTH_GOVERNANCE_POINTS,
    GROWTH_GOVERNANCE_ITEM_EVENT: GROWTH_GOVERNANCE_POINTS,
    GROWTH_APPROVAL_EVENT: GROWTH_APPROVAL_POINTS,
    GROWTH_CORRECTION_EVENT: GROWTH_CORRECTION_POINTS,
    GROWTH_DETAIL_EVENT: GROWTH_DETAIL_POINTS,
    GROWTH_DING_EVENT: GROWTH_DING_POINTS,
    GROWTH_REALTIME_EVENT: GROWTH_REALTIME_POINTS,
    GROWTH_TUTORIAL_EVENT: GROWTH_TUTORIAL_POINTS,
    GROWTH_QUOTE_EDIT_EVENT: GROWTH_QUOTE_EDIT_POINTS,
}


def _today():
    return datetime.now(BUSINESS_TIMEZONE).date().isoformat()


def _admin_debug_unlimited(connection, user_id):
    if not GROWTH_ADMIN_DEBUG_UNLIMITED:
        return False
    row = connection.execute("SELECT role FROM operators WHERE user_id=?", (user_id,)).fetchone()
    return bool(row and str(row["role"] or "") in ADMIN_ROLES)


def _read(connection, user_id, day, limit, offset):
    totals = connection.execute(
        "SELECT COALESCE(SUM(CASE WHEN rule_version=1 THEN points ELSE 0 END),0) AS legacy_xp,"
        "COALESCE(SUM(CASE WHEN rule_version>=2 THEN CASE WHEN event_type=? THEN -points ELSE points END ELSE 0 END),0) AS current_xp "
        "FROM account_experience_events WHERE user_id=?", (GROWTH_RESET_EVENT,user_id)).fetchone()
    total = map_legacy_xp(totals["legacy_xp"]) + int(totals["current_xp"])
    daily_earned = int(connection.execute(
        "SELECT COALESCE(SUM(points),0) FROM account_experience_events "
        "WHERE user_id=? AND rule_version>=2 AND event_type<>? AND created_at LIKE ?",
        (user_id, GROWTH_RESET_EVENT, day + "%")).fetchone()[0])
    search_count = int(connection.execute(
        "SELECT COUNT(*) FROM account_experience_events WHERE user_id=? AND event_type IN (?,?) "
        "AND created_at LIKE ?",
        (user_id, GROWTH_LEGACY_SEARCH_EVENT, GROWTH_SEARCH_EVENT, day + "%")).fetchone()[0])
    awarded = search_count >= GROWTH_SEARCH_DAILY_LIMIT and not _admin_debug_unlimited(connection, user_id)
    count = connection.execute("SELECT COUNT(*) FROM account_experience_events WHERE user_id=?", (user_id,)).fetchone()[0]
    events = [dict(row) for row in connection.execute(
        "SELECT event_id,event_type,subject_key,points,rule_version,created_at FROM account_experience_events "
        "WHERE user_id=? ORDER BY created_at DESC,event_id DESC LIMIT ? OFFSET ?", (user_id, limit, offset))]
    for event in events:
        if event['event_type'] == GROWTH_RESET_EVENT:
            event['points'] = -int(event['points'])
        event['event_label'] = GROWTH_EVENT_LABELS.get(event['event_type'], event['event_type'])
        if int(event.get('rule_version') or 0) < GROWTH_RULE_VERSION and not event['event_label'].endswith('（旧规则）'):
            event['event_label'] += '（旧规则）'
    return {"summary": summary(total, awarded), "history": events, "total": count,
            "today_xp": daily_earned,
            "limit": limit, "offset": offset, "rule": {
                "version": GROWTH_RULE_VERSION,
                "daily_search_points": GROWTH_SEARCH_POINTS,
                "daily_search_limit": GROWTH_SEARCH_DAILY_LIMIT,
                "approval_points": GROWTH_APPROVAL_POINTS,
                "group_approval_points": GROWTH_GROUP_APPROVAL_POINTS,
                "detail_points": GROWTH_DETAIL_POINTS,
                "detail_daily_limit": GROWTH_DETAIL_DAILY_LIMIT,
                "ding_points": GROWTH_DING_POINTS,
                "realtime_points": GROWTH_REALTIME_POINTS,
                "tutorial_points": GROWTH_TUTORIAL_POINTS,
                "quote_edit_points": GROWTH_QUOTE_EDIT_POINTS,
                "daily_cap": GROWTH_DAILY_CAP,
                "cycle_xp": GROWTH_XP_PER_CYCLE}}


def _record(connection, user_id, event_type, subject_key, points, stamp, daily_cap=GROWTH_DAILY_CAP):
    if not user_id or not subject_key or points <= 0:
        return {"awarded": False, "points": 0}
    if connection.execute(
            "SELECT 1 FROM account_experience_events WHERE user_id=? AND event_type=? AND subject_key=?",
            (user_id, event_type, subject_key)).fetchone():
        return {"awarded": False, "points": 0}
    day = stamp[:10]
    earned = int(connection.execute(
        "SELECT COALESCE(SUM(points),0) FROM account_experience_events "
        "WHERE user_id=? AND rule_version>=2 AND event_type<>? AND created_at LIKE ?",
        (user_id, GROWTH_RESET_EVENT, day + "%")).fetchone()[0])
    granted = int(points) if daily_cap is None else min(int(points), max(0, int(daily_cap) - earned))
    if granted <= 0:
        return {"awarded": False, "points": 0}
    event_id = "xp_" + uuid.uuid4().hex
    inserted = connection.execute(
        "INSERT INTO account_experience_events(event_id,user_id,event_type,subject_key,points,rule_version,created_at) "
        "VALUES(?,?,?,?,?,?,?) ON CONFLICT(user_id,event_type,subject_key) DO NOTHING",
        (event_id, user_id, event_type, subject_key,
         granted, GROWTH_RULE_VERSION, stamp))
    if inserted.rowcount == 1 and event_type in CENTER_GROWTH_EVENTS:
        connection.execute(
            f"INSERT INTO {GROWTH_SYNC_TABLE}(event_id,user_id,status,attempts,created_at) "
            "VALUES(?,?,'pending',0,?) ON CONFLICT(event_id) DO NOTHING",
            (event_id, user_id, stamp))
    return {"awarded": inserted.rowcount == 1,
            "points": granted if inserted.rowcount == 1 else 0}


def _record_many_uncapped(connection, user_id, event_type, subjects, stamp):
    """Batch append uncapped review facts without changing their idempotency or center outbox."""
    points_by_subject = {}
    for subject_key, points in subjects:
        key = str(subject_key or "")
        if key and int(points) > 0 and key not in points_by_subject:
            points_by_subject[key] = int(points)
    if not points_by_subject:
        return 0
    existing = set()
    keys = list(points_by_subject)
    for start in range(0, len(keys), 400):
        chunk = keys[start:start + 400]
        placeholders = ",".join("?" for _ in chunk)
        existing.update(row[0] for row in connection.execute(
            "SELECT subject_key FROM account_experience_events "
            "WHERE user_id=? AND event_type=? AND subject_key IN (" + placeholders + ")",
            [user_id, event_type, *chunk]))
    pending = [(key, points_by_subject[key]) for key in keys if key not in existing]
    awarded = 0
    for start in range(0, len(pending), 100):
        chunk = pending[start:start + 100]
        event_rows = []
        values = []
        for subject_key, points in chunk:
            event_id = "xp_" + uuid.uuid4().hex
            event_rows.append((event_id, user_id, stamp))
            values.extend([event_id, user_id, event_type, subject_key, points,
                           GROWTH_RULE_VERSION, stamp])
        row_sql = "(?,?,?,?,?,?,?)"
        inserted = connection.execute(
            "INSERT INTO account_experience_events(event_id,user_id,event_type,subject_key,points,rule_version,created_at) "
            "VALUES " + ",".join(row_sql for _ in chunk) +
            " ON CONFLICT(user_id,event_type,subject_key) DO NOTHING",
            values)
        inserted_points = sum(points for _, points in chunk)
        awarded += (inserted_points if inserted.rowcount == len(chunk) else
                    int(inserted.rowcount or 0) * int(chunk[0][1]))
        if inserted.rowcount and event_type in CENTER_GROWTH_EVENTS:
            oid_placeholders = ",".join("(?,?,'pending',0,?)" for _ in event_rows)
            outbox_values = []
            for event_id, owner_id, created_at in event_rows:
                outbox_values.extend([event_id, owner_id, created_at])
            connection.execute(
                f"INSERT INTO {GROWTH_SYNC_TABLE}(event_id,user_id,status,attempts,created_at) "
                "VALUES " + oid_placeholders + " ON CONFLICT(event_id) DO NOTHING",
                outbox_values)
    return awarded


def _lock_user(connection, user_id):
    engine = getattr(connection, "engine", "sqlite")
    if engine == "postgres":
        connection.execute("SELECT user_id FROM operators WHERE user_id=? FOR UPDATE", (user_id,)).fetchone()
    elif not getattr(connection, "in_transaction", False):
        connection.execute("BEGIN IMMEDIATE")


def award_event(connection, user_id, event_type, subject_key, points, now=None):
    """Append one verified event and return the same feedback shape as business awards."""
    stamp = now or datetime.now(BUSINESS_TIMEZONE).isoformat(timespec="seconds")
    _lock_user(connection, user_id)
    result = _record(connection, user_id, event_type, str(subject_key), int(points), stamp, None)
    connection.commit()
    state = _read(connection, user_id, stamp[:10], 1, 0)
    return award_feedback(state["summary"], result["points"], state["today_xp"], None)


def award_interactions(connection, body, now=None):
    """Turn validated UI interactions into capped, idempotent experience events."""
    user_id = str(body.get("_actor_id") or "").strip()
    events = body.get("events") if isinstance(body, dict) else None
    if not user_id or not isinstance(events, list):
        return None
    stamp = now or datetime.now(BUSINESS_TIMEZONE).isoformat(timespec="seconds")
    day = stamp[:10]
    _lock_user(connection, user_id)
    admin_debug = _admin_debug_unlimited(connection, user_id)
    detail_used = int(connection.execute(
        "SELECT COUNT(*) FROM account_experience_events WHERE user_id=? AND event_type=? AND created_at LIKE ?",
        (user_id, GROWTH_DETAIL_EVENT, day + "%")).fetchone()[0])
    awarded = 0
    for event in events:
        if not isinstance(event, dict):
            continue
        component = str(event.get("component") or "")
        action = str(event.get("action") or "")
        client_event_id = str(event.get("client_event_id") or "")
        metadata = event.get("metadata") if isinstance(event.get("metadata"), dict) else {}
        event_type = ""
        subject_key = ""
        points = 0
        if component == "sales_rate_detail" and action == "open":
            if detail_used >= GROWTH_DETAIL_DAILY_LIMIT and not admin_debug:
                continue
            detail_used += 1
            event_type, points = GROWTH_DETAIL_EVENT, GROWTH_DETAIL_POINTS
            subject_key = "detail:" + client_event_id
        elif component == "sales_missing_rate" and action == "report_missing_rate":
            event_type, points = GROWTH_DING_EVENT, GROWTH_DING_POINTS
            subject_key = "ding:" + str(metadata.get("query_id") or client_event_id)
        elif component == "sales_realtime_query" and action == "submit":
            event_type, points = GROWTH_REALTIME_EVENT, GROWTH_REALTIME_POINTS
            subject_key = "realtime:" + client_event_id
        elif component == "tutorial" and action == "complete":
            event_type, points = GROWTH_TUTORIAL_EVENT, GROWTH_TUTORIAL_POINTS
            subject_key = "tutorial"
        if not event_type or not subject_key:
            continue
        awarded += _record(connection, user_id, event_type, subject_key, points, stamp, None)["points"]
    connection.commit()
    state = _read(connection, user_id, day, 1, 0)
    return award_feedback(state["summary"], awarded, state["today_xp"], None)


def award_business_activity(connection, user_id, activity_event, subjects=(), now=None, activity_daily_cap=GROWTH_DAILY_CAP):
    """Record verified server-side work without letting XP failure alter business data."""
    stamp = now or datetime.now(BUSINESS_TIMEZONE).isoformat(timespec="seconds")
    day = stamp[:10]
    engine = getattr(connection, "engine", "sqlite")
    if engine == "postgres":
        connection.execute("SELECT user_id FROM operators WHERE user_id=? FOR UPDATE", (user_id,)).fetchone()
    elif not getattr(connection, "in_transaction", False):
        connection.execute("BEGIN IMMEDIATE")
    activity_points = (GROWTH_GOVERNANCE_POINTS if activity_event == GROWTH_GOVERNANCE_EVENT
                       else GROWTH_DAILY_ACTIVITY_POINTS)
    result = _record(connection, user_id, activity_event, day,
                     activity_points, stamp, activity_daily_cap)
    awarded = result["points"]
    uncapped = {}
    for event_type, subject_key, points in subjects:
        cap = None if event_type in (GROWTH_APPROVAL_EVENT, GROWTH_CORRECTION_EVENT) else GROWTH_DAILY_CAP
        if cap is None:
            uncapped.setdefault(event_type, []).append((subject_key, points))
        else:
            awarded += _record(connection, user_id, event_type, str(subject_key), points, stamp, cap)["points"]
    for event_type, items in uncapped.items():
        awarded += _record_many_uncapped(connection, user_id, event_type, items, stamp)
    connection.commit()
    state = _read(connection, user_id, day, 1, 0)
    return award_feedback(state["summary"], awarded, state["today_xp"],
                          GROWTH_DAILY_CAP)


def sync_center(connection, base_url, token, user_id, limit=100, now=None):
    """Drain durable Navigator growth facts into the central account authority."""
    if not base_url or not token or not user_id:
        return 0
    current = now or datetime.now(BUSINESS_TIMEZONE)
    stamp = current.isoformat(timespec="seconds")
    rows = connection.execute(
        f"SELECT e.event_id,e.event_type,e.subject_key,e.points,e.rule_version,e.created_at,o.attempts "
        f"FROM {GROWTH_SYNC_TABLE} o JOIN account_experience_events e ON e.event_id=o.event_id "
        "WHERE o.user_id=? AND o.status='pending' "
        "AND (o.next_attempt_at IS NULL OR o.next_attempt_at<=?) "
        "ORDER BY e.created_at,e.event_id LIMIT ?",
        (user_id, stamp, int(limit))).fetchall()
    sent = 0
    invalid_streak = 0
    for row in rows:
        rule_version = int(row["rule_version"])
        if rule_version != CENTER_SUPPORTED_RULE_VERSION or row["event_type"] not in CENTER_SUPPORTED_EVENTS:
            # 中心尚未支持该规则版本或事件类型：先留在本地，等中心升级后 replay。
            connection.execute(
                f"UPDATE {GROWTH_SYNC_TABLE} SET status='held',last_error=? WHERE event_id=?",
                (f"中心暂不支持规则v{rule_version}/{row['event_type']}"[:500], row["event_id"]))
            connection.commit()
            continue
        try:
            occurred = datetime.fromisoformat(str(row["created_at"]))
            if occurred.tzinfo is None:
                occurred = occurred.replace(tzinfo=BUSINESS_TIMEZONE)
            points = min(int(row["points"]),
                         CENTER_EVENT_MAX_POINTS.get(row["event_type"], int(row["points"])))
            center_auth.record_growth_event(base_url, token, {
                "eventId": row["event_id"], "sourceProduct": "navigator",
                "eventType": row["event_type"], "subjectKey": row["subject_key"],
                "points": points, "ruleVersion": rule_version,
                "occurredAt": occurred.isoformat(timespec="seconds"),
            })
            connection.execute(
                f"UPDATE {GROWTH_SYNC_TABLE} SET status='sent',attempts=attempts+1,last_error=NULL,sent_at=?,next_attempt_at=NULL WHERE event_id=?",
                (stamp, row["event_id"]))
            connection.commit()
            sent += 1
        except center_auth.CenterAuthInvalid as error:
            # 中心明确判定单条事件无效时不再无限重试，避免每次打开账号页都重打整批旧事件。
            connection.execute(
                f"UPDATE {GROWTH_SYNC_TABLE} SET status='invalid',attempts=attempts+1,last_error=? WHERE event_id=?",
                (str(error)[:500], row["event_id"]))
            connection.commit()
            invalid_streak += 1
            if invalid_streak >= CENTER_SYNC_INVALID_STREAK_LIMIT:
                break
        except center_auth.CenterAuthError as error:
            attempts = int(row["attempts"] or 0) + 1
            if attempts >= CENTER_SYNC_MAX_ATTEMPTS:
                connection.execute(
                    f"UPDATE {GROWTH_SYNC_TABLE} SET status='invalid',attempts=?,last_error=? WHERE event_id=?",
                    (attempts, f"重试 {attempts} 次仍失败：{error}"[:500], row["event_id"]))
            else:
                delay = min(CENTER_SYNC_BACKOFF_MAX_SECONDS,
                            CENTER_SYNC_BACKOFF_BASE_SECONDS * (2 ** min(attempts - 1, 10)))
                retry_at = (current + timedelta(seconds=delay)).isoformat(timespec="seconds")
                connection.execute(
                    f"UPDATE {GROWTH_SYNC_TABLE} SET attempts=?,last_error=?,next_attempt_at=? WHERE event_id=?",
                    (attempts, str(error)[:500], retry_at, row["event_id"]))
            connection.commit()
            break
        else:
            invalid_streak = 0
    return sent


def read(connect, session, query, today=_today):
    limit, offset = pagination(query)
    connection = connect()
    try:
        return ok(_read(connection, session["user_id"], today(), limit, offset))
    finally:
        connection.close()


def read_user(connection, user_id, query, today=_today):
    limit, offset = pagination(query)
    return ok(_read(connection, str(user_id or ""), today(), limit, offset))


def award_search(connect, session, body, today=_today):
    if body:
        raise ValueError("growth award accepts no client fields")
    day = today()
    connection = connect()
    try:
        user_id = session["user_id"]
        current_stamp = datetime.now(BUSINESS_TIMEZONE).isoformat(timespec="seconds")
        business_stamp = day + current_stamp[10:]
        _lock_user(connection, user_id)
        search_count = int(connection.execute(
            "SELECT COUNT(*) FROM account_experience_events WHERE user_id=? AND event_type IN (?,?) "
            "AND created_at LIKE ?",
            (user_id, GROWTH_LEGACY_SEARCH_EVENT, GROWTH_SEARCH_EVENT, day + "%")).fetchone()[0])
        award = {"awarded": False, "points": 0}
        if search_count < GROWTH_SEARCH_DAILY_LIMIT or _admin_debug_unlimited(connection, user_id):
            award = _record(connection, user_id, GROWTH_SEARCH_EVENT,
                            f"{day}:{search_count + 1}", GROWTH_SEARCH_POINTS,
                            business_stamp, None)
        connection.commit()
        result = _read(connection, user_id, day, GROWTH_HISTORY_SIZE, 0)
        result["awarded"] = award["awarded"]
        result["awarded_points"] = award["points"]
        result["growth_award"] = award_feedback(
            result["summary"], award["points"], result["today_xp"],
            None)
        return ok(result)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
