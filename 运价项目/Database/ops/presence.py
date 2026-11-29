"""In-process online-page registry and static web version metadata."""
import hashlib
import time
from datetime import datetime
from pathlib import Path
from threading import Lock
from uuid import uuid4
from zoneinfo import ZoneInfo

from core.presence_contracts import (PRESENCE_MAX_CLIENTS, PRESENCE_RETENTION_SECONDS,
                                    PRESENCE_SESSION_TTL_SECONDS)
from services.presence import page_session_rows


BUSINESS_TIMEZONE = ZoneInfo("Asia/Shanghai")
VERSION_CACHE: dict[str, tuple[str, dict]] = {}
WEB_VERSION_SUFFIXES = frozenset({".html", ".js", ".css"})


class PresenceRegistry:
    def __init__(self, ttl_seconds=PRESENCE_SESSION_TTL_SECONDS, max_clients=PRESENCE_MAX_CLIENTS,
                 retention_seconds=PRESENCE_RETENTION_SECONDS):
        self.ttl_seconds = ttl_seconds
        self.max_clients = max_clients
        self.retention_seconds = retention_seconds
        self._records: dict[tuple[str, str], dict] = {}
        self._force_refresh: dict | None = None
        self._lock = Lock()

    def heartbeat(self, identity: dict, payload: dict, client_ip: str, now_epoch: float | None = None) -> dict:
        now_epoch = time.time() if now_epoch is None else float(now_epoch)
        stamp = datetime.fromtimestamp(now_epoch, BUSINESS_TIMEZONE).isoformat(timespec="seconds")
        user_id = str(identity.get("user_id") or "")
        key = (user_id, payload["client_id"])
        with self._lock:
            self._prune_expired(now_epoch)
            previous = self._records.get(key, {})
            same_page_instance = previous.get("page_instance_id") == payload["page_instance_id"]
            self._records[key] = {
                "user_id": user_id,
                "display_name": str(identity.get("display_name") or identity.get("name") or user_id),
                "role": str(identity.get("role") or ""),
                "client_id": payload["client_id"],
                "page_instance_id": payload["page_instance_id"],
                "page": payload["page"],
                "web_version": payload.get("web_version") or "",
                "web_version_time": payload.get("web_version_time") or "",
                "data_signature": payload.get("data_signature") or "",
                "data_checked_at": payload.get("data_checked_at") or "",
                "client_ip": str(client_ip or "")[:64],
                "first_seen_epoch": float(previous.get("first_seen_epoch") or now_epoch) if same_page_instance else now_epoch,
                "first_seen_at": str(previous.get("first_seen_at") or stamp) if same_page_instance else stamp,
                "last_seen_epoch": now_epoch,
                "last_seen_at": stamp,
            }
            if len(self._records) > self.max_clients:
                oldest = sorted(self._records, key=lambda item: self._records[item]["last_seen_epoch"])
                for item in oldest[:len(self._records) - self.max_clients]:
                    self._records.pop(item, None)
            result = {"connected": True, "ttl_seconds": self.ttl_seconds}
            if (self._force_refresh and key in self._force_refresh.get("_target_keys", ())
                    and payload.get("force_refresh_ack") != self._force_refresh["command_id"]):
                result["force_refresh"] = self._public_force_refresh()
            return result

    def force_refresh(self, identity: dict, now_epoch: float | None = None) -> dict:
        now_epoch = time.time() if now_epoch is None else float(now_epoch)
        stamp = datetime.fromtimestamp(now_epoch, BUSINESS_TIMEZONE).isoformat(timespec="seconds")
        with self._lock:
            self._prune_expired(now_epoch)
            target_keys = frozenset(key for key, record in self._records.items()
                                    if self._is_active(record, now_epoch))
            self._force_refresh = {
                "command_id": uuid4().hex,
                "requested_at": stamp,
                "requested_by": str(identity.get("display_name") or identity.get("user_id") or "管理员"),
                "_target_keys": target_keys,
            }
            return {**self._public_force_refresh(), "affected_pages": len(target_keys)}

    def close(self, identity: dict, payload: dict) -> dict:
        user_id = str(identity.get("user_id") or "")
        key = (user_id, payload["client_id"])
        with self._lock:
            record = self._records.get(key)
            if not record or record.get("page_instance_id") != payload["page_instance_id"]:
                return {"closed": False}
            self._records.pop(key, None)
            return {"closed": True}

    def snapshot(self, now_epoch: float | None = None) -> dict:
        now_epoch = time.time() if now_epoch is None else float(now_epoch)
        with self._lock:
            self._prune_expired(now_epoch)
            records = [dict(record) for record in self._records.values()]
        rows = page_session_rows(records, now_epoch, self.ttl_seconds)
        return {
            "checked_at": datetime.fromtimestamp(now_epoch, BUSINESS_TIMEZONE).isoformat(timespec="seconds"),
            "session_ttl_seconds": self.ttl_seconds,
            "retention_seconds": self.retention_seconds,
            "total_users": len({row["user_id"] for row in rows}),
            "total_pages": len(rows),
            "total_active": sum(row["activity_status"] == "active" for row in rows),
            "total_lost": sum(row["activity_status"] == "lost" for row in rows),
            "sessions": rows,
        }

    def clear(self) -> None:
        with self._lock:
            self._records.clear()
            self._force_refresh = None

    def _public_force_refresh(self) -> dict:
        return {key: value for key, value in self._force_refresh.items() if not key.startswith("_")}

    def _is_active(self, record: dict, now_epoch: float) -> bool:
        return float(record.get("last_seen_epoch") or 0) >= now_epoch - self.ttl_seconds

    def _prune_expired(self, now_epoch: float) -> None:
        cutoff = now_epoch - self.retention_seconds
        for key in [key for key, record in self._records.items()
                    if record["last_seen_epoch"] < cutoff]:
            self._records.pop(key, None)


def web_page_version(web_root: Path) -> dict:
    root = web_root.resolve()
    files = sorted(path for path in root.rglob("*") if path.is_file() and path.suffix.lower() in WEB_VERSION_SUFFIXES)
    stats = [(path.relative_to(root).as_posix(), path.stat().st_mtime_ns, path.stat().st_size) for path in files]
    cache_key = str(root)
    fingerprint = hashlib.sha256(repr(stats).encode("utf-8")).hexdigest()
    cached = VERSION_CACHE.get(cache_key)
    if cached and cached[0] == fingerprint:
        return dict(cached[1])
    digest = hashlib.sha256()
    latest_mtime = 0.0
    for path in files:
        digest.update(path.relative_to(root).as_posix().encode("utf-8") + b"\0")
        digest.update(path.read_bytes())
        latest_mtime = max(latest_mtime, path.stat().st_mtime)
    value = {
        "time": datetime.fromtimestamp(latest_mtime, BUSINESS_TIMEZONE).isoformat(timespec="seconds"),
        "digest": digest.hexdigest()[:12],
        "file_count": len(files),
    }
    VERSION_CACHE[cache_key] = (fingerprint, dict(value))
    return value
