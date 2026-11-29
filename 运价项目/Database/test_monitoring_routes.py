import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from transport.monitoring_routes import load_receipts


class MonitoringReceiptTests(unittest.TestCase):
    def test_current_engine_control_db_projects_group_pull_receipts(self):
        with tempfile.TemporaryDirectory(prefix="monitoring-current-") as directory:
            runtime = Path(directory) / "heartbeat-data"
            orchestrator = runtime / "orchestrator"
            orchestrator.mkdir(parents=True)
            connection = sqlite3.connect(orchestrator / "control.sqlite3")
            try:
                connection.executescript("""
                    CREATE TABLE runs(id TEXT PRIMARY KEY, trigger_key TEXT UNIQUE NOT NULL, lane TEXT NOT NULL,
                                      mode TEXT NOT NULL, created REAL NOT NULL, input TEXT NOT NULL, priority INTEGER NOT NULL DEFAULT 0);
                    CREATE TABLE tasks(id TEXT PRIMARY KEY, run_id TEXT NOT NULL, stage TEXT NOT NULL,
                                       position INTEGER NOT NULL, status TEXT NOT NULL, attempt INTEGER NOT NULL DEFAULT 0,
                                       generation INTEGER NOT NULL DEFAULT 0, owner TEXT, lease_until REAL,
                                       available REAL NOT NULL DEFAULT 0, result TEXT, error TEXT NOT NULL DEFAULT '',
                                       failure_kind TEXT NOT NULL DEFAULT '', recoveries INTEGER NOT NULL DEFAULT 0,
                                       UNIQUE(run_id,stage));
                """)
                batch = {
                    "group": {"slug": "group_a", "name": "测试群 A"},
                    "shard": "A",
                }
                connection.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?)", (
                    "batch-1", "engine:test:A:group_a", "group:group_a", "production-batch",
                    1000.0, json.dumps(batch, ensure_ascii=False), 0,
                ))
                connection.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?)", (
                    "message-1", "source:test", "message:group_a:m1", "production-message",
                    1001.0, json.dumps({"message_id": "m1", "group": batch["group"]}), 0,
                ))
                pull = {"before": "2026-10-26 10:00:00", "envelope": {
                    "count": 3, "messages": [{"text": "raw"}, {"text": "raw"}, {"text": "raw"}]}}
                watermark = {"after": "2026-10-26 10:03:00", "ok": True}
                for task in (
                    ("batch-1-pull", "batch-1", "pull", 1, "SUCCEEDED", json.dumps(pull)),
                    ("batch-1-watermark", "batch-1", "watermark", 2, "SUCCEEDED", json.dumps(watermark)),
                ):
                    connection.execute("INSERT INTO tasks(id,run_id,stage,position,status,result) VALUES(?,?,?,?,?,?)", task)
                connection.commit()
            finally:
                connection.close()
            receipts = load_receipts(runtime)
        self.assertEqual(len(receipts), 1)
        receipt = receipts[0]
        self.assertEqual(receipt["run_id"], "batch-1")
        self.assertEqual(receipt["source"], "orchestrator")
        group = receipt["groups"]["group_a"]
        self.assertEqual(group["group_name"], "测试群 A")
        self.assertEqual(group["returned"], 3)
        self.assertEqual(group["new"], 3)
        self.assertEqual(group["watermark_before"], "2026-10-26 10:00:00")
        self.assertEqual(group["watermark_after"], "2026-10-26 10:03:00")
        self.assertTrue(group["watermark_advanced"])
        self.assertEqual(group["status"], "ok")
        self.assertNotIn("messages", receipt)

    def test_failed_task_marks_group_attention(self):
        with tempfile.TemporaryDirectory(prefix="monitoring-attention-") as directory:
            runtime = Path(directory) / "heartbeat-data"
            orchestrator = runtime / "orchestrator"
            orchestrator.mkdir(parents=True)
            connection = sqlite3.connect(orchestrator / "control.sqlite3")
            try:
                connection.executescript("""
                    CREATE TABLE runs(id TEXT PRIMARY KEY, trigger_key TEXT UNIQUE NOT NULL, lane TEXT NOT NULL,
                                      mode TEXT NOT NULL, created REAL NOT NULL, input TEXT NOT NULL, priority INTEGER NOT NULL DEFAULT 0);
                    CREATE TABLE tasks(id TEXT PRIMARY KEY, run_id TEXT NOT NULL, stage TEXT NOT NULL,
                                       position INTEGER NOT NULL, status TEXT NOT NULL, attempt INTEGER NOT NULL DEFAULT 0,
                                       generation INTEGER NOT NULL DEFAULT 0, owner TEXT, lease_until REAL,
                                       available REAL NOT NULL DEFAULT 0, result TEXT, error TEXT NOT NULL DEFAULT '',
                                       failure_kind TEXT NOT NULL DEFAULT '', recoveries INTEGER NOT NULL DEFAULT 0,
                                       UNIQUE(run_id,stage));
                """)
                input_json = json.dumps({"group": {"slug": "group_b", "name": "测试群 B"}}, ensure_ascii=False)
                connection.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?)", (
                    "batch-2", "engine:test:B:group_b", "group:group_b", "production-batch", 2000.0, input_json, 0,
                ))
                connection.execute("INSERT INTO tasks(id,run_id,stage,position,status,result,error) VALUES(?,?,?,?,?,?,?)", (
                    "task-2", "batch-2", "pull", 1, "FAILED", "", "DWS unavailable",
                ))
                connection.commit()
            finally:
                connection.close()
            receipt = load_receipts(runtime)[0]
        self.assertEqual(receipt["groups"]["group_b"]["status"], "attention")


if __name__ == "__main__":
    unittest.main()
