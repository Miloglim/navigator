import unittest
from unittest.mock import patch

from core.quote_delivery_contracts import QUOTE_DELIVERY_DINGTALK_ROUTE
from ops import dingtalk_delivery
from services.quote_delivery import delivery_request
from transport.access_rules import authorize
from transport.quote_delivery_routes import build_quote_delivery_routes


class QuoteDeliveryValidationTests(unittest.TestCase):
    def test_request_requires_explicit_confirmation_and_builds_text(self):
        with self.assertRaisesRegex(ValueError, "明确确认"):
            delivery_request({"content": "6666"})
        payload = delivery_request({
            "title": "今日运价", "content": "宁波 → 洛杉矶", "quote_ids": ["frt_1", "frt_1", "frt_2"],
            "confirm": True,
        })
        self.assertEqual(payload["text"], "今日运价\n\n宁波 → 洛杉矶")
        self.assertEqual(payload["quote_ids"], ["frt_1", "frt_2"])

    def test_empty_content_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "不能为空"):
            delivery_request({"content": "  ", "confirm": True})


class QuoteDeliveryRouteTests(unittest.TestCase):
    def test_route_uses_session_owner_and_fixed_idempotency_key(self):
        sent = []
        logs = []
        routes = build_quote_delivery_routes(
            lambda actor, text, key: sent.append((actor, text, key)) or {
                "recipient": "测试用户", "user_id": "u1", "message_id": "m1",
                "open_task_id": "", "delivery_status": "success", "verified": True,
                "idempotency_key": key,
            },
            lambda level, message: logs.append((level, message)),
        )
        body = {"content": "6666", "confirm": True, "_actor": "tester@example.com",
                "_actor_id": "usr-1"}
        first = routes[QUOTE_DELIVERY_DINGTALK_ROUTE](dict(body))
        second = routes[QUOTE_DELIVERY_DINGTALK_ROUTE](dict(body))
        self.assertTrue(first["ok"])
        self.assertEqual(sent[0][0], "tester@example.com")
        self.assertEqual(sent[0][1], "6666")
        self.assertEqual(sent[0][2], sent[1][2])
        self.assertNotIn("6666", logs[0][1])

    def test_route_requires_browser_role_and_rejects_agent(self):
        for role in ("sales", "operator", "admin", "superadmin"):
            self.assertTrue(authorize("POST", QUOTE_DELIVERY_DINGTALK_ROUTE, role)["ok"])
        self.assertFalse(authorize("POST", QUOTE_DELIVERY_DINGTALK_ROUTE, agent=True)["ok"])
        self.assertFalse(authorize("POST", QUOTE_DELIVERY_DINGTALK_ROUTE)["ok"])


class DingTalkDeliveryTests(unittest.TestCase):
    def test_send_uses_stable_user_id_and_reads_message_back(self):
        calls = []

        def fake_run(arguments):
            calls.append(arguments)
            if arguments[:2] == ["contact", "+me"]:
                return {"ok": True, "data": {"email": "tester@example.com", "name": "测试用户",
                                             "userId": "4664"}}
            if arguments[:2] == ["chat", "+messages-send"]:
                return {"ok": True, "data": {"openTaskId": "task-1"}}
            if arguments[:2] == ["chat", "+messages-query-send-status"]:
                return {"readyForMessageActions": True, "result": {"sendStatus": "SUCCESS",
                        "openMessageId": "m1"}}
            raise AssertionError(arguments)

        with patch.object(dingtalk_delivery, "_run_dws", side_effect=fake_run):
            result = dingtalk_delivery.send_to_self("TESTER@example.com", "6666", "quote-test")
        self.assertTrue(result["verified"])
        self.assertEqual(result["message_id"], "m1")
        self.assertIn("--user", calls[1])
        self.assertEqual(calls[1][calls[1].index("--user") + 1], "4664")

    def test_identity_email_must_match_signed_in_account(self):
        with patch.object(dingtalk_delivery, "current_identity", return_value={
            "email": "other@example.com", "name": "其他人", "user_id": "u2",
        }):
            with self.assertRaisesRegex(PermissionError, "不一致"):
                dingtalk_delivery.resolve_self("tester@example.com")


if __name__ == "__main__":
    unittest.main()
