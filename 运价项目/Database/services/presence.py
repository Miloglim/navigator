"""Pure validation and grouping for online web-page presence."""
import hashlib
import re
from collections.abc import Iterable, Mapping

from core.presence_contracts import (
    PRESENCE_CLIENT_ID_MAX_LENGTH,
    PRESENCE_PAGE_MAX_LENGTH,
    PRESENCE_SESSION_TTL_SECONDS,
)


PRESENCE_CLIENT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]+$")
PRESENCE_VERSION_RE = re.compile(r"^[0-9a-f]{0,64}$")


def _identifier(value, field_name: str, required: bool = True) -> str:
    identifier = str(value or "").strip()
    if not identifier:
        if not required:
            return ""
        raise ValueError(field_name + " 无效")
    if (len(identifier) < 16 or len(identifier) > PRESENCE_CLIENT_ID_MAX_LENGTH
            or not PRESENCE_CLIENT_ID_RE.fullmatch(identifier)):
        raise ValueError(field_name + " 无效")
    return identifier


def heartbeat_request(body: Mapping) -> dict[str, str]:
    allowed = {"client_id", "page_instance_id", "page", "web_version", "web_version_time",
               "data_signature", "data_checked_at", "force_refresh_ack"}
    unexpected = set(body) - allowed
    if unexpected:
        raise ValueError("页面停留心跳包含未允许字段：" + "、".join(sorted(unexpected)))
    client_id = _identifier(body.get("client_id"), "client_id")
    page_instance_id = _identifier(body.get("page_instance_id"), "page_instance_id", required=False)
    page = str(body.get("page") or "").strip()
    web_version = str(body.get("web_version") or "").strip()
    web_version_time = str(body.get("web_version_time") or "").strip()
    data_signature = str(body.get("data_signature") or "").strip()
    data_checked_at = str(body.get("data_checked_at") or "").strip()
    force_refresh_ack = str(body.get("force_refresh_ack") or "").strip()
    if not page_instance_id:
        page_instance_id = "legacy:" + hashlib.sha256(client_id.encode("utf-8")).hexdigest()[:24]
    if not page or len(page) > PRESENCE_PAGE_MAX_LENGTH:
        raise ValueError("页面名称无效")
    if not PRESENCE_VERSION_RE.fullmatch(web_version):
        raise ValueError("网页版本无效")
    if not PRESENCE_VERSION_RE.fullmatch(force_refresh_ack):
        raise ValueError("刷新命令确认无效")
    if len(web_version_time) > 64 or len(data_signature) > 512 or len(data_checked_at) > 64:
        raise ValueError("页面数据版本无效")
    return {"client_id": client_id, "page_instance_id": page_instance_id, "page": page,
            "web_version": web_version, "web_version_time": web_version_time,
            "data_signature": data_signature, "data_checked_at": data_checked_at,
            "force_refresh_ack": force_refresh_ack}


def close_request(body: Mapping) -> dict[str, str]:
    allowed = {"client_id", "page_instance_id"}
    unexpected = set(body) - allowed
    if unexpected:
        raise ValueError("页面关闭请求包含未允许字段：" + "、".join(sorted(unexpected)))
    return {
        "client_id": _identifier(body.get("client_id"), "client_id"),
        "page_instance_id": _identifier(body.get("page_instance_id"), "page_instance_id"),
    }


def active_records(records: Iterable[Mapping], now_epoch: float, ttl_seconds: int) -> list[dict]:
    cutoff = now_epoch - ttl_seconds
    return [dict(record) for record in records
            if float(record.get("last_seen_epoch") or 0) >= cutoff]


def page_session_rows(records: Iterable[Mapping], now_epoch: float,
                      active_timeout_seconds: int = PRESENCE_SESSION_TTL_SECONDS) -> list[dict]:
    rows = []
    for record in records:
        user_id = str(record.get("user_id") or "")
        if not user_id:
            continue
        seconds_since_heartbeat = max(0, int(now_epoch - float(record.get("last_seen_epoch") or now_epoch)))
        rows.append({
            "user_id": user_id,
            "display_name": str(record.get("display_name") or user_id),
            "role": str(record.get("role") or ""),
            "page": str(record.get("page") or ""),
            "page_loaded_at": str(record.get("first_seen_at") or ""),
            "last_seen_at": str(record.get("last_seen_at") or ""),
            "page_age_seconds": max(0, int(now_epoch - float(record.get("first_seen_epoch") or now_epoch))),
            "seconds_since_heartbeat": seconds_since_heartbeat,
            "activity_status": "active" if seconds_since_heartbeat <= active_timeout_seconds else "lost",
            "client_ip": str(record.get("client_ip") or ""),
            "web_version": str(record.get("web_version") or ""),
            "web_version_time": str(record.get("web_version_time") or ""),
            "data_signature": str(record.get("data_signature") or ""),
            "data_checked_at": str(record.get("data_checked_at") or ""),
        })
    rows.sort(key=lambda row: (row["page_age_seconds"], row["last_seen_at"]), reverse=True)
    return rows


def content_version_signature(version: Mapping) -> str:
    counts = version.get("counts") if isinstance(version.get("counts"), Mapping) else {}
    return "|".join(str(value or "") for value in (
        version.get("latest_synced_at"), version.get("latest_message"),
        counts.get("rates", 0), counts.get("space", 0),
    ))
