import hashlib
import json
import sqlite3
import time
import uuid
from datetime import datetime
from pathlib import Path
from contextlib import contextmanager, nullcontext
from freight_flow.core.contracts import (
    CONCURRENCY, LEASE_SECONDS, MAX_ATTEMPTS, RETRY_SECONDS, LIST_LIMIT, TRACE_RUNS_PER_GROUP,
)
from freight_flow.core.contracts import (INFRA_RECOVERY_SECONDS, INFRA_RECOVERY_MAX_SECONDS,
                                         MAX_INFRA_RECOVERIES, MAX_FANOUT_RECOVERIES,
                                         FANOUT_RECOVERY_GUIDANCE, RECOVERY_BACKOFF_MAX_POWER)
from freight_flow.core.contracts import QUALITY_ALERT_WINDOW_SECONDS, QUALITY_ALERT_LIMIT
from freight_flow.core.contracts import PARTIAL_REVIEW, PARTIAL_REVIEW_COMPLETE
from freight_flow.core.contracts import EXACT_DUPLICATE_WINDOW_SECONDS


QUALITY_FIELD_PRIORITY = (
    ('port', 400, '起运/目的港'),
    ('validity', 300, '有效期'),
    ('price', 200, '运价'),
    ('carrier', 100, '船司'),
)
QUALITY_FIELD_PATTERNS = {
    'port': ('起运港', '目的港', '港口', '港群', 'port', 'pod', 'pol'),
    'validity': ('有效期', '船期', '日期', 'etd', 'valid'),
    'price': ('海运费', '价格', 'price', '金额', '币种'),
    'carrier': ('船司', '承运人', 'carrier'),
}
QUALITY_OMISSION_PATTERNS = ('缺', '漏', '未覆盖', 'missing', '遗漏', '少')
QUALITY_TECHNICAL_TYPES = {
    'execution_stall', 'provider_throttled', 'provider_auth_failed',
    'agent_timeout', 'schema_contract_error', 'technical_failure',
}
QUALITY_ISSUE_STATUSES = ('FAILED', 'NEEDS_REVIEW', 'HELD', 'PARTIAL_REVIEW')
ISSUE_WORKFLOW_STATUSES = ('OPEN', 'CLAIMED', 'PLANNED', 'DIAGNOSED',
                           'REPLAYING', 'ESCALATED', 'CLOSED')
SQL_BATCH_SIZE = 900


def chunked(values, size=SQL_BATCH_SIZE):
    values = list(values)
    for start in range(0, len(values), int(size)):
        yield values[start:start + int(size)]


def quality_impact(stage, alert_type, reason):
    text = str(reason or '').lower()
    field_text = text.replace('报价格', '报价')
    if alert_type in QUALITY_TECHNICAL_TYPES:
        return {'field': 'pipeline', 'label': '执行链', 'kind': 'execution',
                'rank': 500, 'severity': 'critical'}
    if any(phrase in field_text for phrase in ('未提取任何条目', '没有任何报价格', '没有形成任何产品')):
        return {'field': 'product', 'label': '整条报价', 'kind': 'omission',
                'rank': 450, 'severity': 'critical'}
    field = next((key for key, _, _ in QUALITY_FIELD_PRIORITY
                  if any(pattern.lower() in field_text for pattern in QUALITY_FIELD_PATTERNS[key])), '')
    if not field:
        return {'field': 'unknown', 'label': '未分类', 'kind': 'error',
                'rank': 0, 'severity': ('critical' if alert_type == 'recognition_omission'
                                         else 'warning' if alert_type == 'manual_review' else 'high')}
    _, base_rank, label = next(item for item in QUALITY_FIELD_PRIORITY if item[0] == field)
    omission = any(pattern in text for pattern in QUALITY_OMISSION_PATTERNS)
    rank = base_rank + (50 if omission else 0)
    if rank >= 450:
        severity = 'critical'
    elif rank >= 350:
        severity = 'high'
    elif rank >= 250:
        severity = 'medium'
    else:
        severity = 'low'
    return {'field': field, 'label': label, 'kind': 'omission' if omission else 'error',
            'rank': rank, 'severity': severity}


