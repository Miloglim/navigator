import tempfile
import unittest
from pathlib import Path

import manualdb
from core.contracts import CONTENT_VERSION_ROUTE
from transport.access_rules import authorize


class ContentVersionTests(unittest.TestCase):
    def test_content_version_route_is_available_to_authenticated_roles(self):
        for role in ("superadmin", "admin", "operator", "sales"):
            self.assertTrue(authorize("GET", CONTENT_VERSION_ROUTE, role)["ok"])
        self.assertFalse(authorize("GET", CONTENT_VERSION_ROUTE, None)["ok"])

    def test_counts_and_latest_timestamps(self):
        with tempfile.TemporaryDirectory() as directory:
            connection = manualdb.connect(Path(directory) / "content-version.sqlite3")
            try:
                connection.execute(
                    "INSERT INTO freight_items(entry_id,content_key,record_type,synced_at,message_time,status) VALUES(?,?,?,?,?,?)",
                    ("frt_rate", "key_rate", "rates", "2026-10-28 10:02:00", "2026-10-28 10:00:00", "active"),
                )
                connection.execute(
                    "INSERT INTO freight_items(entry_id,content_key,record_type,synced_at,message_time,status) VALUES(?,?,?,?,?,?)",
                    ("frt_space", "key_space", "space", "2026-10-28 10:03:00", "2026-10-28 10:01:00", "active"),
                )
                connection.commit()
                version = manualdb.content_version(connection)
                self.assertEqual({"rates": 1, "space": 1}, version["counts"])
                self.assertEqual("2026-10-28 10:01:00", version["latest_message"])
                self.assertEqual("2026-10-28 10:03:00", version["latest_synced_at"])
            finally:
                connection.close()


if __name__ == "__main__":
    unittest.main()
