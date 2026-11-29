import json
import unittest
import tempfile
from pathlib import Path

import manualdb
from services.validity import validation_errors
from test_port_routes import quote, seed


class ValidityTests(unittest.TestCase):
    def test_complete_inclusive_interval_is_valid(self):
        self.assertEqual(validation_errors({"有效期起": "2026-10-27", "有效期止": "2026-10-27"}), [])

    def test_both_bounds_are_required(self):
        self.assertEqual([error["field"] for error in validation_errors({})], ["有效期起", "有效期止"])
        self.assertEqual([error["field"] for error in validation_errors({"有效期起": "2026-10-27"})], ["有效期止"])
        self.assertEqual([error["field"] for error in validation_errors({"有效期止": "2026-10-31"})], ["有效期起"])

    def test_invalid_calendar_date_is_rejected(self):
        errors = validation_errors({"有效期起": "2026-02-30", "有效期止": "2026-03-01"})
        self.assertTrue(any(error["field"] == "有效期起" and "ISO" in error["msg"] for error in errors))

    def test_reversed_interval_is_rejected(self):
        errors = validation_errors({"有效期起": "2026-11-02", "有效期止": "2026-11-01"})
        self.assertTrue(any(error["field"] == "有效期" and "不得晚于" in error["msg"] for error in errors))

    def test_ledger_validation_and_staging_reject_incomplete_window(self):
        with tempfile.TemporaryDirectory() as folder:
            connection = manualdb.connect(Path(folder) / "validity.db")
            try:
                seed(connection)
                master = manualdb.get_master(connection)
                record = quote()
                record["有效期止"] = ""
                validation = manualdb.validate_record(connection, master, "rates", record)
                self.assertFalse(validation["ok"])
                self.assertTrue(any(error["field"] == "有效期止" for error in validation["errors"]))
                pending_id = manualdb.stage_pending(
                    connection, master, "rates", [record], auto_suggest=False,
                )[0]
                staged = connection.execute(
                    "SELECT check_status,errors FROM pending_records WHERE id=?", (pending_id,),
                ).fetchone()
                self.assertEqual(staged["check_status"], "failed")
                self.assertTrue(any(error["field"] == "有效期止" for error in json.loads(staged["errors"])))
                approved = manualdb.approve_pending(connection, master, pending_id, reviewed_by="test")
                self.assertFalse(approved["ok"])
                self.assertIn("校验未通过", approved["error"])
            finally:
                connection.close()


if __name__ == "__main__":
    unittest.main()
