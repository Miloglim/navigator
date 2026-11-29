"""Pure validation for quote-to-DingTalk delivery requests."""
from core.quote_delivery_contracts import (
    QUOTE_DELIVERY_CONTENT_MAX_LENGTH,
    QUOTE_DELIVERY_QUOTE_IDS_MAX,
    QUOTE_DELIVERY_REQUEST_ID_MAX_LENGTH,
    QUOTE_DELIVERY_TITLE_MAX_LENGTH,
)


def delivery_request(body):
    if body.get("confirm") is not True:
        raise ValueError("发送前必须明确确认")
    content = str(body.get("content") or "")
    if not content.strip():
        raise ValueError("推送内容不能为空")
    if len(content) > QUOTE_DELIVERY_CONTENT_MAX_LENGTH:
        raise ValueError(f"推送内容最多 {QUOTE_DELIVERY_CONTENT_MAX_LENGTH} 字")

    title = str(body.get("title") or "").strip()
    if len(title) > QUOTE_DELIVERY_TITLE_MAX_LENGTH:
        raise ValueError(f"标题最多 {QUOTE_DELIVERY_TITLE_MAX_LENGTH} 字")

    quote_ids = body.get("quote_ids") or []
    if not isinstance(quote_ids, list) or any(not isinstance(value, str) for value in quote_ids):
        raise ValueError("quote_ids 必须为文本列表")
    quote_ids = list(dict.fromkeys(value.strip() for value in quote_ids if value.strip()))
    if len(quote_ids) > QUOTE_DELIVERY_QUOTE_IDS_MAX:
        raise ValueError(f"单次最多推送 {QUOTE_DELIVERY_QUOTE_IDS_MAX} 条运价")

    request_id = str(body.get("request_id") or "").strip()
    if len(request_id) > QUOTE_DELIVERY_REQUEST_ID_MAX_LENGTH:
        raise ValueError(f"请求编号最多 {QUOTE_DELIVERY_REQUEST_ID_MAX_LENGTH} 字")

    text = content
    if title:
        text = f"{title}\n\n{content}"
    return {"title": title, "content": content, "text": text,
            "quote_ids": quote_ids, "request_id": request_id}
