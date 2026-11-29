"""Stable contracts for customer-facing partner rate API access."""
from __future__ import annotations

from typing import Final, TypedDict


PARTNER_CREDENTIAL_ROUTE: Final = "/api/account/partner-credentials"
PARTNER_API_PREFIX: Final = "/api/partner/v1"
PARTNER_RATES_ROUTE: Final = "/api/partner/v1/rates"
PARTNER_RATE_FACETS_ROUTE: Final = "/api/partner/v1/rates/facets"
PARTNER_RATE_SUGGEST_ROUTE: Final = "/api/partner/v1/rates/suggest"
PARTNER_RATE_DETAIL_PREFIX: Final = "/api/partner/v1/rates/"
PARTNER_RATE_CHANGES_ROUTE: Final = "/api/partner/v1/rates/changes"
PARTNER_OPENAPI_ROUTE: Final = "/api/partner/v1/openapi.json"
PARTNER_DOCS_ROUTE: Final = "/api/partner/v1/docs"
PARTNER_ADMIN_OVERVIEW_ROUTE: Final = "/api/admin/partner-api/overview"
PARTNER_ADMIN_ACCOUNT: Final = "admin@yqn.com"

PARTNER_CLIENT_PREFIX: Final = "nav_live_"
PARTNER_SECRET_PREFIX: Final = "nav_sec_"
PARTNER_API_DEFAULT_LIMIT: Final = 50
PARTNER_API_MAX_LIMIT: Final = 100
PARTNER_API_MAX_CURSOR: Final = 1_000_000
PARTNER_API_MAX_UPDATED_SINCE_LENGTH: Final = 40
PARTNER_API_MAX_RATE_ID_LENGTH: Final = 128
PARTNER_API_MAX_PORTS: Final = 3
PARTNER_API_MAX_CARRIERS: Final = 10
PARTNER_API_MAX_CONTAINER_TYPES: Final = 5
PARTNER_API_MAX_LANES: Final = 10
PARTNER_API_MAX_KEYWORD_LENGTH: Final = 64
PARTNER_FACET_DEFAULT_LIMIT: Final = 50
PARTNER_FACET_MAX_LIMIT: Final = 100
PARTNER_FACET_DIMENSIONS: Final = frozenset({
    "trade_lane", "origin", "destination", "carrier", "container_type",
})

PARTNER_CONTAINER_TYPES: Final = {
    "20GP": "20GP",
    "40GP": "40GP",
    "40HQ": "40HQ/HC",
    "40HC": "40HQ/HC",
    "40HQ/HC": "40HQ/HC",
    "40NOR": "40NOR",
    "45HQ": "45HQ/HC",
    "45HC": "45HQ/HC",
    "45HQ/HC": "45HQ/HC",
}

PARTNER_SORT_FIELDS: Final = {
    "price": "price",
    "price_20gp": "price_20gp",
    "price_40gp": "price_40gp",
    "price_40hq": "price_40hq",
    "price_40nor": "price_40nor",
    "price_45hq": "price_45hq",
    "etd": "etd",
    "validity": "validity",
    "updated_at": "synced_at",
}
PARTNER_API_MAX_KEYS: Final = 10
PARTNER_KEY_NAME_MAX_LENGTH: Final = 64
PARTNER_CREDENTIAL_ID_MAX_LENGTH: Final = 64

PARTNER_CREDENTIAL_ACTIONS: Final = frozenset({"create", "revoke"})
PARTNER_API_LIFECYCLE: Final = frozenset({"active", "expired", "superseded"})

PARTNER_TRADE_LANES: Final = {
    "SOUTHEAST ASIA": "东南亚",
    "EAST COAST SOUTH AMERICA": "南美东",
    "WEST COAST SOUTH AMERICA": "南美西",
    "MEXICO": "墨西哥",
    "CARIBBEAN": "加勒比",
    "CENTRAL AMERICA": "中美洲",
    "WEST MEDITERRANEAN": "地西",
    "EAST MEDITERRANEAN": "地东",
    "MEDITERRANEAN": "地中海",
    "MEDITERRANEAN & BLACK SEA": "地黑",
    "ADRIATIC": "亚得里亚海",
    "BLACK SEA": "黑海",
    "NORTH AFRICA": "北非",
    "GREECE": "希腊",
    "NORTH EUROPE": "北欧",
    "BALTIC": "波罗的海",
    "EUROPE BASE PORTS": "欧基港",
    "RED SEA": "红海",
    "MIDDLE EAST": "中东",
    "INDIA & PAKISTAN": "印巴",
    "INDONESIA": "印尼",
    "THAILAND & VIETNAM": "泰越",
    "US EAST COAST": "美东",
    "US WEST COAST": "美西",
    "US GULF": "美湾",
    "AUSTRALIA & NEW ZEALAND": "澳新",
    "WEST AFRICA": "西非",
    "SOUTH AFRICA": "南非",
    "EAST AFRICA": "东非",
    "JAPAN & KOREA": "日韩",
    "EUROPE & MEDITERRANEAN": "欧基港,地西,地中海,地东,地黑,黑海,亚得里亚海,北非,希腊,北欧,波罗的海",
}

