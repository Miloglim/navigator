import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from navigator_mcp.client import NavigatorClient, NavigatorError


class Handler(BaseHTTPRequestHandler):
    calls = []

    def log_message(self, *_args):
        pass

    def do_GET(self):
        self.__class__.calls.append((self.path, self.headers.get("Authorization")))
        if self.path.startswith("/api/partner/v1/rates?"):
            payload = {"ok": True, "data": {"items": [{"rate_id": "r1"}], "next_cursor": None}}
            body = json.dumps(payload).encode()
            self.send_response(200)
        elif self.path == "/api/partner/v1/rates/bad":
            body = json.dumps({"ok": False, "error": "rate not found", "code": "not_found"}).encode()
            self.send_response(404)
        else:
            body = b'{"ok":false,"error":"missing"}'
            self.send_response(401)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class ClientTests(unittest.TestCase):
    def setUp(self):
        Handler.calls = []
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.client = NavigatorClient("http://127.0.0.1:" + str(self.server.server_port), "nav_sec_test")

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_search_sends_bearer_and_query(self):
        data = self.client.rates_search(origin=["Shanghai", "Ningbo"], limit=5, include_expired=False)
        self.assertEqual(data["items"][0]["rate_id"], "r1")
        path, auth = Handler.calls[-1]
        self.assertEqual(auth, "Bearer nav_sec_test")
        self.assertIn("origin=Shanghai%2CNingbo", path)
        self.assertIn("limit=5", path)
        self.assertIn("include_expired=0", path)

    def test_http_error_becomes_navigator_error(self):
        with self.assertRaises(NavigatorError) as caught:
            self.client.rate_detail("bad")
        self.assertEqual(caught.exception.status, 404)
        self.assertEqual(caught.exception.code, "not_found")

    def test_configuration_is_required(self):
        with self.assertRaises(ValueError):
            NavigatorClient("", "token")
        with self.assertRaises(ValueError):
            NavigatorClient("https://example.com", "")


if __name__ == "__main__":
    unittest.main()

