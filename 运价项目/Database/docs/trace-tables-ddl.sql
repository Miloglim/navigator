CREATE TABLE IF NOT EXISTS navigator.trace_runs (
    id text PRIMARY KEY,
    trigger_key text NOT NULL DEFAULT '',
    lane text NOT NULL DEFAULT '',
    mode text NOT NULL DEFAULT '',
    created double precision NOT NULL DEFAULT 0,
    input text NOT NULL DEFAULT '',
    priority integer NOT NULL DEFAULT 0,
    client_id text NOT NULL DEFAULT '',
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_trace_runs_created ON navigator.trace_runs(created);
CREATE TABLE IF NOT EXISTS navigator.trace_tasks (
    id text PRIMARY KEY,
    run_id text NOT NULL,
    stage text NOT NULL DEFAULT '',
    position integer NOT NULL DEFAULT 0,
    status text NOT NULL DEFAULT '',
    attempt integer NOT NULL DEFAULT 0,
    generation integer NOT NULL DEFAULT 0,
    result text,
    error text NOT NULL DEFAULT '',
    failure_kind text NOT NULL DEFAULT '',
    recoveries integer NOT NULL DEFAULT 0,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_trace_tasks_run ON navigator.trace_tasks(run_id);
CREATE TABLE IF NOT EXISTS navigator.trace_events (
    run_id text NOT NULL,
    seq bigint NOT NULL,
    at double precision NOT NULL DEFAULT 0,
    stage text NOT NULL DEFAULT '',
    message text NOT NULL DEFAULT '',
    client_id text NOT NULL DEFAULT '',
    PRIMARY KEY (run_id, seq)
);
CREATE INDEX IF NOT EXISTS idx_trace_events_run_at ON navigator.trace_events(run_id, at);