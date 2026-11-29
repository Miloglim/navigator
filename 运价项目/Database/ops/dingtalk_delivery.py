"""DWS-backed DingTalk delivery for the currently signed-in Navigator account."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from collections.abc import Iterable, Mapping


DWS_TIMEOUT_SECONDS = 45
DWS_NOT_FOUND_MESSAGE = "未找到 DWS 命令，无法发送钉钉消息"
DWS_EMPTY_RESPONSE_MESSAGE = "DWS 未返回可解析结果"
SEND_ACCEPTED_STATUSES = frozenset({"success", "sent", "accepted", "delivered", "ok"})


class DingTalkDeliveryError(RuntimeError):
    """The DWS delivery channel failed or returned an unusable result."""


def _dws_command() -> str:
    configured = os.environ.get("NAVIGATOR_DWS_COMMAND", "").strip()
    command = configured or "dws"
    resolved = shutil.which(command)
    if not resolved:
        raise DingTalkDeliveryError(DWS_NOT_FOUND_MESSAGE)
    return resolved


def _nested_values(value, keys: Iterable[str]):
    wanted = set(keys)
    if isinstance(value, Mapping):
        for key, child in value.items():
            if key in wanted and child not in (None, ""):
                yield child
            yield from _nested_values(child, wanted)
    elif isinstance(value, list):
        for child in value:
            yield from _nested_values(child, wanted)


def _first_nested(value, *keys: str) -> str:
    for found in _nested_values(value, keys):
        if isinstance(found, (str, int)):
            text = str(found).strip()
            if text:
                return text
    return ""


def _run_dws(arguments: list[str]) -> dict:
    command = [_dws_command(), *arguments, "-f", "json"]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=DWS_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise DingTalkDeliveryError(f"DWS 执行失败：{error}") from error

    output = (completed.stdout or "").strip()
    error_output = (completed.stderr or "").strip()
    if not output:
        detail = error_output or DWS_EMPTY_RESPONSE_MESSAGE
        raise DingTalkDeliveryError(detail)
    try:
        payload = json.loads(output)
    except ValueError as error:
        raise DingTalkDeliveryError("DWS 返回了无法解析的结果") from error
    if completed.returncode != 0:
        detail = _first_nested(payload, "error", "message") or error_output
        raise DingTalkDeliveryError(detail or "DWS 执行失败")
    if not isinstance(payload, dict):
        raise DingTalkDeliveryError("DWS 返回结构无效")
    if payload.get("ok") is False or payload.get("success") is False:
        detail = _first_nested(payload, "error", "message") or "DWS 返回失败"
        raise DingTalkDeliveryError(detail)
    return payload


def current_identity() -> dict:
    payload = _run_dws(["contact", "+me"])
    data = payload.get("data")
    if not isinstance(data, dict):
        raise DingTalkDeliveryError("DWS 未返回当前钉钉身份")
    email = str(data.get("email") or "").strip()
    user_id = str(data.get("userId") or data.get("orgUserId") or "").strip()
    name = str(data.get("name") or data.get("orgUserName") or "").strip()
    if not email or not user_id or not name:
        raise DingTalkDeliveryError("当前钉钉身份缺少邮箱、姓名或用户 ID")
    return {"email": email, "user_id": user_id, "name": name}


def resolve_self(email: str) -> dict:
    identity = current_identity()
    if identity["email"].casefold() != str(email or "").strip().casefold():
        raise PermissionError("当前服务端 DWS 登录账号与网页登录账号不一致，无法发送到本人钉钉")
    return identity


def _send_response_details(payload: dict) -> dict:
    status = _first_nested(payload, "deliveryStatus", "sendStatus", "status", "outcome")
    message_id = _first_nested(payload, "openMessageId", "messageId", "msgId")
    task_id = _first_nested(payload, "openTaskId", "taskId")
    return {"delivery_status": status, "message_id": message_id, "open_task_id": task_id}


def _query_send_status(open_task_id: str) -> dict:
    if not open_task_id:
        return {}
    payload = _run_dws(["chat", "+messages-query-send-status",
                        "--open-task-id", open_task_id])
    if payload.get("readyForMessageActions") is not True:
        return {}
    return {
        "delivery_status": _first_nested(payload, "sendStatus", "deliveryStatus", "status"),
        "message_id": _first_nested(payload, "openMessageId", "messageId"),
    }


def send_to_self(email: str, text: str, idempotency_key: str) -> dict:
    identity = resolve_self(email)
    payload = _run_dws([
        "chat", "+messages-send",
        "--as", "user",
        "--user", identity["user_id"],
        "--text", text,
        "--idempotency-key", idempotency_key,
        "--yes",
    ])
    details = _send_response_details(payload)
    if not details["message_id"] and details["open_task_id"]:
        status_details = _query_send_status(details["open_task_id"])
        details["message_id"] = status_details.get("message_id", "")
        details["delivery_status"] = details["delivery_status"] or status_details.get("delivery_status", "")
    status = details["delivery_status"].casefold()
    if status and status not in SEND_ACCEPTED_STATUSES:
        raise DingTalkDeliveryError(f"钉钉发送状态异常：{details['delivery_status']}")
    verified = bool(details["message_id"] and status in SEND_ACCEPTED_STATUSES)
    return {
        "recipient": identity["name"],
        "user_id": identity["user_id"],
        "message_id": details["message_id"],
        "open_task_id": details["open_task_id"],
        "delivery_status": details["delivery_status"],
        "verified": verified,
        "idempotency_key": idempotency_key,
    }
