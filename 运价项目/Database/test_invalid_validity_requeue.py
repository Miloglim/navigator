import json
import tempfile
import unittest
from pathlib import Path

import manualdb
from ops.invalid_validity_requeue import apply_plan, build_plan
from test_port_routes import quote, seed


class InvalidValidityRequeueTests(unittest.TestCase):
    def test_reopens_same_pending_record_without_creating_duplicate(self):
        with tempfile.TemporaryDirectory() as folder:
            connection = manualdb.connect(Path(folder) / "requeue.db")
            try:
                seed(connection)
                master = manualdb.get_master(connection)
                pending_id = manualdb.stage_pending(
                    connection, master, "rates", [quote("Test Lane B")], auto_suggest=False,
                )[0]
                entry_id = connection.execute(
                    "SELECT entry_id FROM pending_records WHERE id=?", (pending_id,)
                ).fetchone()[0]
                approved = manualdb.approve_pending(connection, master, pending_id, reviewed_by="test")
                self.assertTrue(approved["ok"])
                connection.execute("UPDATE freight_items SET valid_to='' WHERE entry_id=?", (entry_id,))
                connection.commit()

                plan = build_plan(connection)
                self.assertEqual(len(plan["to_reopen"]), 1)
                self.assertEqual(plan["to_reopen"][0]["pending"]["id"], pending_id)
                self.assertEqual(apply_plan(connection, plan), 1)
                connection.commit()

                pending = connection.execute(
                    "SELECT review_status,check_status,errors,edit_log FROM pending_records WHERE id=?",
                    (pending_id,),
                ).fetchone()
                self.assertEqual(pending["review_status"], "awaiting")
                self.assertEqual(pending["check_status"], "failed")
                self.assertTrue(any(error["field"] == "有效期止" for error in json.loads(pending["errors"])))
                self.assertEqual(json.loads(pending["edit_log"])[-1]["action"], "validity_reopen")
                self.assertEqual(build_plan(connection)["already_reopened"], 1)

                reopened = quote("Test Lane B")
                fixed = manualdb.update_pending(connection, master, pending_id, {
                    "有效期起": reopened["有效期起"],
                    "有效期止": reopened["有效期止"],
                })
                self.assertEqual(fixed["check_status"], "passed")
                reapproved = manualdb.approve_all_pending(connection, master, reviewed_by="test")
                self.assertTrue(reapproved["ok"])
                self.assertEqual(reapproved["approved"], 1)
                rows = connection.execute(
                    "SELECT valid_from,valid_to FROM freight_items WHERE entry_id=?", (entry_id,)
                ).fetchall()
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["valid_from"], reopened["有效期起"])
                self.assertEqual(rows[0]["valid_to"], reopened["有效期止"])
                state = connection.execute(
                    "SELECT review_status FROM pending_records WHERE id=?", (pending_id,)
                ).fetchone()
                self.assertEqual(state["review_status"], "approved")
            finally:
                connection.close()


if __name__ == "__main__":
    unittest.main()
