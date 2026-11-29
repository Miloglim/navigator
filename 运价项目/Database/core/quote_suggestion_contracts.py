"""Contracts for shared quote-table field suggestions."""

QUOTE_SUGGESTION_QUERY_ROUTE = "/api/quote-field-suggestions/query"
QUOTE_SUGGESTION_RECORD_ROUTE = "/api/quote-field-suggestions/record"
QUOTE_SUGGESTION_ADOPT_ROUTE = "/api/quote-field-suggestions/adopt"
QUOTE_SUGGESTION_PURGE_ROUTE = "/api/quote-field-suggestions/purge"
QUOTE_SUGGESTION_TABLE = "quote_field_suggestions"
QUOTE_SUGGESTION_FIELDS = frozenset({"FT", "TT", "ROUTE"})
QUOTE_SUGGESTION_MAX_SCOPES = 200
QUOTE_SUGGESTION_MAX_CANDIDATES = 3
QUOTE_SUGGESTION_SCOPE_MAX = 80
QUOTE_SUGGESTION_VALUE_MAX = 60
QUOTE_SUGGESTION_STALE_DAYS = 180
QUOTE_SUGGESTION_PURGE_DAYS = 365
QUOTE_SUGGESTION_FT_MAX = 60
QUOTE_SUGGESTION_TT_MAX = 120
QUOTE_SUGGESTION_SOURCES = frozenset({"user", "mock"})
QUOTE_SUGGESTION_STATUSES = frozenset({"active", "disabled", "stale"})

QUOTE_SUGGESTION_DDL = """CREATE TABLE IF NOT EXISTS quote_field_suggestions (
    id TEXT PRIMARY KEY, scope_key TEXT NOT NULL, pol TEXT NOT NULL, pod TEXT NOT NULL,
    carrier TEXT NOT NULL, field TEXT NOT NULL, value TEXT NOT NULL,
    container TEXT NOT NULL DEFAULT '', author_id TEXT NOT NULL, author_name TEXT NOT NULL,
    adopt_count INTEGER NOT NULL DEFAULT 0, adopter_ids TEXT NOT NULL DEFAULT '',
    evidence_count INTEGER NOT NULL DEFAULT 1, source TEXT NOT NULL DEFAULT 'user',
    status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL, last_adopted_at TEXT,
    UNIQUE(scope_key, field, value))"""

QUOTE_SUGGESTION_INDEXES = (
    "CREATE INDEX IF NOT EXISTS idx_quote_suggestions_scope ON quote_field_suggestions(scope_key, field, status)",
    "CREATE INDEX IF NOT EXISTS idx_quote_suggestions_stale ON quote_field_suggestions(status, last_seen_at)",
)
