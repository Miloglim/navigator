"""Thin HTTP adapters for online-page heartbeat and admin listing."""
from pathlib import Path

from core.contracts import ADMIN_ROLES, ok
from core.presence_contracts import (PAGE_SESSIONS_FORCE_REFRESH_ROUTE, PAGE_SESSIONS_ROUTE,
                                    PRESENCE_CLOSE_ROUTE, PRESENCE_HEARTBEAT_INTERVAL_SECONDS,
                                    PRESENCE_HEARTBEAT_ROUTE)
from ops.presence import web_page_version
from services.presence import close_request, content_version_signature, heartbeat_request


def build_presence_routes(registry, web_root_path: Path, content_version_provider):
    def heartbeat(body):
        user_id = str(body.get("_actor_id") or "")
        if not user_id:
            raise PermissionError("请先登录")
        payload = heartbeat_request({key: value for key, value in body.items()
                                     if not str(key).startswith("_")})
        current_web = web_page_version(web_root_path)
        if not payload["web_version"]:
            payload["web_version"] = current_web["digest"]
            payload["web_version_time"] = current_web["time"]
        identity = {
            "user_id": user_id,
            "display_name": body.get("_actor_display") or body.get("_actor") or user_id,
            "role": body.get("_role") or "",
        }
        result = registry.heartbeat(identity, payload, body.get("_client_ip") or "")
        result["web_version"] = current_web["digest"]
        result["web_version_time"] = current_web["time"]
        return ok(result)

    def listing(query):
        if query.get("_role") not in ADMIN_ROLES:
            raise PermissionError("仅管理员可查看页面停留情况")
        data = registry.snapshot()
        current_web = web_page_version(web_root_path)
        current_data = content_version_provider()
        current_signature = content_version_signature(current_data)
        for row in data["sessions"]:
            row["version_status"] = ("unknown" if not row.get("web_version") else
                                     "current" if row["web_version"] == current_web["digest"] else "stale")
            row["data_status"] = ("unknown" if not row.get("data_signature") else
                                  "current" if row["data_signature"] == current_signature else "stale")
        data["web_version"] = current_web
        data["data_version"] = current_data
        return ok(data)

    def close(body):
        user_id = str(body.get("_actor_id") or "")
        if not user_id:
            raise PermissionError("请先登录")
        payload = close_request({key: value for key, value in body.items()
                                 if not str(key).startswith("_")})
        identity = {"user_id": user_id}
        return ok(registry.close(identity, payload))

    def force_refresh(body):
        if body.get("_role") not in ADMIN_ROLES:
            raise PermissionError("仅管理员可强制页面刷新")
        identity = {
            "user_id": body.get("_actor_id") or "",
            "display_name": body.get("_actor_display") or body.get("_actor") or "管理员",
        }
        data = registry.force_refresh(identity)
        data["delivery_within_seconds"] = PRESENCE_HEARTBEAT_INTERVAL_SECONDS
        return ok(data)

    return ({PAGE_SESSIONS_ROUTE: listing},
            {PRESENCE_HEARTBEAT_ROUTE: heartbeat, PRESENCE_CLOSE_ROUTE: close,
             PAGE_SESSIONS_FORCE_REFRESH_ROUTE: force_refresh})