def review_signature(tasks, children=()):
    task_state = sorted((t.get("stage"), t.get("status"), t.get("error") or "") for t in tasks)
    child_state = sorted((c.get("id"), c.get("task_statuses") or "", c.get("current_stage") or "",
                          c.get("stopped_stage") or "", c.get("error_state") or "") for c in children)
    payload = json.dumps([task_state, child_state], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class Store:
    def __init__(self, path, readonly=False, claim_limit=CONCURRENCY):
        self.path = str(path)
        self.readonly = readonly
        self.claim_limit = max(1, int(claim_limit))
        self._quality_diagnostic_cache = {}
        if readonly:
            return  # Monitor reader must not create/migrate/modify the control database.
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
            CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, trigger_key TEXT UNIQUE NOT NULL,
              lane TEXT NOT NULL, mode TEXT NOT NULL, created REAL NOT NULL, input TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, run_id TEXT NOT NULL, stage TEXT NOT NULL,
              position INTEGER NOT NULL, status TEXT NOT NULL, attempt INTEGER NOT NULL DEFAULT 0,
              generation INTEGER NOT NULL DEFAULT 0, owner TEXT, lease_until REAL, available REAL NOT NULL DEFAULT 0,
              result TEXT, error TEXT NOT NULL DEFAULT '', UNIQUE(run_id,stage));
            CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, run_id TEXT, at REAL, stage TEXT, message TEXT);
            CREATE INDEX IF NOT EXISTS task_queue ON tasks(status,available);
            CREATE INDEX IF NOT EXISTS task_run_status_position ON tasks(run_id,status,position);
            CREATE INDEX IF NOT EXISTS event_run_stage ON events(run_id,stage,at);
            CREATE INDEX IF NOT EXISTS run_mode_created ON runs(mode, created);
            CREATE INDEX IF NOT EXISTS run_lane_created ON runs(lane, created);
            CREATE TABLE IF NOT EXISTS repairs(run_id TEXT PRIMARY KEY, at REAL NOT NULL, reason TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS dependencies(parent TEXT NOT NULL, child TEXT NOT NULL,
              PRIMARY KEY(parent,child));
            CREATE TABLE IF NOT EXISTS run_guidance(run_id TEXT PRIMARY KEY, instruction TEXT NOT NULL,
              updated_at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS run_noise(run_id TEXT PRIMARY KEY, reason TEXT NOT NULL,
              at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS run_reviews(run_id TEXT PRIMARY KEY, signature TEXT NOT NULL,
              note TEXT NOT NULL, reviewed_by TEXT NOT NULL, reviewed_at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS trigger_aliases(key TEXT PRIMARY KEY, run_id TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS quality_issues(
              id TEXT PRIMARY KEY, dedupe_key TEXT UNIQUE NOT NULL,
              run_id TEXT NOT NULL, task_id TEXT, stage TEXT, task_stage TEXT,
              type TEXT, severity TEXT, category TEXT, status TEXT NOT NULL DEFAULT 'OPEN',
              reason TEXT, message_id TEXT, group_name TEXT, trigger_key TEXT,
              evidence TEXT, packet_path TEXT, resolution TEXT,
              attempts INTEGER NOT NULL DEFAULT 0, owner TEXT, lease_until REAL,
              created REAL NOT NULL, updated REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS quality_issue_status ON quality_issues(status, severity, created);
            CREATE TABLE IF NOT EXISTS issue_events(
              seq INTEGER PRIMARY KEY AUTOINCREMENT, issue_id TEXT NOT NULL,
              at REAL NOT NULL, actor TEXT, action TEXT, detail TEXT);
            """)
            columns = {r['name'] for r in db.execute('PRAGMA table_info(tasks)')}
            for name, definition in [('failure_kind', "TEXT NOT NULL DEFAULT ''"), ('recoveries', 'INTEGER NOT NULL DEFAULT 0')]:
                if name not in columns:
                    db.execute('ALTER TABLE tasks ADD COLUMN ' + name + ' ' + definition)
            run_columns = {r['name'] for r in db.execute('PRAGMA table_info(runs)')}
            if 'priority' not in run_columns:
                db.execute('ALTER TABLE runs ADD COLUMN priority INTEGER NOT NULL DEFAULT 0')

    @contextmanager
    def connect(self):
        target = Path(self.path).resolve().as_uri() + "?mode=ro" if self.readonly else self.path
        db = sqlite3.connect(target, timeout=LEASE_SECONDS, uri=self.readonly)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def event(self, db, run, stage, message, now):
        db.execute("INSERT INTO events(run_id,at,stage,message) VALUES(?,?,?,?)", (run, now, stage, message))

    @staticmethod
    def _run_state(tasks, children):
        closed = ('SUCCEEDED', 'SKIPPED', PARTIAL_REVIEW)
        if all(t['status'] == 'COALESCED' for t in tasks):
            state = "COALESCED"
        elif any(t['status'] in ('HELD', 'NEEDS_REVIEW') for t in tasks):
            state = "NEEDS_REVIEW"
        elif any(t['status'] == 'FAILED' for t in tasks):
            state = "FAILED"
        elif any(t['status'] == 'BLOCKED' for t in tasks):
            state = "BLOCKED"
        elif any(t['status'] == 'RUNNING' for t in tasks):
            state = "RUNNING"
        elif any(t['status'] == 'RETRY_WAIT' for t in tasks):
            state = "RETRY_WAIT"
        elif any(t['status'] == PARTIAL_REVIEW for t in tasks) and all(t['status'] in closed for t in tasks):
            state = PARTIAL_REVIEW_COMPLETE
        elif all(t['status'] in closed for t in tasks):
            state = "DONE"
        else:
            state = "QUEUED"
        if state == 'QUEUED' and any(c['failed'] for c in children):
            state = 'BLOCKED'
        elif state == 'QUEUED' and any(c['needs_review'] for c in children):
            state = 'NEEDS_REVIEW'
        elif state == 'QUEUED' and any(c['waiting'] for c in children):
            state = 'WAITING_CHILDREN'
        return state

    def enqueue(self, key, lane, source, stages, run_id=None, mode="replay", priority=0):
        now = time.time()
        priority = max(0, int(priority))
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT id FROM runs WHERE trigger_key=?", (key,)).fetchone()
            if existing:
                db.execute("UPDATE runs SET priority=MAX(priority,?) WHERE id=?", (priority, existing["id"]))
                return existing["id"]
            alias = db.execute('SELECT run_id FROM trigger_aliases WHERE key=?', (key,)).fetchone()
            if alias:
                db.execute("UPDATE runs SET priority=MAX(priority,?) WHERE id=?", (priority, alias['run_id']))
                return alias['run_id']
            if mode == 'production-batch' and lane.startswith('group:'):
                self._coalesce(db, now)
                pending = db.execute("""SELECT r.id FROM runs r WHERE r.lane=? AND r.mode='production-batch'
                    AND NOT EXISTS(SELECT 1 FROM tasks t WHERE t.run_id=r.id AND (t.status!='QUEUED' OR t.attempt!=0 OR t.result IS NOT NULL))
                    AND NOT EXISTS(SELECT 1 FROM dependencies d WHERE d.parent=r.id) ORDER BY r.rowid LIMIT 1""", (lane,)).fetchone()
                if pending:
                    db.execute('INSERT INTO trigger_aliases VALUES(?,?)', (key, pending['id']))
                    db.execute("UPDATE runs SET priority=MAX(priority,?) WHERE id=?", (priority, pending['id']))
                    self.event(db, pending['id'], 'COALESCE', '重复群触发已合并，保留一次后续检查' + ('并置顶' if priority else ''), now)
                    return pending['id']
            run_id = run_id or uuid.uuid4().hex
            db.execute("INSERT INTO runs(id,trigger_key,lane,mode,created,input,priority) VALUES(?,?,?,?,?,?,?)",
                       (run_id, key, lane, mode, now, json.dumps(source, ensure_ascii=False), priority))
            for position, stage in enumerate(stages):
                db.execute("INSERT INTO tasks(id,run_id,stage,position,status) VALUES(?,?,?,?,?)",
                           (uuid.uuid4().hex, run_id, stage, position, "QUEUED"))
            self.event(db, run_id, "QUEUE", "触发已持久化，等待 worker", now)
            return run_id

    def exact_duplicate_source(self, source, window_seconds=EXACT_DUPLICATE_WINDOW_SECONDS):
        """Find a recent same-sender, same-text, same-resource message from another group."""
        group = source.get('group') or {}
        sender_id = str(source.get('sender_id') or '').strip()
        text = str(source.get('text') or '').strip()
        resources = tuple(sorted(set(source.get('media_ids') or [])
                                 | set(source.get('file_ids') or [])))
        if not sender_id or not text or not resources:
            return None
        try:
            current_at = datetime.fromisoformat(str(source.get('message_time') or ''))
        except ValueError:
            return None
        with self.connect() as db:
            rows = db.execute("""SELECT r.id,r.input FROM runs r
                WHERE r.mode='production-message'
                AND NOT EXISTS(SELECT 1 FROM run_noise n WHERE n.run_id=r.id)
                ORDER BY r.created DESC LIMIT 1000""").fetchall()
        for row in rows:
            try:
                previous = json.loads(row['input'])
                previous_group = previous.get('group') or {}
                previous_resources = tuple(sorted(set(previous.get('media_ids') or [])
                                                  | set(previous.get('file_ids') or [])))
                previous_at = datetime.fromisoformat(str(previous.get('message_time') or ''))
            except (TypeError, ValueError, json.JSONDecodeError):
                continue
            if (previous.get('message_id') == source.get('message_id')
                    or previous_group.get('cid') == group.get('cid')
                    or str(previous.get('sender_id') or '').strip() != sender_id
                    or str(previous.get('text') or '').strip() != text
                    or previous_resources != resources):
                continue
            if abs((current_at - previous_at).total_seconds()) > int(window_seconds):
                continue
            return {'run_id': row['id'], 'message_id': previous.get('message_id'),
                    'group': previous_group.get('name') or '',
                    'message_time': previous.get('message_time')}
        return None

    def _coalesce(self, db, now):
        """Merge only untouched pulls; never alter evidence, a started run or message tasks."""
        pending = db.execute("""SELECT r.id,r.lane,r.priority FROM runs r WHERE r.mode='production-batch' AND r.lane GLOB 'group:*'
            AND NOT EXISTS(SELECT 1 FROM tasks t WHERE t.run_id=r.id AND (t.status!='QUEUED' OR t.attempt!=0 OR t.result IS NOT NULL))
            AND NOT EXISTS(SELECT 1 FROM dependencies d WHERE d.parent=r.id) ORDER BY r.rowid""").fetchall()
        first = {}
        for row in pending:
            if row['lane'] not in first:
                first[row['lane']] = {'id': row['id'], 'priority': row['priority']}
                continue
            target = first[row['lane']]
            db.execute("UPDATE tasks SET status='COALESCED',error=? WHERE run_id=?", ('触发合并到 ' + target['id'], row['id']))
            if row['priority'] > target['priority']:
                db.execute("UPDATE runs SET priority=? WHERE id=?", (row['priority'], target['id']))
                target['priority'] = row['priority']
            self.event(db, row['id'], 'COALESCE', '未执行的重复检查已合并到 ' + target['id'], now)

    def _recover(self, db, now):
        """Reset infrastructure only; business failures keep their evidence and repair budget."""
        for task in db.execute("""SELECT t.* FROM tasks t JOIN runs r ON r.id=t.run_id
            WHERE t.status='FAILED' AND t.failure_kind='infrastructure' AND t.recoveries>=?
            AND r.mode IN ('production-batch','production-message')""",
            (MAX_INFRA_RECOVERIES,)).fetchall():
            db.execute("UPDATE tasks SET failure_kind='terminal',available=0 WHERE id=?", (task['id'],))
            self.event(db, task['run_id'], task['stage'],
                       '自动恢复次数已耗尽，转人工技术失败；下游保持阻塞', now)
        for task in db.execute("""SELECT t.* FROM tasks t JOIN runs r ON r.id=t.run_id
            WHERE t.status='FAILED' AND t.failure_kind='infrastructure' AND t.recoveries<?
            AND t.available<=?
            AND r.mode IN ('production-batch','production-message')""",
            (MAX_INFRA_RECOVERIES, now)).fetchall():
            db.execute("UPDATE tasks SET status='QUEUED',attempt=0,recoveries=recoveries+1,"
                       "owner=NULL,lease_until=NULL,error='' WHERE id=?", (task['id'],))
            db.execute("UPDATE tasks SET status='QUEUED',error='' WHERE run_id=? AND position>? "
                       "AND status IN ('BLOCKED','SKIPPED')",
                       (task['run_id'], task['position']))
            # A parent held for this message must reconcile again after recovery.
            db.execute("UPDATE tasks SET status='QUEUED',error='' WHERE status='HELD' AND run_id IN (SELECT parent FROM dependencies WHERE child=?)", (task['run_id'],))
            self.event(db, task['run_id'], 'RECOVERY', '基础设施冷却后自动恢复，保留成功阶段和原始证据', now)
        for task in db.execute("""SELECT t.* FROM tasks t JOIN runs r ON r.id=t.run_id
            WHERE t.stage='fanout' AND t.status IN ('FAILED','NEEDS_REVIEW')
            AND t.recoveries<? AND r.mode='production-batch'""",
            (MAX_FANOUT_RECOVERIES,)).fetchall():
            db.execute("UPDATE tasks SET status='QUEUED',attempt=0,recoveries=recoveries+1,"
                       "owner=NULL,lease_until=NULL,error='',failure_kind='business',available=? WHERE id=?",
                       (now + RETRY_SECONDS, task['id']))
            db.execute("UPDATE tasks SET status='QUEUED',error='' WHERE run_id=? AND position>? "
                       "AND status='BLOCKED' AND error LIKE '等待前序待核'",
                       (task['run_id'], task['position']))
            db.execute("INSERT INTO run_guidance(run_id,instruction,updated_at) VALUES(?,?,?) "
                       "ON CONFLICT(run_id) DO UPDATE SET instruction=excluded.instruction,updated_at=excluded.updated_at",
                       (task['run_id'], FANOUT_RECOVERY_GUIDANCE, now))
            self.event(db, task['run_id'], 'fanout',
                       'fanout 自动重试 %d/%d；重试后消息交由模型完整复核' %
                       (task['recoveries'] + 1, MAX_FANOUT_RECOVERIES), now)
        for failed in db.execute("""SELECT run_id,position,stage,status FROM tasks
            WHERE status IN ('FAILED','NEEDS_REVIEW')""").fetchall():
            reason = ('前序已转待核，后续阶段不自动推进'
                      if failed['status'] == 'NEEDS_REVIEW' else '前序阶段失败，后续阶段不自动推进')
            db.execute("UPDATE tasks SET status='SKIPPED',error=? WHERE run_id=? AND position>? "
                       "AND status IN ('QUEUED','RETRY_WAIT','BLOCKED')",
                       (reason, failed['run_id'], failed['position']))
        self._coalesce(db, now)
        # Review handoffs are terminal children, not lane blockers. Reconcile and
        # advance the cursor once no child message is still running.
        parents = db.execute("""SELECT DISTINCT d.parent AS id FROM dependencies d
            JOIN tasks child ON child.run_id=d.child
            JOIN runs r ON r.id=d.parent
            WHERE r.mode='production-batch' AND child.status IN ('FAILED','NEEDS_REVIEW')
              AND NOT EXISTS(SELECT 1 FROM tasks t WHERE t.run_id=d.child AND t.status='RUNNING')""").fetchall()
        for parent in parents:
            db.execute("UPDATE tasks SET status='QUEUED',error='' WHERE run_id=? "
                       "AND stage IN ('reconcile','watermark') AND status='HELD'", (parent['id'],))

    def release_stalled(self):
        """Requeue failed, blocked and held work while preserving successful stages."""
        now = time.time()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            rows = db.execute("""SELECT run_id,status,count(*) AS count FROM tasks
                WHERE status IN ('FAILED','BLOCKED','HELD')
                GROUP BY run_id,status""").fetchall()
            changed = db.execute("""UPDATE tasks SET status='QUEUED',attempt=0,result=NULL,
                error='',owner=NULL,lease_until=NULL,available=0,failure_kind='',recoveries=0
                WHERE status IN ('FAILED','BLOCKED','HELD')""").rowcount
            affected = {row['run_id'] for row in rows}
            for run_id in affected:
                self.event(db, run_id, 'RELEASE', '修复失败原因后释放积压任务，保留成功阶段与证据', now)
            return {'requeued_tasks': changed, 'affected_runs': len(affected)}

    def maintain(self):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self._recover(db, time.time())

    def backup(self, destination):
        """SQLite's online backup includes WAL transactions without copying live files."""
        with self.connect() as db:
            target = sqlite3.connect(str(destination))
            try:
                db.backup(target)
            finally:
                target.close()

    def stale_lanes(self, hours=3.0, now=None):
        """群停采检查：工作日调度窗口内，超过 N 小时没有新批次的群。"""
        now = time.time() if now is None else float(now)
        local = datetime.fromtimestamp(now).astimezone()
        if local.weekday() >= 5 or not (9 <= local.hour < 19):
            return []
        cutoff = now - max(1.0, float(hours)) * 3600
        with self.connect() as db:
            rows = db.execute(
                "SELECT lane, MAX(created) AS last FROM runs WHERE lane LIKE 'group:%' GROUP BY lane").fetchall()
        stale = []
        for row in rows:
            last = float(row["last"] or 0)
            if last and last >= cutoff:
                continue
            stale.append({"lane": row["lane"].split(":", 1)[1],
                          "last_run_at": last,
                          "hours": round((now - last) / 3600, 1) if last else None})
        return sorted(stale, key=lambda item: item["hours"] or 0, reverse=True)

    def claim(self, owner, now=None, run_id=None):
        now = time.time() if now is None else now
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._recover(db, now)
            expired = db.execute("SELECT * FROM tasks WHERE status='RUNNING' AND lease_until<=?", (now,)).fetchall()
            for t in expired:
                status = "FAILED" if t["attempt"] >= MAX_ATTEMPTS else "RETRY_WAIT"
                db.execute("UPDATE tasks SET status=?,owner=NULL,error=?,available=? WHERE id=?",
                           (status, "worker 租约过期；未执行完成，不计 DONE", now + (INFRA_RECOVERY_SECONDS if status == 'FAILED' else 0), t["id"]))
                db.execute("UPDATE tasks SET failure_kind='infrastructure' WHERE id=?", (t['id'],))
                self.event(db, t["run_id"], t["stage"], "租约过期，保留原任务恢复", now)
            if db.execute("SELECT count(*) FROM tasks WHERE status='RUNNING'").fetchone()[0] >= self.claim_limit:
                return None
            row = db.execute("""SELECT t.*,r.input,r.lane FROM tasks t JOIN runs r ON r.id=t.run_id
              WHERE t.status IN ('QUEUED','RETRY_WAIT') AND t.available<=?
              AND (? IS NULL OR t.run_id=?)
              AND NOT EXISTS(SELECT 1 FROM tasks prev WHERE prev.run_id=t.run_id AND prev.position<t.position
                             AND prev.status NOT IN ('SUCCEEDED','SKIPPED','PARTIAL_REVIEW'))
              AND NOT EXISTS(SELECT 1 FROM runs same_lane JOIN tasks active ON active.run_id=same_lane.id
                WHERE same_lane.lane=r.lane AND active.status='RUNNING')
              AND (t.stage!='pull' OR r.mode!='production-batch'
                OR NOT EXISTS(SELECT 1 FROM runs same_group JOIN dependencies d ON d.parent=same_group.id
                  JOIN tasks active ON active.run_id=d.child WHERE same_group.lane=r.lane
                  AND active.status='RUNNING'))
              AND NOT EXISTS(SELECT 1 FROM runs older JOIN tasks ot ON ot.run_id=older.id
                WHERE older.lane=r.lane AND older.rowid<r.rowid AND ot.status NOT IN ('SUCCEEDED','SKIPPED','PARTIAL_REVIEW','COALESCED','HELD','FAILED')
                  AND NOT (older.mode='production-batch' AND r.mode='production-batch'
                    AND (EXISTS(SELECT 1 FROM tasks failed WHERE failed.run_id=older.id AND failed.status='FAILED')
                      OR (t.stage='pull' AND EXISTS(SELECT 1 FROM tasks retry WHERE retry.run_id=older.id AND retry.stage='fanout'
                        AND retry.status IN ('QUEUED','RETRY_WAIT','NEEDS_REVIEW') AND retry.recoveries>0)))
                    AND NOT EXISTS(SELECT 1 FROM tasks active WHERE active.run_id=older.id AND active.status='RUNNING')
                    AND NOT EXISTS(SELECT 1 FROM dependencies d JOIN tasks active ON active.run_id=d.child WHERE d.parent=older.id AND active.status='RUNNING')
                    AND NOT EXISTS(SELECT 1 FROM dependencies d WHERE d.parent=older.id
                        AND NOT EXISTS(SELECT 1 FROM tasks failed WHERE failed.run_id=d.child AND failed.status='FAILED')
                        AND EXISTS(SELECT 1 FROM tasks unfinished WHERE unfinished.run_id=d.child AND unfinished.status NOT IN ('SUCCEEDED','SKIPPED','PARTIAL_REVIEW')))))
              AND NOT EXISTS(SELECT 1 FROM dependencies d JOIN tasks child ON child.run_id=d.child
                WHERE d.parent=r.id AND t.stage='reconcile' AND child.status NOT IN ('SUCCEEDED','SKIPPED','PARTIAL_REVIEW','FAILED'))
              ORDER BY r.priority DESC,r.rowid,t.position LIMIT 1""", (now, run_id, run_id)).fetchone()
            if not row:
                return None
            db.execute("UPDATE tasks SET status='RUNNING',attempt=attempt+1,generation=generation+1,owner=?,lease_until=? WHERE id=?",
                       (owner, now + LEASE_SECONDS, row["id"]))
            self.event(db, row["run_id"], row["stage"], "worker 开始执行", now)
            return dict(db.execute("SELECT t.*,r.input,r.lane,r.mode, EXISTS(SELECT 1 FROM repairs WHERE run_id=r.id) AS repair_used,(SELECT reason FROM repairs WHERE run_id=r.id) AS repair_reason,COALESCE((SELECT instruction FROM run_guidance WHERE run_id=r.id),'') AS guidance FROM tasks t JOIN runs r ON r.id=t.run_id WHERE t.id=?", (row["id"],)).fetchone())

    def guidance(self, run_id):
        with self.connect() as db:
            row = db.execute('SELECT instruction FROM run_guidance WHERE run_id=?', (run_id,)).fetchone()
            return row['instruction'] if row else ''

    def guide(self, run_id, instruction):
        text = str(instruction or '').strip()
        if not text:
            return
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute("INSERT INTO run_guidance(run_id,instruction,updated_at) VALUES(?,?,?) "
                       "ON CONFLICT(run_id) DO UPDATE SET instruction=excluded.instruction,updated_at=excluded.updated_at",
                       (run_id, text[:2000], time.time()))

    def pulse(self, task):
        now = time.time()
        with self.connect() as db:
            return db.execute("UPDATE tasks SET lease_until=? WHERE id=? AND generation=? AND owner=? AND status='RUNNING' AND lease_until>?",
                              (now + LEASE_SECONDS, task["id"], task["generation"], task["owner"], now)).rowcount == 1

    def active(self, task):
        with self.connect() as db:
            return db.execute("SELECT 1 FROM tasks WHERE id=? AND generation=? AND owner=? AND status='RUNNING' AND lease_until>?",
                              (task['id'], task['generation'], task['owner'], time.time())).fetchone() is not None

    def finish(self, task, result=None, error=None, retryable=True, terminal_status=None):
        now = time.time()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM tasks WHERE id=? AND generation=? AND owner=? AND status='RUNNING' AND lease_until>?",
                             (task["id"], task["generation"], task["owner"], now)).fetchone()
            if not row:
                raise ValueError("拒绝过期或其他代次的 worker 结果")
            status = "SUCCEEDED" if error is None else terminal_status if terminal_status else "RETRY_WAIT" if retryable and row["attempt"] < MAX_ATTEMPTS else "FAILED"
            delay = RETRY_SECONDS
            if status == 'FAILED' and retryable:
                delay = min(INFRA_RECOVERY_MAX_SECONDS, INFRA_RECOVERY_SECONDS * (2 ** min(row['recoveries'], RECOVERY_BACKOFF_MAX_POWER)))
            db.execute("UPDATE tasks SET status=?,result=?,error=?,owner=NULL,lease_until=NULL,available=? WHERE id=?",
                       (status, json.dumps(result, ensure_ascii=False) if result is not None else None,
                        error or "", now + delay if error else now, task["id"]))
            db.execute('UPDATE tasks SET failure_kind=? WHERE id=?', ('infrastructure' if error and retryable else 'business' if error else '', task['id']))
            if status in ('FAILED', 'NEEDS_REVIEW'):
                reason = ('前序已转待核，后续阶段不自动推进'
                          if status == 'NEEDS_REVIEW' else '前序阶段失败，后续阶段不自动推进')
                db.execute("UPDATE tasks SET status='SKIPPED',error=? WHERE run_id=? AND position>? "
                           "AND status IN ('QUEUED','RETRY_WAIT','BLOCKED')",
                           (reason, task['run_id'], task['position']))
                db.execute("UPDATE tasks SET status='QUEUED',error='' WHERE status='HELD' "
                           "AND run_id IN (SELECT parent FROM dependencies WHERE child=?)",
                           (task['run_id'],))
            source = json.loads(task["input"])
            if error is None and task["stage"] == "classify" and result.get("decision") in ("noise", "followup"):
                if result["decision"] == "followup":
                    reason = '引用跟进只关联被引用报价，不重复生成产品'
                elif not source.get("image_path") and not source.get('media_ids'):
                    reason = '已确认噪声，有逐条分类依据'
                else:
                    reason = ''
                if reason:
                    db.execute("UPDATE tasks SET status='SKIPPED',error=? WHERE run_id=? AND status='QUEUED'",
                               (reason, task["run_id"]))
            self.event(db, task["run_id"], task["stage"], status + (": " + error if error else ""), now)

    def finish_partial(self, task, result, error):
        """Close a blocked source after its partial delivery is visibly acknowledged."""
        if not isinstance(result, dict) or result.get('status') != PARTIAL_REVIEW_COMPLETE or not result.get('ok'):
            raise ValueError('部分交付回执不完整')
        now = time.time()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute("SELECT * FROM tasks WHERE id=? AND generation=? AND owner=? AND status='RUNNING' AND lease_until>?",
                             (task['id'], task['generation'], task['owner'], now)).fetchone()
            if not row:
                raise ValueError('拒绝过期的部分交付结果')
            failure_kind = str(result.get('failure_kind') or 'business')
            db.execute("UPDATE tasks SET status=?,result=?,error=?,owner=NULL,lease_until=NULL,available=?,failure_kind=? WHERE id=?",
                       (PARTIAL_REVIEW, json.dumps(result, ensure_ascii=False), str(error or ''), now,
                        failure_kind, task['id']))
            skipped = db.execute("UPDATE tasks SET status='SKIPPED',error='部分解析已送待核并读回，未闭合阶段停止自动推进' "
                                 "WHERE run_id=? AND position>? AND status IN ('QUEUED','RETRY_WAIT','BLOCKED')",
                                 (task['run_id'], task['position'])).rowcount
            released = db.execute("UPDATE tasks SET status='QUEUED',error='' WHERE status='HELD' "
                                  "AND run_id IN (SELECT parent FROM dependencies WHERE child=?)",
                                  (task['run_id'],)).rowcount
            self.event(db, task['run_id'], task['stage'], PARTIAL_REVIEW_COMPLETE + ': ' + str(error or ''), now)
            return {'status': PARTIAL_REVIEW_COMPLETE, 'skipped_downstream': skipped,
                    'released_parents': released}

    def detail(self, run_id, include_events=True, db=None):
        connection = self.connect() if db is None else nullcontext(db)
        with connection as db:
            r = db.execute("SELECT id,trigger_key,lane,mode,created,input FROM runs WHERE id=?", (run_id,)).fetchone()
            if not r:
                raise ValueError("轮次不存在")
            tasks = [dict(t) for t in db.execute("SELECT * FROM tasks WHERE run_id=? ORDER BY position", (run_id,))]
            children = [dict(c) for c in db.execute("""
                SELECT r.id,r.lane,r.created,
                    COALESCE(json_extract(r.input,'$.message_id'),'') AS message_id,
                    COALESCE(json_extract(r.input,'$.message_time'),'') AS message_time,
                    COALESCE(json_extract(r.input,'$.text'),'') AS message_text,
                    EXISTS(SELECT 1 FROM tasks t WHERE t.run_id=r.id AND t.status='FAILED') AS failed,
                    EXISTS(SELECT 1 FROM tasks t WHERE t.run_id=r.id AND t.status='NEEDS_REVIEW') AS needs_review,
                    EXISTS(SELECT 1 FROM tasks t WHERE t.run_id=r.id AND t.status='PARTIAL_REVIEW') AS partial_review,
                    EXISTS(SELECT 1 FROM tasks t WHERE t.run_id=r.id AND t.status='RUNNING') AS running,
                    EXISTS(SELECT 1 FROM tasks t WHERE t.run_id=r.id AND t.status IN ('QUEUED','RETRY_WAIT','WAITING','WAITING_CHILDREN','RUNNING')) AS waiting,
                    COALESCE((SELECT GROUP_CONCAT(status) FROM tasks WHERE run_id=r.id),'') AS task_statuses,
                    COALESCE((SELECT GROUP_CONCAT(error,'||') FROM tasks WHERE run_id=r.id AND error!=''),'') AS error_state,
                    COALESCE((SELECT stage FROM tasks WHERE run_id=r.id AND status='RUNNING' ORDER BY position LIMIT 1),'') AS current_stage,
                    COALESCE((SELECT stage FROM tasks WHERE run_id=r.id AND status IN ('FAILED','HELD','NEEDS_REVIEW','BLOCKED') ORDER BY position DESC LIMIT 1),'') AS stopped_stage,
                    COALESCE((SELECT json_extract(result,'$.decision') FROM tasks WHERE run_id=r.id AND stage='classify' ORDER BY position DESC LIMIT 1),'') AS classify_decision,
                    EXISTS(SELECT 1 FROM tasks t WHERE t.run_id=r.id AND t.stage='submit' AND t.status='SUCCEEDED') AS submitted,
                    EXISTS(SELECT 1 FROM tasks t WHERE t.run_id=r.id AND t.stage='readback' AND t.status='SUCCEEDED'
                        AND COALESCE(json_extract(t.result,'$.ok'),1)=1
                        AND COALESCE(json_array_length(json_extract(t.result,'$.covered_ids')),0)>=COALESCE(json_extract(t.result,'$.expected'),0)) AS readback_succeeded,
                    EXISTS(SELECT 1 FROM run_noise n WHERE n.run_id=r.id) AS noise
                FROM dependencies d JOIN runs r ON r.id=d.child
                WHERE d.parent=? ORDER BY r.created,r.id
            """, (run_id,))]
            state = self._run_state(tasks, children)
            data = dict(r)
            source = json.loads(data.pop('input'))
            guidance = db.execute('SELECT instruction FROM run_guidance WHERE run_id=?', (run_id,)).fetchone()
            noise = db.execute('SELECT reason,at FROM run_noise WHERE run_id=?', (run_id,)).fetchone()
            review = db.execute('SELECT signature,note,reviewed_by,reviewed_at FROM run_reviews WHERE run_id=?', (run_id,)).fetchone()
            pull_finished_at = db.execute("""SELECT MAX(at) FROM events WHERE run_id=? AND stage='pull'""",
                                           (run_id,)).fetchone()[0]
            events = ([dict(e) for e in db.execute("SELECT * FROM events WHERE run_id=? ORDER BY seq", (run_id,))]
                      if include_events else [])
            signature = review_signature(tasks, children)
            review_data = dict(review) if review else None
            reviewed = bool(review_data and review_data.get("signature") == signature)
            if review_data:
                review_data["active"] = reviewed
            return {**data, 'source': source, 'message_id': source.get('message_id', ''), 'children': children,
                    "status": state, "tasks": tasks, "pull_finished_at": pull_finished_at,
                    "repair_guidance": guidance['instruction'] if guidance else '',
                    "noise_resolution": dict(noise) if noise else None,
                    "review": review_data, "reviewed": reviewed,
                    "events": events}

    def runs(self):
        with self.connect() as db:
            ids = [r[0] for r in db.execute("SELECT id FROM runs ORDER BY rowid DESC LIMIT ?", (LIST_LIMIT,))]
            return [self.detail(i, db=db) for i in ids]

    def _run_details(self, ids):
        ids = list(dict.fromkeys(ids))
        if not ids:
            return []
        marks = ','.join('?' for _ in ids)
        with self.connect() as db:
            run_rows = [dict(row) for row in db.execute(
                f"SELECT id,trigger_key,lane,mode,created,input FROM runs WHERE id IN ({marks})", ids)]
            task_rows = [dict(row) for row in db.execute(
                f"SELECT * FROM tasks WHERE run_id IN ({marks}) ORDER BY run_id,position", ids)]
            child_rows = [dict(row) for row in db.execute(f"""
                SELECT d.parent AS parent_id,r.id,r.lane,r.created,r.input
                FROM dependencies d JOIN runs r ON r.id=d.child
                WHERE d.parent IN ({marks}) ORDER BY d.parent,r.created,r.id
            """, ids)]
            child_ids = list(dict.fromkeys(row['id'] for row in child_rows))
            child_task_rows = []
            if child_ids:
                child_marks = ','.join('?' for _ in child_ids)
                child_task_rows = [dict(row) for row in db.execute(
                    f"SELECT * FROM tasks WHERE run_id IN ({child_marks}) ORDER BY run_id,position", child_ids)]
            all_ids = ids + child_ids
            all_marks = ','.join('?' for _ in all_ids)
            noise_ids = {row[0] for row in db.execute(
                f"SELECT run_id FROM run_noise WHERE run_id IN ({all_marks})", all_ids)}
            reviews = {row['run_id']: dict(row) for row in db.execute(
                f"SELECT run_id,signature,note,reviewed_by,reviewed_at FROM run_reviews WHERE run_id IN ({marks})", ids)}
            pull_finished = {row['run_id']: row['finished_at'] for row in db.execute(f"""
                SELECT run_id,MAX(at) AS finished_at FROM events
                WHERE stage='pull' AND run_id IN ({marks}) GROUP BY run_id
            """, ids)}

        tasks_by_run = {}
        for task in task_rows:
            tasks_by_run.setdefault(task['run_id'], []).append(task)
        child_tasks_by_run = {}
        for task in child_task_rows:
            child_tasks_by_run.setdefault(task['run_id'], []).append(task)
        children_by_parent = {}
        for row in child_rows:
            source = json.loads(row['input'])
            child_tasks = child_tasks_by_run.get(row['id'], [])
            concatenated_tasks = sorted(child_tasks, key=lambda task: task.get('stage') or '')
            statuses = [str(task.get('status') or '') for task in concatenated_tasks]
            classify = next((task for task in reversed(child_tasks) if task.get('stage') == 'classify'), None)
            classify_result = self._json_result(classify)
            readback = next((task for task in reversed(child_tasks) if task.get('stage') == 'readback'), None)
            readback_result = self._json_result(readback)
            covered = readback_result.get('covered_ids') or []
            readback_ok = bool(readback and readback.get('status') == 'SUCCEEDED'
                               and readback_result.get('ok') is not False
                               and len(covered) >= int(readback_result.get('expected') or 0))
            children_by_parent.setdefault(row['parent_id'], []).append({
                'id': row['id'], 'lane': row['lane'], 'created': row['created'],
                'message_id': source.get('message_id') or '',
                'message_time': source.get('message_time') or '',
                'message_text': source.get('text') or '',
                'failed': any(status == 'FAILED' for status in statuses),
                'needs_review': any(status == 'NEEDS_REVIEW' for status in statuses),
                'partial_review': any(status == PARTIAL_REVIEW for status in statuses),
                'running': any(status == 'RUNNING' for status in statuses),
                'waiting': any(status in ('QUEUED','RETRY_WAIT','WAITING','WAITING_CHILDREN','RUNNING') for status in statuses),
                'task_statuses': ','.join(statuses),
                'error_state': '||'.join(str(task.get('error') or '') for task in concatenated_tasks if task.get('error')),
                'current_stage': next((task.get('stage') for task in child_tasks if task.get('status') == 'RUNNING'), ''),
                'stopped_stage': next((task.get('stage') for task in reversed(child_tasks)
                                       if task.get('status') in ('FAILED','HELD','NEEDS_REVIEW','BLOCKED')), ''),
                'classify_decision': classify_result.get('decision') or '',
                'submitted': any(task.get('stage') == 'submit' and task.get('status') == 'SUCCEEDED' for task in child_tasks),
                'readback_succeeded': readback_ok,
                'noise': row['id'] in noise_ids,
            })

        result = []
        by_id = {row['id']: row for row in run_rows}
        for run_id in ids:
            row = by_id.get(run_id)
            if not row:
                continue
            data = dict(row)
            source = json.loads(data.pop('input'))
            tasks = tasks_by_run.get(run_id, [])
            children = children_by_parent.get(run_id, [])
            review_data = dict(reviews[run_id]) if run_id in reviews else None
            signature = review_signature(tasks, children)
            reviewed = bool(review_data and review_data.get('signature') == signature)
            if review_data:
                review_data['active'] = reviewed
            result.append({**data, 'source': source, 'message_id': source.get('message_id', ''),
                           'children': children, 'status': self._run_state(tasks, children), 'tasks': tasks,
                           'pull_finished_at': pull_finished.get(run_id), 'review': review_data,
                           'reviewed': reviewed, 'events': []})
        return result

    @staticmethod
    def _json_result(task):
        if not task or task.get('result') in (None, ''):
            return {}
        raw = task.get('result')
        try:
            value = json.loads(raw) if isinstance(raw, str) else raw
            return value if isinstance(value, dict) else {}
        except (TypeError, ValueError):
            return {}

    def task_summary(self):
        with self.connect() as db:
            scope_cte = """WITH history_scope(id) AS (
                SELECT id FROM runs WHERE mode='history-batch'
                UNION
                SELECT d.child FROM dependencies d JOIN runs p ON p.id=d.parent
                WHERE p.mode='history-batch'
            )"""
            by_status, historical = {}, {}
            rows = db.execute(scope_cte + """
                SELECT CASE WHEN h.id IS NULL THEN 'live' ELSE 'historical' END AS scope,
                       t.status, count(*) AS count
                FROM tasks t
                JOIN runs r ON r.id=t.run_id
                LEFT JOIN history_scope h ON h.id=r.id
                GROUP BY scope,t.status
            """)
            for row in rows:
                target = historical if row['scope'] == 'historical' else by_status
                target[row['status']] = int(row['count'])
            oldest = db.execute(scope_cte + """
                SELECT MIN(t.available)
                FROM tasks t
                JOIN runs r ON r.id=t.run_id
                LEFT JOIN history_scope h ON h.id=r.id
                WHERE h.id IS NULL AND t.status IN ('QUEUED','RETRY_WAIT')
            """).fetchone()[0]
        return {
            'by_status': by_status,
            'scope': 'live',
            'historical_by_status': historical,
            'active': sum(by_status.get(name, 0) for name in ('QUEUED', 'RETRY_WAIT', 'RUNNING')),
            'failed': by_status.get('FAILED', 0),
            'needs_review': by_status.get('HELD', 0) + by_status.get('NEEDS_REVIEW', 0),
            'partial_review': by_status.get(PARTIAL_REVIEW, 0),
            'oldest_available_at': oldest,
        }

    @staticmethod
    def _issue_dedupe_key(alert):
        raw = "|".join(str(alert.get(key) or "") for key in ("run_id", "stage", "type"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def ingest_quality_alerts(self, alerts):
        """把当前质量告警持久化成工单；同一 run+stage+type 只建一次。"""
        now = time.time()
        created = 0
        with self.connect() as db:
            for alert in alerts or []:
                dedupe = self._issue_dedupe_key(alert)
                issue_id = uuid.uuid4().hex
                cur = db.execute(
                    "INSERT OR IGNORE INTO quality_issues(id,dedupe_key,run_id,task_id,stage,task_stage,"
                    "type,severity,category,status,reason,message_id,group_name,trigger_key,evidence,created,updated) "
                    "VALUES(?,?,?,?,?,?,?,?,?, 'OPEN', ?,?,?,?,?,?,?)",
                    (issue_id, dedupe, alert.get("run_id"), alert.get("task_id"), alert.get("stage"),
                     alert.get("task_stage"), alert.get("type"), alert.get("severity"), alert.get("issue_category"),
                     str(alert.get("reason") or "")[:2000], alert.get("message_id"), alert.get("group_name"),
                     alert.get("trigger_key"), json.dumps(alert, ensure_ascii=False), now, now))
                if cur.rowcount:
                    created += 1
                    db.execute("INSERT INTO issue_events(issue_id,at,actor,action,detail) VALUES(?,?,?,?,?)",
                               (issue_id, now, "system", "open", str(alert.get("reason") or "")[:500]))
        return {"created": created}

    def list_issues(self, status="", limit=100):
        sql = "SELECT * FROM quality_issues"
        args = []
        if status:
            if status not in ISSUE_WORKFLOW_STATUSES:
                raise ValueError('未知工单状态')
            sql += " WHERE status=?"
            args.append(status)
        sql += (" ORDER BY CASE status WHEN 'REPLAYING' THEN 0 WHEN 'CLAIMED' THEN 1 "
                "WHEN 'OPEN' THEN 2 WHEN 'DIAGNOSED' THEN 3 WHEN 'PLANNED' THEN 4 "
                "WHEN 'ESCALATED' THEN 5 ELSE 6 END, "
                "CASE severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END, "
                "created DESC LIMIT ?")
        args.append(int(limit))
        with self.connect() as db:
            return [dict(row) for row in db.execute(sql, args)]

    def issue_counts(self):
        with self.connect() as db:
            rows = db.execute("SELECT status,count(*) AS count FROM quality_issues GROUP BY status")
            counts = {status: 0 for status in ISSUE_WORKFLOW_STATUSES}
            counts.update({row['status']: int(row['count']) for row in rows})
        return counts

    def get_issue(self, issue_id):
        with self.connect() as db:
            row = db.execute("SELECT * FROM quality_issues WHERE id=?", (issue_id,)).fetchone()
            if not row:
                return None
            data = dict(row)
            data["events"] = [dict(e) for e in db.execute(
                "SELECT * FROM issue_events WHERE issue_id=? ORDER BY seq", (issue_id,))]
            return data

    def claim_issue(self, owner, lease_seconds=300, issue_id=None):
        now = time.time()
        diagnosed_cutoff = now - 900  # 诊断完成却未回放的工单，15 分钟后允许重新领取
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if issue_id:
                row = db.execute(
                    "SELECT id FROM quality_issues WHERE id=? AND (status='OPEN' "
                    "OR (status='CLAIMED' AND COALESCE(lease_until,0)<?) "
                    "OR (status='DIAGNOSED' AND COALESCE(updated,0)<?))",
                    (issue_id, now, diagnosed_cutoff)).fetchone()
            else:
                row = db.execute(
                    "SELECT id FROM quality_issues WHERE status='OPEN' "
                    "OR (status='CLAIMED' AND COALESCE(lease_until,0)<?) "
                    "OR (status='DIAGNOSED' AND COALESCE(updated,0)<?) "
                    "ORDER BY CASE severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END, created "
                    "LIMIT 1", (now, diagnosed_cutoff)).fetchone()
            if not row:
                return None
            issue_id = row["id"]
            db.execute("UPDATE quality_issues SET status='CLAIMED',owner=?,lease_until=?,attempts=attempts+1,updated=? WHERE id=?",
                       (owner, now + float(lease_seconds), now, issue_id))
            db.execute("INSERT INTO issue_events(issue_id,at,actor,action,detail) VALUES(?,?,?,?,?)",
                       (issue_id, now, owner, "claim", "lease_seconds=%s" % int(lease_seconds)))
            return self.get_issue(issue_id)

    def update_issue(self, issue_id, status, resolution="", actor="system", detail="", packet_path=None):
        if status not in ISSUE_WORKFLOW_STATUSES:
            raise ValueError('未知工单状态')
        now = time.time()
        with self.connect() as db:
            db.execute("UPDATE quality_issues SET status=?,resolution=?,owner=NULL,lease_until=NULL,updated=?"
                       + (",packet_path=?" if packet_path is not None else "") + " WHERE id=?",
                       ((status, resolution, now, packet_path, issue_id) if packet_path is not None
                        else (status, resolution, now, issue_id)))
            db.execute("INSERT INTO issue_events(issue_id,at,actor,action,detail) VALUES(?,?,?,?,?)",
                       (issue_id, now, actor, status.lower(), detail or resolution))
        return self.get_issue(issue_id)

    def reconcile_replaying_issues(self, alerts=None):
        """Close recovered replays; escalate terminal replays whose alert remains active."""
        active_keys = {self._issue_dedupe_key(alert) for alert in (alerts or [])}
        changed = []
        now = time.time()
        with self.connect() as db:
            rows = db.execute("SELECT * FROM quality_issues WHERE status='REPLAYING'").fetchall()
        for issue in rows:
            try:
                detail = self.detail(issue['run_id'], include_events=False)
                active = detail.get('status') in ('QUEUED', 'RETRY_WAIT', 'RUNNING', 'WAITING_CHILDREN')
            except ValueError:
                active = False
                detail = {'status': 'MISSING'}
            still_failing = issue['dedupe_key'] in active_keys
            if active:
                continue
            if detail.get('status') != 'DONE':
                status = 'ESCALATED'
                resolution = '回放结束但链路状态为 %s，已转人工复核' % detail.get('status')
            elif still_failing:
                status = 'ESCALATED'
                resolution = '回放后同类告警仍存在，已转人工'
            else:
                status = 'CLOSED'
                resolution = '回放后链路完成且同类告警消失'
            with self.connect() as db:
                db.execute("UPDATE quality_issues SET status=?,resolution=?,owner=NULL,lease_until=NULL,updated=? WHERE id=?",
                           (status, resolution, now, issue['id']))
                db.execute("INSERT INTO issue_events(issue_id,at,actor,action,detail) VALUES(?,?,?,?,?)",
                           (issue['id'], now, 'issue-reconciler', status.lower(), resolution))
            changed.append({'issue_id': issue['id'], 'status': status,
                            'run_status': detail.get('status')})
        return {'changed': changed}

    @staticmethod
    def _quality_alert_type(stage, status, failure_kind='', reason=''):
        if status == 'RUNNING':
            return 'execution_stall'
        if status in ('HELD', 'NEEDS_REVIEW'):
            return 'manual_review'
        if '限流' in reason or '429' in reason or 'too many requests' in reason.lower():
            return 'provider_throttled'
        if '超时' in reason or 'timeout' in reason.lower():
            return 'agent_timeout'
        if 'JSON ' in reason or '结构化契约' in reason or 'structured' in reason.lower():
            return 'schema_contract_error'
        if failure_kind in ('technical', 'infrastructure'):
            return 'technical_failure'
        if stage == 'coverage':
            return 'recognition_omission'
        if stage == 'audit':
            return 'audit_rejection'
        if stage in ('classify', 'vision', 'extract', 'inventory'):
            return 'recognition_error'
        if stage == 'normalize':
            return 'normalization_error'
        return 'delivery_integrity'

    def _reviewed_run_ids(self, db, run_ids):
        """Return runs whose latest issue signature still matches an operator review."""
        run_ids = list(dict.fromkeys(str(item) for item in run_ids if item))
        if not run_ids:
            return set()
        parent_by_child = {}
        for part in chunked(run_ids):
            marks = ','.join('?' for _ in part)
            for row in db.execute(f"SELECT parent,child FROM dependencies WHERE child IN ({marks})", part):
                parent_by_child[row['child']] = row['parent']
        candidate_ids = list(dict.fromkeys([*run_ids, *parent_by_child.values()]))
        reviews, tasks_by_run, children_by_parent = {}, {}, {}
        for part in chunked(candidate_ids):
            marks = ','.join('?' for _ in part)
            for row in db.execute(f"SELECT run_id,signature FROM run_reviews WHERE run_id IN ({marks})", part):
                reviews[row['run_id']] = row['signature']
        review_ids = list(reviews)
        for part in chunked(review_ids):
            marks = ','.join('?' for _ in part)
            for row in db.execute(f"""SELECT run_id,stage,status,error FROM tasks
                WHERE run_id IN ({marks}) ORDER BY run_id,position""", part):
                tasks_by_run.setdefault(row['run_id'], []).append(dict(row))
            for row in db.execute(f"""SELECT d.parent AS parent_id,r.id,
                    COALESCE((SELECT GROUP_CONCAT(status) FROM tasks WHERE run_id=r.id),'') AS task_statuses,
                    COALESCE((SELECT stage FROM tasks WHERE run_id=r.id AND status='RUNNING' ORDER BY position LIMIT 1),'') AS current_stage,
                    COALESCE((SELECT stage FROM tasks WHERE run_id=r.id AND status IN ('FAILED','HELD','NEEDS_REVIEW','BLOCKED') ORDER BY position DESC LIMIT 1),'') AS stopped_stage,
                    COALESCE((SELECT GROUP_CONCAT(error,'||') FROM tasks WHERE run_id=r.id AND error!=''),'') AS error_state
                FROM dependencies d JOIN runs r ON r.id=d.child WHERE d.parent IN ({marks})""", part):
                children_by_parent.setdefault(row['parent_id'], []).append(dict(row))
        reviewed = set()
        for run_id, signature in reviews.items():
            children = children_by_parent.get(run_id, [])
            if review_signature(tasks_by_run.get(run_id, []), children) == signature:
                reviewed.add(run_id)
                reviewed.update(child['id'] for child in children)
        return reviewed

    def _technical_diagnostic_hint(self, run_id):
        """Return one safe operational signature from the immutable failure artifact."""
        if run_id in self._quality_diagnostic_cache:
            return self._quality_diagnostic_cache[run_id]
        root = Path(self.path).parent / 'artifacts' / str(run_id)
        if not root.is_dir():
            return ''
        failure_path = next(root.glob('**/failure.json'), None)
        if failure_path is None:
            return ''
        try:
            data = json.loads(failure_path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return ''
        diagnostic = str(data.get('diagnostic') or '')
        lower = diagnostic.lower()
        if '429' in lower or 'too many requests' in lower or 'rate limit' in lower:
            hint = '基础设施：模型通道 HTTP 429 限流'
        elif '401' in lower or '403' in lower or 'unauthorized' in lower or 'forbidden' in lower:
            hint = '基础设施：模型通道认证失败'
        elif 'timed out' in lower or 'timeout' in lower:
            hint = '基础设施：Agent 执行超时'
        elif 'response_format' in lower or 'structured output' in lower:
            hint = '契约：模型不支持或未遵守结构化输出'
        else:
            return ''
        self._quality_diagnostic_cache[run_id] = hint
        return hint

    def quality_state(self, now=None, window_seconds=QUALITY_ALERT_WINDOW_SECONDS,
                      limit=QUALITY_ALERT_LIMIT):
        """Project unresolved recognition/delivery defects and their pipeline nodes."""
        now = time.time() if now is None else float(now)
        cutoff = now - max(60, int(window_seconds))
        scope_cte = """WITH history_scope(id) AS (
            SELECT id FROM runs WHERE mode='history-batch'
            UNION
            SELECT d.child FROM dependencies d JOIN runs p ON p.id=d.parent
            WHERE p.mode='history-batch'
        )"""
        with self.connect() as db:
            backlog_rows = db.execute(scope_cte + """
                SELECT t.run_id,t.stage,t.status,t.result
                FROM tasks t JOIN runs r ON r.id=t.run_id
                LEFT JOIN history_scope h ON h.id=r.id
                WHERE h.id IS NULL AND t.status IN ('FAILED','NEEDS_REVIEW','HELD','PARTIAL_REVIEW')
            """).fetchall()
            recent_rows = db.execute(scope_cte + """
                SELECT t.id AS task_id,t.run_id,t.stage,t.status,t.attempt,t.generation,
                       t.error,t.failure_kind,t.result,r.trigger_key,r.lane,r.mode,r.created,
                       COALESCE(json_extract(r.input,'$.message_id'),'') AS message_id,
                       COALESCE(json_extract(r.input,'$.message_time'),'') AS message_time,
                       COALESCE(json_extract(r.input,'$.group.name'),'') AS group_name
                FROM tasks t JOIN runs r ON r.id=t.run_id
                LEFT JOIN history_scope h ON h.id=r.id
                WHERE h.id IS NULL AND r.created>=?
                  AND (t.status IN ('FAILED','NEEDS_REVIEW','HELD','PARTIAL_REVIEW')
                       OR (t.status='RUNNING' AND t.lease_until>0 AND t.lease_until<?))
                ORDER BY CASE t.status
                           WHEN 'PARTIAL_REVIEW' THEN 0 WHEN 'FAILED' THEN 1
                           WHEN 'NEEDS_REVIEW' THEN 2 WHEN 'HELD' THEN 3 ELSE 4 END,
                         r.created DESC,t.position
            """, (cutoff, now)).fetchall()
            reviewed_run_ids = self._reviewed_run_ids(
                db, {row['run_id'] for row in (*backlog_rows, *recent_rows)})

        def issue_data(row):
            data = dict(row)
            failed_stage = str(data['stage'] or '')
            reason = str(data.get('error') or '')
            if data['status'] == PARTIAL_REVIEW:
                try:
                    result = json.loads(data.get('result') or '{}')
                except (TypeError, ValueError):
                    result = {}
                failed_stage = str(result.get('failed_stage') or failed_stage)
                reason = str(result.get('failure_reason') or reason)
            return data, failed_stage, reason

        backlog_by_stage = {}
        backlog_seen = set()
        reviewed_backlog_seen = set()
        for row in backlog_rows:
            data, stage, _ = issue_data(row)
            issue_key = data['run_id']
            if data['run_id'] in reviewed_run_ids:
                reviewed_backlog_seen.add(issue_key)
                continue
            if issue_key in backlog_seen:
                continue
            backlog_seen.add(issue_key)
            item = backlog_by_stage.setdefault(stage, {'stage': stage, 'count': 0,
                                                       'by_status': {}})
            item['count'] += 1
            status = str(data['status'])
            item['by_status'][status] = item['by_status'].get(status, 0) + 1

        alerts = []
        problem_nodes = {}
        severity_counts = {'critical': 0, 'high': 0, 'medium': 0, 'low': 0, 'warning': 0}
        recent_seen = set()
        reviewed_recent_seen = set()
        technical_count = 0
        business_count = 0
        for row in recent_rows:
            data, failed_stage, reason = issue_data(row)
            issue_key = data['run_id']
            if data['run_id'] in reviewed_run_ids:
                reviewed_recent_seen.add(issue_key)
                continue
            if issue_key in recent_seen:
                continue
            recent_seen.add(issue_key)
            alert_type = self._quality_alert_type(failed_stage, data['status'],
                                                  data.get('failure_kind') or '', reason)
            if alert_type in ('technical_failure', 'agent_timeout', 'schema_contract_error'):
                hint = self._technical_diagnostic_hint(data['run_id'])
                if hint:
                    reason = (reason.rstrip('；; ') + '；' if reason else '') + hint
                    if '429' in hint:
                        alert_type = 'provider_throttled'
                    elif '认证失败' in hint:
                        alert_type = 'provider_auth_failed'
                    elif '超时' in hint:
                        alert_type = 'agent_timeout'
            impact = quality_impact(failed_stage, alert_type, reason)
            severity = impact['severity']
            issue_category = 'technical' if alert_type in QUALITY_TECHNICAL_TYPES else 'business'
            if issue_category == 'technical':
                technical_count += 1
            else:
                business_count += 1
            severity_counts[severity] = severity_counts.get(severity, 0) + 1
            alert = {
                'task_id': data['task_id'], 'run_id': data['run_id'], 'stage': failed_stage,
                'task_stage': data['stage'], 'status': data['status'], 'severity': severity,
                'type': alert_type, 'reason': reason[:800],
                'group_name': data.get('group_name') or '', 'message_id': data.get('message_id') or '',
                'message_time': data.get('message_time') or '', 'created': data.get('created'),
                'attempt': data.get('attempt'), 'generation': data.get('generation'),
                'failure_kind': data.get('failure_kind') or '', 'mode': data.get('mode') or '',
                'trigger_key': data.get('trigger_key') or '',
                'impact_field': impact['field'], 'impact_label': impact['label'],
                'defect_kind': impact['kind'], 'impact_rank': impact['rank'],
                'issue_state': 'active', 'issue_category': issue_category,
            }
            if len(alerts) < int(limit):
                alerts.append(alert)
            node = problem_nodes.setdefault(failed_stage, {
                'stage': failed_stage, 'critical': 0, 'high': 0, 'medium': 0,
                'low': 0, 'warning': 0, 'types': {}, 'latest': 0,
            })
            node[severity] += 1
            node['types'][alert_type] = node['types'].get(alert_type, 0) + 1
            node['latest'] = max(node['latest'], float(data.get('created') or 0))

        ordered_nodes = sorted(problem_nodes.values(), key=lambda item: (-item['critical'],
                                                                        -item['high'],
                                                                        -item['medium'],
                                                                        -item['low'],
                                                                        -item['warning'], item['stage']))
        backlog = sorted(backlog_by_stage.values(), key=lambda item: (-item['count'], item['stage']))
        warning_count = sum(severity_counts[name] for name in ('high', 'medium', 'low', 'warning'))
        return {
            'quality_alerts': alerts,
            'quality_health': {
                'window_seconds': int(window_seconds),
                'critical_count': severity_counts['critical'],
                'high_count': severity_counts['high'],
                'medium_count': severity_counts['medium'],
                'low_count': severity_counts['low'],
                'warning_count': warning_count,
                'severity_counts': severity_counts,
                'recent_total': sum(severity_counts.values()),
                'reviewed_recent_total': len(reviewed_recent_seen),
                'technical_count': technical_count,
                'business_count': business_count,
                'returned_alerts': len(alerts),
                'backlog_total': sum(item['count'] for item in backlog),
                'backlog_reviewed_total': len(reviewed_backlog_seen),
                'backlog_by_stage': backlog,
                'problem_nodes': ordered_nodes,
            },
        }

    def recent_triggers(self, limit=12):
        with self.connect() as db:
            ids = [row[0] for row in db.execute(
                'SELECT id FROM runs ORDER BY created DESC LIMIT ?', (int(limit),))]
        result = []
        for run in self._run_details(ids):
            tasks = run['tasks']
            running = next((task for task in tasks if task['status'] == 'RUNNING'), None)
            group = run['source'].get('group') or {}
            result.append({
                'id': run['id'],
                'trigger_key': run['trigger_key'],
                'lane': run['lane'],
                'mode': run['mode'],
                'created': run['created'],
                'status': run['status'],
                'title': group.get('name') or run['source'].get('message_id') or run['lane'],
                'task_count': len(tasks),
                'completed': sum(task['status'] in ('SUCCEEDED', 'SKIPPED', PARTIAL_REVIEW) for task in tasks),
                'current_stage': running['stage'] if running else '',
                'message_count': len(run.get('children') or []),
            })
        return result

    def running_tasks(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute("""SELECT t.id,t.run_id,t.stage,t.owner,t.attempt,
                t.generation,t.lease_until,r.trigger_key,r.lane,r.mode
                FROM tasks t JOIN runs r ON r.id=t.run_id
                WHERE t.status='RUNNING' ORDER BY t.lease_until""")]

    def trace_roots(self, limit=LIST_LIMIT):
        with self.connect() as db:
            ids = [r[0] for r in db.execute(
                """SELECT r.id FROM runs r WHERE r.mode IN ('production-batch','history-batch') AND (
                       r.id IN (SELECT id FROM runs WHERE mode IN ('production-batch','history-batch')
                                ORDER BY created DESC LIMIT ?)
                       OR r.id IN (
                           SELECT id FROM (
                               SELECT id, ROW_NUMBER() OVER (
                                   PARTITION BY lane ORDER BY created DESC, rowid DESC
                               ) AS position
                               FROM runs WHERE mode IN ('production-batch','history-batch')
                           ) WHERE position <= ?
                       )
                   ) ORDER BY r.created DESC""", (limit, TRACE_RUNS_PER_GROUP))]
        return self._run_details(ids)

    def events_after(self, seq, limit=100):
        with self.connect() as db:
            return [dict(r) for r in db.execute(
                "SELECT seq,run_id,at,stage,message FROM events WHERE seq>? ORDER BY seq LIMIT ?", (seq, limit))]

    def latest_event_seq(self):
        with self.connect() as db:
            row = db.execute("SELECT COALESCE(MAX(seq),0) FROM events").fetchone()
            return int(row[0] or 0)

    def results(self, run_id):
        return {t["stage"]: json.loads(t["result"]) for t in self.detail(run_id)["tasks"] if t["result"] is not None}

    def trigger(self, key):
        with self.connect() as db:
            row = db.execute("SELECT id FROM runs WHERE trigger_key=?", (key,)).fetchone()
            alias = db.execute('SELECT run_id FROM trigger_aliases WHERE key=?', (key,)).fetchone()
            return row['id'] if row else alias['run_id'] if alias else None

    def has_trigger_prefix(self, prefix):
        with self.connect() as db:
            pattern = str(prefix) + ':%'
            return bool(db.execute(
                "SELECT 1 FROM runs WHERE trigger_key LIKE ? "
                "UNION ALL SELECT 1 FROM trigger_aliases WHERE key LIKE ? LIMIT 1",
                (pattern, pattern)).fetchone())

    def depend(self, parent, child):
        with self.connect() as db:
            db.execute('INSERT OR IGNORE INTO dependencies VALUES(?,?)', (parent, child))

    def children(self, parent):
        with self.connect() as db:
            ids = [r[0] for r in db.execute('SELECT child FROM dependencies WHERE parent=?', (parent,))]
            return [self.detail(i, include_events=False, db=db) for i in ids]

    def cancel_history(self, reason):
        """Cancel unstarted historical roots and their dependent children only."""
        reason = str(reason or '用户取消历史回补').strip()[:500]
        now = time.time()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            roots = [r['id'] for r in db.execute("SELECT id FROM runs WHERE mode='history-batch'")]
            if not roots:
                return {'roots': 0, 'runs': 0, 'cancelled_tasks': 0}
            cte = """WITH RECURSIVE tree(id) AS (
                SELECT id FROM runs WHERE mode='history-batch'
                UNION SELECT d.child FROM dependencies d JOIN tree ON d.parent=tree.id
            )"""
            running = db.execute(cte + " SELECT COUNT(*) FROM tasks WHERE run_id IN (SELECT id FROM tree) AND status='RUNNING'").fetchone()[0]
            if running:
                raise ValueError('历史回补仍有 RUNNING 任务，请先暂停 Worker 并等待收尾')
            run_count = db.execute(cte + " SELECT COUNT(*) FROM tree").fetchone()[0]
            pending_statuses = "('QUEUED','RETRY_WAIT','FAILED','BLOCKED','HELD')"
            pending_count = db.execute(cte + " SELECT COUNT(*) FROM tasks WHERE run_id IN (SELECT id FROM tree)"
                                       " AND status IN " + pending_statuses).fetchone()[0]
            changed = db.execute(cte + """ UPDATE tasks SET status='SKIPPED',error=?,owner=NULL,
                lease_until=NULL,available=0 WHERE run_id IN (SELECT id FROM tree)
                AND status IN ('QUEUED','RETRY_WAIT','FAILED','BLOCKED','HELD')""", (reason,)).rowcount
            if changed < 0:
                changed = pending_count
            for run_id in roots:
                self.event(db, run_id, 'CANCEL', reason, now)
            return {'roots': len(roots), 'runs': run_count, 'cancelled_tasks': changed}

    def resume(self, run_id):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute("SELECT 1 FROM tasks WHERE run_id=? AND status='RUNNING'", (run_id,)).fetchone():
                raise ValueError('任务正在运行，不能重置')
            count = db.execute("UPDATE tasks SET status='QUEUED',attempt=0,error='',available=0,"
                               "failure_kind='',recoveries=0 WHERE run_id=? "
                               "AND (status IN ('FAILED','NEEDS_REVIEW','BLOCKED') "
                               "OR (status='SKIPPED' AND error LIKE '前序%'))", (run_id,)).rowcount
            db.execute("UPDATE tasks SET status='QUEUED',error='' WHERE status='HELD' AND run_id IN (SELECT parent FROM dependencies WHERE child=?)", (run_id,))
            self.event(db, run_id, 'RESUME', '修复执行原因后继续未完成阶段，不清除成功产物', time.time())
            return count

    def recheck_inventory(self, run_id):
        """Code/rule fix recovery, not an automatic extra business repair budget."""
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            failed = db.execute("SELECT 1 FROM tasks WHERE run_id=? AND stage='coverage' AND status IN ('FAILED','NEEDS_REVIEW')", (run_id,)).fetchone()
            if not failed:
                raise ValueError('仅适用于覆盖阶段已失败的轮次')
            db.execute("UPDATE tasks SET status='QUEUED',attempt=0,result=NULL,error='',available=0,"
                       "failure_kind='',recoveries=0 WHERE run_id=? AND stage IN ('inventory','coverage')", (run_id,))
            self.event(db, run_id, 'RESUME', '执行规则修复后重核独立盘点，保留来源与解析，修正预算不重置', time.time())

    def recheck_source(self, run_id, instruction=None):
        """Explicit code-fix maintenance only; preserve evidence and consumed repair budget."""
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute("SELECT 1 FROM tasks WHERE run_id=? AND (status='RUNNING' OR (stage IN ('submit','readback') AND status='SUCCEEDED'))", (run_id,)).fetchone():
                raise ValueError('已送审或正在运行的轮次不能重新解析')
            if not db.execute("SELECT 1 FROM tasks WHERE run_id=? AND status IN ('FAILED','NEEDS_REVIEW','PARTIAL_REVIEW') AND stage IN ('coverage','audit','normalize')", (run_id,)).fetchone():
                raise ValueError('仅适用于代码修复后未送审的业务失败轮次')
            if instruction is not None:
                text = str(instruction).strip()
                if len(text) > 2000:
                    raise ValueError('探针指令最多 2000 字')
                db.execute("INSERT INTO run_guidance(run_id,instruction,updated_at) VALUES(?,?,?) ON CONFLICT(run_id) DO UPDATE SET instruction=excluded.instruction,updated_at=excluded.updated_at",
                           (run_id, text, time.time()))
            db.execute("UPDATE tasks SET status='QUEUED',attempt=0,result=NULL,error='',owner=NULL,"
                       "lease_until=NULL,available=0,failure_kind='',recoveries=0 WHERE run_id=? "
                       "AND stage IN ('extract','inventory','coverage','audit','normalize','validate','submit','readback')",
                       (run_id,))
            self.event(db, run_id, 'RESUME', '代码与契约修复后重新解析原始证据；保留修正预算和已下载原图', time.time())

    def replay_issue(self, run_id, stage):
        """Reopen one technical failure only when the source has not already submitted records."""
        stage = str(stage or '').strip()
        if not stage:
            raise ValueError('工单缺少失败阶段')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            target = db.execute("SELECT position,status,result,lease_until FROM tasks WHERE run_id=? AND stage=?",
                                (run_id, stage)).fetchone()
            if not target:
                raise ValueError('失败阶段不存在')
            now = time.time()
            if target['status'] == 'RUNNING' and float(target['lease_until'] or 0) > now:
                raise ValueError('失败阶段正在运行，不能重放')
            if db.execute("SELECT 1 FROM tasks WHERE run_id=? AND stage IN ('submit','readback') "
                          "AND status='SUCCEEDED'", (run_id,)).fetchone():
                raise ValueError('轮次已有送审或读回回执，不能自动重放')
            try:
                result = json.loads(target['result'] or '{}')
            except (TypeError, ValueError):
                result = {}
            if isinstance(result, dict) and (result.get('pending_ids') or result.get('submission')):
                raise ValueError('部分结果已经送审，不能自动重放')
            changed = db.execute("UPDATE tasks SET status='QUEUED',attempt=0,result=NULL,error='',owner=NULL,"
                                 "lease_until=NULL,available=0,failure_kind='',recoveries=0 WHERE id IN "
                                 "(SELECT id FROM tasks WHERE run_id=? AND position>=?)",
                                 (run_id, target['position'])).rowcount
            db.execute("UPDATE tasks SET status='QUEUED',error='' WHERE status='HELD' "
                       "AND run_id IN (SELECT parent FROM dependencies WHERE child=?)", (run_id,))
            self.event(db, run_id, stage, '技术告警安全重放：未发现既有送审回执，重开该阶段及下游', now)
            return changed

    def amend_result(self, run_id, stage, result, instruction=None):
        """Accept a reviewed structured override, then reopen only downstream stages."""
        if stage not in ('classify', 'extract', 'inventory'):
            raise ValueError('只能修改分类、抽取或盘点结果')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            target = db.execute('SELECT position,status FROM tasks WHERE run_id=? AND stage=?', (run_id, stage)).fetchone()
            if not target:
                raise ValueError('目标阶段不存在')
            if target['status'] == 'RUNNING':
                raise ValueError('目标阶段正在运行，不能修改')
            db.execute("UPDATE tasks SET status='SUCCEEDED',result=?,error='',failure_kind='',available=0 WHERE id IN (SELECT id FROM tasks WHERE run_id=? AND stage=?)",
                       (json.dumps(result, ensure_ascii=False), run_id, stage))
            db.execute("UPDATE tasks SET status='QUEUED',attempt=0,generation=generation+1,result=NULL,error='',failure_kind='',owner=NULL,lease_until=NULL,available=0 WHERE run_id=? AND position>?",
                       (run_id, target['position']))
            if instruction is not None:
                text = str(instruction).strip()
                if len(text) > 2000:
                    raise ValueError('探针指令最多 2000 字')
                db.execute("INSERT INTO run_guidance(run_id,instruction,updated_at) VALUES(?,?,?) ON CONFLICT(run_id) DO UPDATE SET instruction=excluded.instruction,updated_at=excluded.updated_at",
                           (run_id, text, time.time()))
            db.execute("UPDATE tasks SET status='QUEUED',error='' WHERE status='HELD' AND run_id IN (SELECT parent FROM dependencies WHERE child=?)", (run_id,))
            self.event(db, run_id, stage, '人工修正结构化结果，重开后续阶段', time.time())
            return {'stage': stage, 'downstream_reopened': True}

    def mark_noise(self, run_id, reason):
        """Soft-skip this source after an operator decision; preserve all evidence."""
        text = str(reason or '').strip()
        if len(text) < 2 or len(text) > 1000:
            raise ValueError('判噪原因需为 2-1000 字')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT id FROM runs WHERE id=?', (run_id,)).fetchone()
            if not row:
                raise ValueError('轮次不存在')
            db.execute("INSERT INTO run_noise(run_id,reason,at) VALUES(?,?,?) ON CONFLICT(run_id) DO UPDATE SET reason=excluded.reason,at=excluded.at",
                       (run_id, text, time.time()))
            changed = db.execute("UPDATE tasks SET status='SKIPPED',error=?,owner=NULL,lease_until=NULL WHERE run_id=? AND status IN ('FAILED','NEEDS_REVIEW','BLOCKED','QUEUED','RETRY_WAIT')",
                                 ('人工判噪: ' + text, run_id)).rowcount
            self.event(db, run_id, 'noise', '人工确认噪声，保留原文与原图: ' + text, time.time())
            return {'skipped_tasks': changed}

    def acknowledge_review(self, run_id, note, reviewed_by='operator'):
        """Acknowledge the exact current issue state without changing task outcomes."""
        text = str(note or '').strip()
        actor = str(reviewed_by or 'operator').strip()[:100]
        if len(text) < 2 or len(text) > 1000:
            raise ValueError('处置说明需为 2-1000 字')
        detail = self.detail(run_id, include_events=False)
        if detail['status'] in ('RUNNING', 'QUEUED', 'RETRY_WAIT', 'WAITING_CHILDREN') or any(
                child.get('waiting') for child in detail.get('children') or []):
            raise ValueError('轮次仍在执行，不能标记已处置')
        issue = detail['status'] in ('FAILED', 'BLOCKED', 'NEEDS_REVIEW', 'HELD', 'PARTIAL_REVIEW_COMPLETE') or any(
            child.get('failed') or child.get('needs_review') or child.get('partial_review')
            for child in detail.get('children') or [])
        if not issue:
            raise ValueError('当前轮次没有需要处置的失败或待核状态')
        signature = review_signature(detail.get('tasks') or [], detail.get('children') or [])
        now = time.time()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute("""INSERT INTO run_reviews(run_id,signature,note,reviewed_by,reviewed_at)
                VALUES(?,?,?,?,?) ON CONFLICT(run_id) DO UPDATE SET signature=excluded.signature,
                note=excluded.note,reviewed_by=excluded.reviewed_by,reviewed_at=excluded.reviewed_at""",
                       (run_id, signature, text, actor, now))
            self.event(db, run_id, 'review', '人工确认已处置: ' + text, now)
        return {'reviewed': True, 'signature': signature, 'reviewed_by': actor, 'reviewed_at': now}

    def repair(self, task, reason):
        """Exactly one independent source reread; never loops until business pass."""
        if task["stage"] not in ("coverage", "audit"):
            return False
        now = time.time()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            active = db.execute("SELECT 1 FROM tasks WHERE id=? AND generation=? AND owner=? AND status='RUNNING' AND lease_until>?",
                                (task["id"], task["generation"], task["owner"], now)).fetchone()
            if not active or db.execute("SELECT 1 FROM repairs WHERE run_id=?", (task["run_id"],)).fetchone():
                return False
            db.execute("INSERT INTO repairs VALUES(?,?,?)", (task["run_id"], now, reason))
            db.execute("UPDATE tasks SET status='QUEUED',result=NULL,error='',owner=NULL,lease_until=NULL,available=0 WHERE run_id=? AND stage IN ('extract','inventory','coverage','audit')", (task["run_id"],))
            self.event(db, task["run_id"], "REPAIR", "一次独立重读来源修正: " + reason, now)
            return True
