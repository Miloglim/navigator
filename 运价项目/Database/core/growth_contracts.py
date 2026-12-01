"""Account growth API and event contract; no role or quote authorization changes."""
from typing import Optional, TypedDict

GROWTH_ROUTE = "/api/account/growth"
GROWTH_SEARCH_ROUTE = "/api/account/growth/search"
GROWTH_TABLE = "account_experience_events"
GROWTH_SYNC_TABLE = "account_growth_sync_outbox"
GROWTH_PRIVATE_TABLES = frozenset({GROWTH_SYNC_TABLE})
GROWTH_LEGACY_SEARCH_EVENT = "daily_quote_search"
GROWTH_SEARCH_EVENT = "daily_effective_search"
GROWTH_REVIEW_EVENT = "daily_review_activity"
GROWTH_GOVERNANCE_EVENT = "daily_governance_activity"
GROWTH_GOVERNANCE_ITEM_EVENT = "governance_item_completed"
GROWTH_APPROVAL_EVENT = "pending_approved"
GROWTH_CORRECTION_EVENT = "pending_correction_approved"
GROWTH_GROUP_APPROVAL_EVENT = "pending_group_approved"
GROWTH_DETAIL_EVENT = "rate_detail_opened"
GROWTH_DING_EVENT = "missing_rate_ding"
GROWTH_REALTIME_EVENT = "realtime_rate_query"
GROWTH_TUTORIAL_EVENT = "tutorial_completed"
GROWTH_QUOTE_EDIT_EVENT = "daily_quote_edit"
GROWTH_RESET_EVENT = "account_growth_reset"
GROWTH_SEARCH_POINTS = 6
GROWTH_SEARCH_DAILY_LIMIT = 3
GROWTH_DAILY_ACTIVITY_POINTS = 18
GROWTH_APPROVAL_POINTS = 8
GROWTH_GROUP_APPROVAL_POINTS = 2
GROWTH_CORRECTION_POINTS = 6
GROWTH_GOVERNANCE_POINTS = 6
GROWTH_DETAIL_POINTS = 1
GROWTH_DETAIL_DAILY_LIMIT = 30
GROWTH_DING_POINTS = 50
GROWTH_REALTIME_POINTS = 6
GROWTH_TUTORIAL_POINTS = 30
GROWTH_QUOTE_EDIT_POINTS = 20
GROWTH_DAILY_CAP: Optional[int] = None
GROWTH_ADMIN_DEBUG_UNLIMITED = True
GROWTH_RULE_VERSION = 3
GROWTH_HISTORY_SIZE = 10
GROWTH_HISTORY_MAX_SIZE = 50
GROWTH_LEGACY_XP_PER_LEVEL = 10
GROWTH_LEVELS_PER_CYCLE = 12
GROWTH_LEVEL_XP = 80
CENTER_GROWTH_EVENTS = frozenset({
    GROWTH_LEGACY_SEARCH_EVENT, GROWTH_SEARCH_EVENT, GROWTH_REVIEW_EVENT,
    GROWTH_GOVERNANCE_EVENT, GROWTH_GOVERNANCE_ITEM_EVENT,
    GROWTH_APPROVAL_EVENT, GROWTH_CORRECTION_EVENT, GROWTH_GROUP_APPROVAL_EVENT,
    GROWTH_DETAIL_EVENT, GROWTH_DING_EVENT, GROWTH_REALTIME_EVENT,
    GROWTH_TUTORIAL_EVENT, GROWTH_QUOTE_EDIT_EVENT,
})

# 管理中心当前只接收规则版本 2 及其 7 类事件；版本或类型不一致的事件只留在本地
# outbox（held），等中心升级后用 replay 工具补发，避免每条都被 400 打回。
CENTER_SUPPORTED_RULE_VERSION = 2
CENTER_SUPPORTED_EVENTS = frozenset({
    GROWTH_LEGACY_SEARCH_EVENT, GROWTH_SEARCH_EVENT, GROWTH_REVIEW_EVENT,
    GROWTH_APPROVAL_EVENT, GROWTH_CORRECTION_EVENT,
    GROWTH_GOVERNANCE_EVENT, GROWTH_GOVERNANCE_ITEM_EVENT,
})

GROWTH_EVENT_LABELS = {
    GROWTH_LEGACY_SEARCH_EVENT: "有效查询（旧规则）",
    GROWTH_SEARCH_EVENT: "有效查询",
    GROWTH_REVIEW_EVENT: "审核活动（旧规则）",
    GROWTH_GOVERNANCE_EVENT: "治理活动（旧规则）",
    GROWTH_GOVERNANCE_ITEM_EVENT: "治理条目（旧规则）",
    GROWTH_APPROVAL_EVENT: "单条放行",
    GROWTH_CORRECTION_EVENT: "修正后放行（旧规则）",
    GROWTH_GROUP_APPROVAL_EVENT: "组内一键放行",
    GROWTH_DETAIL_EVENT: "查看运价详情",
    GROWTH_DING_EVENT: "报告未查到预期价格",
    GROWTH_REALTIME_EVENT: "线上船司查价",
    GROWTH_TUTORIAL_EVENT: "完成新手教程",
    GROWTH_QUOTE_EDIT_EVENT: "编辑报价表",
    GROWTH_RESET_EVENT: "经验重置",
}


class GrowthSummary(TypedDict):
    total_xp: int
    level: int
    cycle: int
    level_name: str
    level_start: int
    next_threshold: int
    level_cost: int
    level_progress: int
    cycle_start: int
    cycle_end: int
    cycle_xp: int
    today_awarded: bool


class GrowthAward(TypedDict):
    awarded: bool
    awarded_points: int
    today_xp: int
    daily_cap: Optional[int]
    level_up: bool
    cycle_up: bool
    previous_level: int
    previous_cycle: int
    summary: GrowthSummary


GROWTH_DDL = """CREATE TABLE IF NOT EXISTS account_experience_events (
    event_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, event_type TEXT NOT NULL,
    subject_key TEXT NOT NULL, points INTEGER NOT NULL, rule_version INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(user_id,event_type,subject_key), CHECK(points > 0))"""

GROWTH_SYNC_DDL = """CREATE TABLE IF NOT EXISTS account_growth_sync_outbox (
    event_id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','sent','invalid','held')),
    attempts INTEGER NOT NULL DEFAULT 0, last_error TEXT,
    created_at TEXT NOT NULL, sent_at TEXT, next_attempt_at TEXT)"""
