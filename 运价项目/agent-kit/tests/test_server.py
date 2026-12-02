import json
import os
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from navigator_mcp.server import default_client_factory, handle_message


class FakeClient:
    def rates_search(self, **params):
        return {"items": [{"rate_id": "r1", "price": 1200}], "params": params}

    def master(self, full=True):
        return {"ports": [{"name": "Shanghai"}], "carriers": [{"code": "COSCO"}]}


class ServerTests(unittest.TestCase):
    def factory(self):
        return FakeClient()

    def test_initialize_and_tools_list(self):
        init = handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                               "params": {"protocolVersion": "2024-11-05"}}, self.factory)
        self.assertEqual(init["result"]["serverInfo"]["name"], "navigator-mcp")
        listed = handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, self.factory)
        names = {tool["name"] for tool in listed["result"]["tools"]}
        self.assertIn("navigator_rates_search", names)
        self.assertIn("navigator_master_search", names)

    def test_tool_call_returns_structured_content(self):
        response = handle_message({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
            "name": "navigator_rates_search", "arguments": {"origin": "Shanghai", "limit": 1}}}, self.factory)
        self.assertFalse(response["result"]["isError"])
        payload = json.loads(response["result"]["content"][0]["text"])
        self.assertEqual(payload["items"][0]["rate_id"], "r1")

    def test_master_filter_and_unknown_tool(self):
        response = handle_message({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {
            "name": "navigator_master_search", "arguments": {"kind": "ports", "q": "shang"}}}, self.factory)
        payload = json.loads(response["result"]["content"][0]["text"])
        self.assertEqual(payload[0]["name"], "Shanghai")
        unknown = handle_message({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {
            "name": "missing", "arguments": {}}}, self.factory)
        self.assertTrue(unknown["result"]["isError"])

    def test_unknown_method(self):
        response = handle_message({"jsonrpc": "2.0", "id": 6, "method": "unknown"}, self.factory)
        self.assertEqual(response["error"]["code"], -32601)

    def test_token_file_configuration(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "token.txt"
            path.write_text("nav_sec_from_file", encoding="utf-8")
            old = dict(os.environ)
            try:
                os.environ["NAVIGATOR_BASE_URL"] = "http://127.0.0.1:8795"
                os.environ.pop("NAVIGATOR_API_TOKEN", None)
                os.environ["NAVIGATOR_TOKEN_FILE"] = str(path)
                client = default_client_factory()
                self.assertEqual(client.token, "nav_sec_from_file")
            finally:
                os.environ.clear()
                os.environ.update(old)


if __name__ == "__main__":
    unittest.main()

