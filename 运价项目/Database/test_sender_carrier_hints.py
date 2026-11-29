import json
import tempfile
import unittest
from pathlib import Path

import manualdb


class SenderCarrierHintsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.connection = manualdb.connect(str(Path(self.temp.name) / "hints.sqlite3"))
        manualdb.init_schema(self.connection)

    def tearDown(self):
        self.connection.close()
        self.temp.cleanup()

    def _pending(self, row_id, group, sender, carrier, message_id, review_status="awaiting"):
        payload = {
            "来源群": group,
            "发送人": sender,
            "船司": carrier,
            "消息ID": message_id,
            "消息时间": "2026-11-09 10:00:00",
        }
        self.connection.execute(
            "INSERT INTO pending_records(entry_id,kind,payload,origin,check_status,review_status,created_at) "
            "VALUES(?,?,?,?,?,?,?)",
            (f"pending-{row_id}", "rates", json.dumps(payload, ensure_ascii=False),
             "agent", "passed", review_status, "2026-11-09 10:00:00"),
        )

    def test_sender_carrier_history_is_grouped_and_deduplicated_by_message(self):
        self._pending(1, "青岛群", "韩琦", "MSK", "msg-1")
        self._pending(2, "青岛群", "韩琦", "MSK", "msg-1", "approved")
        self._pending(3, "青岛群", "韩琦", "CMA", "msg-2", "approved")
        self._pending(4, "青岛群", "韩琦", "", "msg-3")
        self._pending(5, "青岛群", "韩琦", "OOCL", "msg-4", "rejected")
        self._pending(6, "上海群", "韩琦", "ONE", "msg-5")

        result = manualdb.audit_hints(self.connection, groups=["青岛群"])
        carriers = result["sender_carriers"]["韩琦"]
        by_carrier = {item["carrier"]: item for item in carriers}
        self.assertEqual(set(by_carrier), {"MSK", "CMA"})
        self.assertEqual(by_carrier["MSK"]["message_count"], 1)
        self.assertEqual(by_carrier["MSK"]["entry_count"], 2)
        self.assertEqual(by_carrier["CMA"]["message_count"], 1)
        all_by_carrier = {item["carrier"]: item for item in result["sender_carriers_all"]["韩琦"]}
        self.assertEqual(set(all_by_carrier), {"MSK", "CMA", "ONE"})


if __name__ == "__main__":
    unittest.main()
