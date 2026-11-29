"""Contracts for sending a selected quote digest to the signed-in DingTalk user."""
from typing import Final, TypedDict


QUOTE_DELIVERY_DINGTALK_ROUTE: Final = "/api/quote-deliveries/dingtalk"
QUOTE_DELIVERY_CONTENT_MAX_LENGTH: Final = 12000
QUOTE_DELIVERY_TITLE_MAX_LENGTH: Final = 160
QUOTE_DELIVERY_QUOTE_IDS_MAX: Final = 200
QUOTE_DELIVERY_REQUEST_ID_MAX_LENGTH: Final = 128
QUOTE_DELIVERY_IDEMPOTENCY_PREFIX: Final = "navigator-quote-"


class QuoteDeliveryDingTalkRequest(TypedDict, total=False):
    title: str
    content: str
    quote_ids: list[str]
    request_id: str
    confirm: bool


class QuoteDeliveryDingTalkResult(TypedDict, total=False):
    recipient: str
    user_id: str
    message_id: str
    open_task_id: str
    delivery_status: str
    verified: bool
    idempotency_key: str
