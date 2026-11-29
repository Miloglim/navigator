"""Live revision broker and authenticated snapshot endpoint tests."""
import hashlib
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import manual_server
import manualdb
from core.live_update_contracts import LIVE_REVISION_ROUTE
from ops.live_updates import LiveRevisionBroker
from transport.access_rules import authorize


def _insert_notification(connection, notification_id, recipient_id, created_at, read_at=None):
    connection.execute(
        "INSERT INTO account_notifications(notification_id,recipient_id,actor_id,actor_name,kind,title,summary,"
        "entity_type,entity_id,payload_json,read_at,created_at,dedupe_key) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (notification_id, recipient_id, "actor", "发送人", "fixture", "测试消息", "测试摘要",
         "fixture", notification_id, "{}", read_at, created_at, notification_id),
    )


class LiveRevisionBrokerTests(unittest.TestCase):
    def test_snapshots_are_scoped_and_change_after_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "live-revisions.sqlite3"
            connection = manualdb.connect(database)
            try:
                connection.execute(
                    "INSERT INTO pending_records(entry_id,kind,payload,check_status,review_status,created_at) "
                    "VALUES(?,?,?,?,?,?)",
                    ("frt_live_1", "rates", "{}", "passed", "awaiting", "2026-10-31 10:00:00"),
                )
                _insert_notification(connection, "ntf_1", "usr_admin", "2026-10-31 10:00:00")
                connection.commit()
            finally:
                connection.close()

            warnings = []
            broker = LiveRevisionBroker(
                lambda: manualdb.connect(database),
                lambda level, message: warnings.append((level, message)),
                poll_seconds=60,
            )
            try:
                broker.refresh_now()
                admin = broker.snapshot("admin", "usr_admin")
                sales = broker.snapshot("sales", "usr_sales")
                self.assertEqual(admin["pending"]["awaiting_count"], 1)
                self.assertEqual(admin["notifications"]["unread_count"], 1)
                self.assertIsNone(sales["pending"])
                self.assertEqual(sales["notifications"]["unread_count"], 0)

                connection = manualdb.connect(database)
                try:
                    _insert_notification(connection, "ntf_2", "usr_admin", "2026-10-31 10:01:00")
                    connection.commit()
                finally:
                    connection.close()
                broker.refresh_now()
                updated = broker.snapshot("admin", "usr_admin")
                self.assertEqual(updated["notifications"]["unread_count"], 2)
                self.assertNotEqual(updated["notifications"]["revision"], admin["notifications"]["revision"])
                self.assertEqual(updated["pending"]["revision"], admin["pending"]["revision"])
            finally:
                broker.stop()
            self.assertEqual(warnings, [])


class LiveRevisionHttpTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        database = Path(self.temp.name) / "live-revisions-http.sqlite3"
        self.database = database
        connection = manualdb.connect(database)
        try:
            connection.executemany(
                "INSERT INTO operators(user_id,name,display_name,role,active,password_hash) VALUES(?,?,?,?,1,?)",
                [("usr_admin", "admin-live", "管理员", "admin", "fixture-hash"),
                 ("usr_sales", "sales-live", "销售", "sales", "fixture-hash")],
            )
            for name in ("admin-live", "sales-live"):
                token = "fixture-" + name
                connection.execute(
                    "INSERT INTO auth_sessions(token_hash,operator_name,client_ip,expires_at,created_at) "
                    "VALUES(?,?,?,?,?)",
                    (hashlib.sha256(token.encode()).hexdigest(), name, "127.0.0.1",
                     int(time.time()) + 3600, manualdb.now_cn()),
                )
            connection.execute(
                "INSERT INTO pending_records(entry_id,kind,payload,check_status,review_status,created_at) "
                "VALUES(?,?,?,?,?,?)",
                ("frt_live_http", "rates", "{}", "passed", "awaiting", "2026-10-31 10:00:00"),
            )
            _insert_notification(connection, "ntf_http", "usr_admin", "2026-10-31 10:00:00")
            connection.commit()
        finally:
            connection.close()

        self.config = dict(manual_server.CFG)
        manual_server.CFG.update(db=str(database), backend="sqlite", token="fixture-agent", center_auth_url="")
        self.server = manual_server.FreightHTTPServer(("127.0.0.1", 0), manual_server.Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:" + str(self.server.server_port)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        manual_server.CFG.update(self.config)
        self.temp.cleanup()

    def test_route_is_authenticated_and_returns_fresh_revisions(self):
        self.assertTrue(authorize("GET", LIVE_REVISION_ROUTE, "sales")["ok"])
        self.assertTrue(authorize("GET", LIVE_REVISION_ROUTE, "admin")["ok"])
        self.assertFalse(authorize("GET", LIVE_REVISION_ROUTE, None)["ok"])
        self.assertFalse(authorize("GET", LIVE_REVISION_ROUTE, agent=True)["ok"])

        anonymous = Request(self.base + LIVE_REVISION_ROUTE)
        with self.assertRaises(HTTPError) as raised:
            urlopen(anonymous, timeout=5)
        self.assertEqual(raised.exception.code, 401)

        authenticated = Request(self.base + LIVE_REVISION_ROUTE,
                                headers={"Cookie": "freight_session=fixture-admin-live"})
        with urlopen(authenticated, timeout=5) as response:
            self.assertEqual(response.status, 200)
            self.assertIn("application/json", response.headers.get("Content-Type", ""))
            payload = json.load(response)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["data"]["pending"]["awaiting_count"], 1)
        self.assertEqual(payload["data"]["notifications"]["unread_count"], 1)

        connection = manualdb.connect(self.database)
        try:
            _insert_notification(connection, "ntf_http_2", "usr_admin", "2026-10-31 10:01:00")
            connection.commit()
        finally:
            connection.close()
        self.server.live_revisions.refresh_now()

        with urlopen(authenticated, timeout=5) as response:
            updated = json.load(response)
        self.assertEqual(updated["data"]["notifications"]["unread_count"], 2)
        self.assertNotEqual(updated["data"]["notifications"]["revision"],
                            payload["data"]["notifications"]["revision"])


if __name__ == "__main__":
    unittest.main()
