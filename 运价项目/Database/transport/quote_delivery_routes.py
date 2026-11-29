"""Route-only adapter for quote digest delivery to DingTalk."""
from hashlib import sha256

from core.contracts import ok
from core.quote_delivery_contracts import (
    QUOTE_DELIVERY_DINGTALK_ROUTE,
    QUOTE_DELIVERY_IDEMPOTENCY_PREFIX,
)
from services.quote_delivery import delivery_request


def _idempotency_key(actor: str, payload: dict) -> str:
    seed = "\n".join([
        actor.casefold(),
        payload.get("request_id") or "",
        ",".join(payload.get("quote_ids") or []),
        payload.get("title") or "",
        payload.get("text") or "",
    ])
    return QUOTE_DELIVERY_IDEMPOTENCY_PREFIX + sha256(seed.encode("utf-8")).hexdigest()[:40]


def build_quote_delivery_routes(send_to_self, log):
    def deliver(body):
        actor = str(body.get("_actor") or "").strip()
        if not actor:
            raise PermissionError("请先登录")
        payload = delivery_request({key: value for key, value in body.items()
                                    if not str(key).startswith("_")})
        key = _idempotency_key(actor, payload)
        result = send_to_self(actor, payload["text"], key)
        log("INFO", "钉钉运价推送 recipient=%s verified=%s message=%s" % (
            result.get("recipient") or "", bool(result.get("verified")),
            result.get("message_id") or result.get("open_task_id") or "accepted"))
        return ok(result)

    return {QUOTE_DELIVERY_DINGTALK_ROUTE: deliver}
