import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "Skill" / "freight-rate-heartbeat" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import ledger_client  # noqa: E402


class _Response:
    def __init__(self, payload):
        self.payload = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self):
        return self.payload


class LedgerClientTransportTests(unittest.TestCase):
    def capture(self, response=None):
        captured = {}

        def fake_urlopen(request, timeout):
            captured["url"] = request.full_url
            captured["headers"] = {key.lower(): value for key, value in request.header_items()}
            captured["body"] = json.loads(request.data.decode("utf-8")) if request.data else None
            captured["timeout"] = timeout
            return _Response(response or {"ok": True})

        return captured, patch.object(ledger_client.urllib.request, "urlopen", side_effect=fake_urlopen)

    def test_agent_submit_uses_bearer_intake_envelope(self):
        env = {
            "FRT_TRANSPORT": "agent",
            "NAVIGATOR_AGENT_API_URL": "https://navigator.example/base/api/agent/intake/v1",
            "NAVIGATOR_AGENT_API_TOKEN": "agent-token-0123456789abcdef",
            "NAVIGATOR_AGENT_NAME": "heartbeat-test",
            "NAVIGATOR_AGENT_VERSION": "9.9.9",
        }
        captured, patcher = self.capture({"ok": True, "data": {"staged": 1}})
        with patch.dict(os.environ, env, clear=False), patcher:
            result = ledger_client.submit("rates", [{"来源群": "群A", "消息ID": "m1", "消息原文": "原文"}])

        self.assertTrue(result["ok"])
        self.assertEqual(result["staged"], 1)
        self.assertEqual(captured["url"], env["NAVIGATOR_AGENT_API_URL"])
        self.assertEqual(captured["headers"]["authorization"], "Bearer " + env["NAVIGATOR_AGENT_API_TOKEN"])
        self.assertNotIn("x-push-token", captured["headers"])
        self.assertEqual(captured["body"]["schema_version"], "1.0")
        self.assertEqual(captured["body"]["kind"], "rates")
        self.assertEqual(captured["body"]["agent"], {"name": "heartbeat-test", "version": "9.9.9"})
        self.assertTrue(captured["body"]["preserve_other_sources"])
        self.assertFalse(captured["body"]["preserve_existing_source_rows"])

    def test_agent_submit_missing_sets_both_preserve_flags(self):
        env = {
            "FRT_TRANSPORT": "agent",
            "FRT_DB_URL": "https://navigator.example/prefix",
            "FRT_AGENT_TOKEN": "agent-token-0123456789abcdef",
        }
        captured, patcher = self.capture({"ok": True, "data": {"staged": 1}})
        with patch.dict(os.environ, env, clear=False), patcher:
            ledger_client.submit_missing("space", [{"来源群": "群A", "消息ID": "m1", "消息原文": "原文"}])

        self.assertEqual(captured["url"], "https://navigator.example/prefix/api/agent/intake/v1")
        self.assertTrue(captured["body"]["preserve_other_sources"])
        self.assertTrue(captured["body"]["preserve_existing_source_rows"])

    def test_agent_pending_and_repair_use_same_bearer_root(self):
        env = {
            "FRT_TRANSPORT": "agent",
            "NAVIGATOR_AGENT_API_URL": "https://navigator.example/base/api/agent/intake/v1",
            "NAVIGATOR_AGENT_API_TOKEN": "agent-token-0123456789abcdef",
        }
        captured, patcher = self.capture({"ok": True})
        with patch.dict(os.environ, env, clear=False), patcher:
            ledger_client.pending(status="failed", kind="rates", limit=50)

        parsed = urlsplit(captured["url"])
        self.assertEqual(parsed.path, "/base/api/pending")
        self.assertEqual(parse_qs(parsed.query), {"status": ["failed"], "limit": ["50"], "kind": ["rates"]})
        self.assertEqual(captured["headers"]["authorization"], "Bearer " + env["NAVIGATOR_AGENT_API_TOKEN"])

        captured, patcher = self.capture({"ok": True, "data": {"id": 7}})
        request = {"id": 7, "expected_signature": "sig", "fields": {"目的港": "Santos"}, "evidence": "原文"}
        with patch.dict(os.environ, env, clear=False), patcher:
            ledger_client.repair_pending(request)
        self.assertEqual(captured["url"], "https://navigator.example/base/api/agent/pending/repair")
        self.assertEqual(captured["body"], request)
        self.assertEqual(captured["headers"]["authorization"], "Bearer " + env["NAVIGATOR_AGENT_API_TOKEN"])

    def test_legacy_mode_keeps_local_push_token(self):
        env = {
            "FRT_TRANSPORT": "legacy",
            "FRT_DB_URL": "http://127.0.0.1:8795",
            "FRT_DB_TOKEN": "legacy-token",
        }
        captured, patcher = self.capture({"ok": True})
        with patch.dict(os.environ, env, clear=False), patcher:
            ledger_client.submit("rates", [{"来源群": "群A"}])

        self.assertEqual(captured["url"], "http://127.0.0.1:8795/api/pending")
        self.assertEqual(captured["headers"]["x-push-token"], "legacy-token")
        self.assertNotIn("authorization", captured["headers"])
        self.assertEqual(captured["body"]["origin"], "agent")


if __name__ == "__main__":
    unittest.main()