PARTNER_TRADE_LANE_ALIASES: Final = {
    "欧地线": "EUROPE & MEDITERRANEAN",
    "欧洲": "EUROPE & MEDITERRANEAN",
    "欧洲线": "EUROPE & MEDITERRANEAN",
    "EUROPE": "EUROPE & MEDITERRANEAN",
    **{chinese: english for english, chinese in PARTNER_TRADE_LANES.items()
       if "," not in chinese},
}

# Quotes may apply to a whole port group rather than a single port. The public
# API must still name the origin/destination in English; these labels are also
# accepted as query values and translated back to the stored group name.
PARTNER_PORT_GROUP_LABELS: Final = {
    "全国基本港": "China Base Ports",
    "华南基本港": "South China Base Ports",
    "外港": "China Base Ports (excluding Qingdao)",
    "深圳": "Shenzhen",
    "欧洲基本港": "Europe Base Ports",
    "地西基本港": "West Mediterranean Base Ports",
    "地西亚得里亚海基本港": "West Mediterranean & Adriatic Base Ports",
    "加勒比基本港": "Caribbean Base Ports",
    "美加": "US & Canada",
    "墨西哥基本港": "Mexico Base Ports",
    "墨西哥湾基本港": "Mexico Gulf Base Ports",
    "墨西哥西岸基本港": "Mexico West Coast Base Ports",
    "巴拿马基本港": "Panama Base Ports",
    "保加利亚": "Bulgaria",
    "北埃及港群": "North Egypt Ports",
    "波兰基本港": "Poland Base Ports",
    "马来西亚东海岸": "Malaysia East Coast",
    "日本": "Japan",
    "日本关东": "Japan Kanto",
    "日本关西": "Japan Kansai",
    "日本九州": "Japan Kyushu",
    "文莱": "Brunei",
    "新西兰": "New Zealand",
    "以色列": "Israel",
    "意大利基本港": "Italy Base Ports",
    "印尼基本港": "Indonesia Base Ports",
    "英国基本港": "UK Base Ports",
    "中美洲": "Central America Ports",
    "南美东基本港": "East Coast South America Base Ports",
}

PARTNER_PORT_GROUP_ALIASES: Final = {
    label.casefold(): chinese for chinese, label in PARTNER_PORT_GROUP_LABELS.items()
}
PARTNER_API_DDL: Final = {
    "partner_api_keys": """CREATE TABLE IF NOT EXISTS partner_api_keys (
        credential_id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        name TEXT NOT NULL,
        client_id TEXT NOT NULL UNIQUE,
        secret_hash TEXT NOT NULL,
        secret_prefix TEXT NOT NULL DEFAULT '',
        active INTEGER NOT NULL DEFAULT 1,
        scopes_json TEXT NOT NULL DEFAULT '{}',
        request_count INTEGER NOT NULL DEFAULT 0,
        last_used_at TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        revoked_at TEXT,
        CHECK (active IN (0, 1)))""",
    "partner_api_request_events": """CREATE TABLE IF NOT EXISTS partner_api_request_events (
        event_id TEXT PRIMARY KEY,
        credential_id TEXT NOT NULL,
        client_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        endpoint TEXT NOT NULL,
        status INTEGER NOT NULL,
        error_code TEXT NOT NULL DEFAULT '',
        duration_ms INTEGER NOT NULL DEFAULT 0,
        client_ip TEXT NOT NULL DEFAULT '',
        query_json TEXT NOT NULL DEFAULT '{}',
        result_count INTEGER NOT NULL DEFAULT 0,
        quality_json TEXT NOT NULL DEFAULT '{}',
        result_preview_json TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL)""",
}

PARTNER_API_INDEXES: Final = (
    "CREATE INDEX IF NOT EXISTS idx_partner_api_keys_hash ON partner_api_keys(secret_hash)",
    "CREATE INDEX IF NOT EXISTS idx_partner_api_keys_user ON partner_api_keys(user_id)",
    "CREATE INDEX IF NOT EXISTS idx_partner_api_events_created ON partner_api_request_events(created_at)",
    "CREATE INDEX IF NOT EXISTS idx_partner_api_events_user ON partner_api_request_events(user_id)",
    "CREATE INDEX IF NOT EXISTS idx_partner_api_events_credential ON partner_api_request_events(credential_id)",
)
PARTNER_API_PRIVATE_TABLES: Final = frozenset({
    "partner_api_keys", "partner_api_credentials", "partner_api_request_events",
})


class PartnerCredentialSummary(TypedDict):
    credential_id: str
    name: str
    active: bool
    client_id: str
    secret_prefix: str
    request_count: int
    last_used_at: str
    created_at: str
    updated_at: str


class PartnerCredentialList(TypedDict):
    items: list[PartnerCredentialSummary]
    max_keys: int


class PartnerRateItem(TypedDict, total=False):
    rate_id: str
    trade_lane: str
    origin: str
    destination: str
    carrier: str
    container_type: str
    price: int | float
    currency: str
    valid_from: str
    valid_to: str
    etd: str
    transit_days: int | None
    lifecycle_status: str
    verification_status: str
    updated_at: str
