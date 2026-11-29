"""Online-web presence tests on an isolated registry and HTTP server."""
import hashlib
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import manualdb
import manual_server
from core.presence_contracts import (PAGE_SESSIONS_FORCE_REFRESH_ROUTE, PAGE_SESSIONS_ROUTE,
                                    PRESENCE_CLOSE_ROUTE, PRESENCE_HEARTBEAT_ROUTE)
from core.contracts import CONTENT_VERSION_ROUTE
from ops.presence import PresenceRegistry, web_page_version
from services.presence import close_request, heartbeat_request
from transport.access_rules import authorize


class PresenceRegistryTests(unittest.TestCase):
    def test_payload_and_grouping(self):
        self.assertEqual(heartbeat_request({"client_id": "client-1234567890",
                                            "page_instance_id": "page-12345678901", "page": "销售端 · 运价"}),
                         {"client_id": "client-1234567890", "page_instance_id": "page-12345678901",
                          "page": "销售端 · 运价",
                          "web_version": "", "web_version_time": "",
                          "data_signature": "", "data_checked_at": "",
                          "force_refresh_ack": ""})
        self.assertTrue(heartbeat_request({"client_id": "legacy-client-12345", "page": "销售端 · 运价"})["page_instance_id"].startswith("legacy:"))
        self.assertEqual(close_request({"client_id": "client-1234567890", "page_instance_id": "page-12345678901"}),
                         {"client_id": "client-1234567890", "page_instance_id": "page-12345678901"})
        for body in ({"client_id": "short", "page_instance_id": "page-1234567890", "page": "x"},
                     {"client_id": "client-1234567890", "page_instance_id": "short", "page": "x"},
                     {"client_id": "client-1234567890", "page_instance_id": "page-1234567890", "page": ""},
                     {"client_id": "client-1234567890", "page_instance_id": "page-1234567890", "page": "x", "force_refresh_ack": "not-hex"},
                     {"client_id": "client-1234567890", "page_instance_id": "page-1234567890", "page": "x", "user_id": "forged"}):
            with self.subTest(body=body), self.assertRaises(ValueError):
                heartbeat_request(body)

        registry = PresenceRegistry(ttl_seconds=75)
        identity = {"user_id": "usr_sales", "display_name": "销售甲", "role": "sales"}
        registry.heartbeat(identity, {"client_id": "client-tab-0001", "page_instance_id": "page-tab-0000001", "page": "销售端 · 运价"}, "10.0.0.8", 1000)
        registry.heartbeat(identity, {"client_id": "client-tab-0002", "page_instance_id": "page-tab-0000002", "page": "账号管理 · 我的账号"}, "10.0.0.8", 1010)
        snapshot = registry.snapshot(1020)
        self.assertEqual(snapshot["total_users"], 1)
        self.assertEqual(snapshot["total_pages"], 2)
        self.assertEqual([row["page"] for row in snapshot["sessions"]],
                         ["销售端 · 运价", "账号管理 · 我的账号"])
        self.assertEqual(snapshot["sessions"][0]["page_age_seconds"], 20)
        stale = registry.snapshot(1086)
        self.assertEqual(stale["total_users"], 1)
        self.assertEqual(stale["total_pages"], 2)
        self.assertEqual(stale["total_lost"], 2)
        self.assertEqual(stale["sessions"][0]["activity_status"], "lost")
        self.assertEqual(stale["sessions"][0]["seconds_since_heartbeat"], 86)
        self.assertEqual(registry.close(identity, {"client_id": "client-tab-0001",
                                                  "page_instance_id": "page-tab-0000001"})["closed"], True)
        self.assertEqual(registry.snapshot(1086)["total_pages"], 1)

    def test_force_refresh_is_delivered_once_after_ack(self):
        registry = PresenceRegistry(ttl_seconds=75)
        identity = {"user_id": "usr_sales", "display_name": "销售甲", "role": "sales"}
        payload = {"client_id": "client-force-001", "page_instance_id": "page-force-00001", "page": "销售端 · 运价"}
        registry.heartbeat(identity, payload, "10.0.0.8", 1000)
        command = registry.force_refresh(identity, 1010)
        self.assertEqual(command["affected_pages"], 1)
        delivered = registry.heartbeat(identity, payload, "10.0.0.8", 1020)["force_refresh"]
        self.assertEqual(delivered["command_id"], command["command_id"])
        self.assertNotIn("force_refresh", registry.heartbeat(
            identity, {**payload, "force_refresh_ack": command["command_id"]}, "10.0.0.8", 1030))

    def test_force_refresh_skips_lost_pages(self):
        registry = PresenceRegistry(ttl_seconds=75)
        identity = {"user_id": "usr_sales", "display_name": "销售甲", "role": "sales"}
        active = {"client_id": "client-active-001", "page_instance_id": "page-active-0001", "page": "销售端 · 运价"}
        lost = {"client_id": "client-lost-0001", "page_instance_id": "page-lost-00001", "page": "旧页面"}
        registry.heartbeat(identity, lost, "10.0.0.8", 1000)
        registry.heartbeat(identity, active, "10.0.0.8", 1100)
        command = registry.force_refresh(identity, 1110)
        self.assertEqual(command["affected_pages"], 1)
        self.assertNotIn("_target_keys", command)
        self.assertNotIn("force_refresh", registry.heartbeat(identity, lost, "10.0.0.8", 1120))
        self.assertIn("force_refresh", registry.heartbeat(identity, active, "10.0.0.8", 1120))

    def test_web_version_reads_current_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            page = root / "index.html"
            page.write_text("version-one", encoding="utf-8")
            (root / "app.js").write_text("first-script", encoding="utf-8")
            first = web_page_version(root)
            self.assertEqual(len(first["digest"]), 12)
            self.assertTrue(first["time"])
            self.assertEqual(first["file_count"], 2)
            (root / "app.js").write_text("second-script", encoding="utf-8")
            second = web_page_version(root)
            self.assertNotEqual(first["digest"], second["digest"])


class PresenceHttpTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        db = Path(self.temp.name) / "presence.db"
        connection = manualdb.connect(db)
        try:
            connection.executemany(
                "INSERT INTO operators(user_id,name,display_name,role,active,password_hash) VALUES(?,?,?,?,1,?)",
                [("usr_sales", "sales-one", "销售甲", "sales", "fixture-hash"),
                 ("usr_admin", "admin-one", "管理员甲", "admin", "fixture-hash")],
            )
            for name in ("sales-one", "admin-one"):
                token = "fixture-" + name
                connection.execute(
                    "INSERT INTO auth_sessions(token_hash,operator_name,client_ip,expires_at,created_at) "
                    "VALUES(?,?,?,?,?)",
                    (hashlib.sha256(token.encode()).hexdigest(), name, "127.0.0.1",
                     int(time.time()) + 3600, manualdb.now_cn()),
                )
            connection.commit()
        finally:
            connection.close()
        manual_server.PRESENCE_REGISTRY.clear()
        self.config = dict(manual_server.CFG)
        manual_server.CFG.update(db=str(db), backend="sqlite", token="fixture-agent", center_auth_url="")
        self.server = manual_server.FreightHTTPServer(("127.0.0.1", 0), manual_server.Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:" + str(self.server.server_port)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        manual_server.PRESENCE_REGISTRY.clear()
        manual_server.CFG.update(self.config)
        self.temp.cleanup()

    def request(self, path, token=None, body=None):
        headers = {"Origin": self.base}
        if token:
            headers["Cookie"] = "freight_session=fixture-" + token
        if body is not None:
            headers["Content-Type"] = "application/json"
        request = Request(self.base + path, data=json.dumps(body).encode() if body is not None else None,
                          headers=headers, method="POST" if body is not None else "GET")
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            return error.code, json.load(error)

    def test_heartbeat_is_self_scoped_and_admin_can_list(self):
        self.assertTrue(authorize("POST", PRESENCE_HEARTBEAT_ROUTE, "sales")["ok"])
        self.assertTrue(authorize("POST", PRESENCE_CLOSE_ROUTE, "sales")["ok"])
        self.assertTrue(authorize("GET", PAGE_SESSIONS_ROUTE, "admin")["ok"])
        self.assertTrue(authorize("POST", PAGE_SESSIONS_FORCE_REFRESH_ROUTE, "admin")["ok"])
        self.assertFalse(authorize("GET", PAGE_SESSIONS_ROUTE, "sales")["ok"])
        self.assertFalse(authorize("POST", PAGE_SESSIONS_FORCE_REFRESH_ROUTE, "sales")["ok"])
        self.assertFalse(authorize("POST", PRESENCE_HEARTBEAT_ROUTE, agent=True)["ok"])
        self.assertFalse(authorize("POST", PRESENCE_CLOSE_ROUTE, agent=True)["ok"])

        status, result = self.request(PRESENCE_HEARTBEAT_ROUTE, "sales-one", {
            "client_id": "client-http-00001", "page_instance_id": "page-http-0000001", "page": "销售端 · 运价",
        })
        self.assertEqual(status, 200, result)
        self.assertTrue(result["data"]["connected"])
        status, listing = self.request(PAGE_SESSIONS_ROUTE, "admin-one")
        self.assertEqual(status, 200, listing)
        self.assertEqual(listing["data"]["total_users"], 1)
        self.assertEqual(listing["data"]["sessions"][0]["user_id"], "usr_sales")
        self.assertEqual(listing["data"]["sessions"][0]["page"], "销售端 · 运价")
        self.assertEqual(listing["data"]["sessions"][0]["version_status"], "current")
        self.assertEqual(listing["data"]["sessions"][0]["data_status"], "unknown")
        self.assertGreater(listing["data"]["web_version"]["file_count"], 0)
        version = self.request(CONTENT_VERSION_ROUTE, "sales-one")[1]["data"]
        self.assertEqual(version["web_version"]["digest"], listing["data"]["web_version"]["digest"])
        self.assertEqual(self.request(PRESENCE_HEARTBEAT_ROUTE, "sales-one", {
            "client_id": "client-http-00009", "page_instance_id": "page-http-0000009",
            "page": "旧版本页面", "web_version": "000000000000", "data_signature": "old-data",
        })[0], 200)
        stale_listing = self.request(PAGE_SESSIONS_ROUTE, "admin-one")[1]["data"]["sessions"]
        stale = next(row for row in stale_listing if row["page"] == "旧版本页面")
        self.assertEqual(stale["version_status"], "stale")
        self.assertEqual(stale["data_status"], "stale")
        status, command = self.request(PAGE_SESSIONS_FORCE_REFRESH_ROUTE, "admin-one", {})
        self.assertEqual(status, 200, command)
        self.assertEqual(command["data"]["affected_pages"], 2)
        self.assertEqual(command["data"]["delivery_within_seconds"], 20)
        refreshed = self.request(PRESENCE_HEARTBEAT_ROUTE, "sales-one", {
            "client_id": "client-http-00001", "page_instance_id": "page-http-0000001", "page": "销售端 · 运价",
        })[1]["data"]
        self.assertEqual(refreshed["force_refresh"]["command_id"], command["data"]["command_id"])
        acknowledged = self.request(PRESENCE_HEARTBEAT_ROUTE, "sales-one", {
            "client_id": "client-http-00001", "page_instance_id": "page-http-0000001", "page": "销售端 · 运价",
            "force_refresh_ack": command["data"]["command_id"],
        })[1]["data"]
        self.assertNotIn("force_refresh", acknowledged)
        status, closed = self.request(PRESENCE_CLOSE_ROUTE, "sales-one", {
            "client_id": "client-http-00009", "page_instance_id": "page-http-0000009",
        })
        self.assertEqual(status, 200, closed)
        self.assertEqual(closed["data"]["closed"], True)
        self.assertEqual(self.request(PAGE_SESSIONS_ROUTE, "admin-one")[1]["data"]["total_pages"], 1)
        self.assertEqual(self.request(PAGE_SESSIONS_ROUTE, "sales-one")[0], 403)
        self.assertEqual(self.request(PAGE_SESSIONS_FORCE_REFRESH_ROUTE, "sales-one", {})[0], 403)
        self.assertEqual(self.request(PRESENCE_HEARTBEAT_ROUTE, body={"client_id": "client-anon-0001", "page_instance_id": "page-anon-0000001", "page": "x"})[0], 401)
        self.assertEqual(self.request(PRESENCE_CLOSE_ROUTE, body={"client_id": "client-anon-0001", "page_instance_id": "page-anon-0000001"})[0], 401)
        self.assertEqual(self.request(PRESENCE_HEARTBEAT_ROUTE, "sales-one", {
            "client_id": "client-http-00002", "page_instance_id": "page-http-0000002", "page": "销售端 · 运价", "user_id": "usr_admin",
        })[0], 400)


if __name__ == "__main__":
    unittest.main()
