import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import manual_server as server
from test_xlsx_preview import write_minimal_xlsx


class DevSourceFileTests(unittest.TestCase):
    def test_production_auth_status_exposes_source_file_preview(self):
        with patch.dict(server.CFG, {"dev_mode": False, "center_auth_url": ""}), \
                patch.object(server, "active_admin_exists", return_value=True):
            status = server.auth_status(None)
        self.assertTrue(status["features"]["dev_source_files"])

    @staticmethod
    def grouped_result():
        return {"groups": [{"current": {"entry_id": "frt-1", "cab_entry_id": {}}, "history": []}]}

    def test_dev_grouped_sales_quotes_include_message_id_for_source_preview(self):
        class Connection:
            def execute(self, _sql, _args):
                return [{"entry_id": "frt-1", "mid": "msg-test"}]

            def close(self):
                pass

        result = self.grouped_result()
        with patch.object(server, "conn", return_value=Connection()), \
                patch.object(server.manualdb, "get_master", return_value=object()), \
                patch.object(server.manualdb, "query_grouped", return_value=result), \
                patch.object(server.item_feedback, "list_for_entries", return_value={}), \
                patch.object(server, "record_sales_activity_safe"), \
                patch.object(server, "with_images", side_effect=lambda value: value), \
                patch.dict(server.CFG, {"dev_mode": True}):
            response = server.act_grouped("rates", {})
        self.assertEqual("msg-test", response["groups"][0]["current"]["mid"])

    def test_production_grouped_sales_quotes_include_message_id(self):
        class Connection:
            def execute(self, _sql, _args):
                return [{"entry_id": "frt-1", "mid": "msg-test"}]

            def close(self):
                pass

        result = self.grouped_result()
        with patch.object(server, "conn", return_value=Connection()), \
                patch.object(server.manualdb, "get_master", return_value=object()), \
                patch.object(server.manualdb, "query_grouped", return_value=result), \
                patch.object(server.item_feedback, "list_for_entries", return_value={}), \
                patch.object(server, "record_sales_activity_safe"), \
                patch.object(server, "with_images", side_effect=lambda value: value), \
                patch.dict(server.CFG, {"dev_mode": False}):
            response = server.act_grouped("rates", {})
        self.assertEqual("msg-test", response["groups"][0]["current"]["mid"])

    def test_reads_prepare_file_preview_by_message_id(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "Database"
            database.mkdir()
            orchestrator = root / "Skill" / "heartbeat-data" / "orchestrator"
            orchestrator.mkdir(parents=True)
            target = orchestrator / "artifacts" / "run-1" / "files" / "rates.xlsx"
            target.parent.mkdir(parents=True)
            write_minimal_xlsx(target)
            connection = sqlite3.connect(orchestrator / "control.sqlite3")
            try:
                connection.execute(
                    "CREATE TABLE runs(id TEXT PRIMARY KEY,input TEXT NOT NULL,created REAL NOT NULL)"
                )
                connection.execute(
                    "CREATE TABLE tasks(run_id TEXT NOT NULL,stage TEXT NOT NULL,status TEXT NOT NULL,position INTEGER NOT NULL,result TEXT)"
                )
                connection.execute(
                    "INSERT INTO runs VALUES(?,?,?)",
                    ("run-1", json.dumps({"message_id": "msg-test"}), 1),
                )
                connection.execute(
                    "INSERT INTO tasks VALUES(?,?,?,?,?)",
                    ("run-1", "prepare", "SUCCEEDED", 1, json.dumps({
                        "document_files": ["rates.xlsx"],
                        "document_paths": [str(target)],
                        "document_metadata": [{"name": "rates.xlsx", "sheets": [{"name": "SHEET1"}]}],
                        "document_text": "文件: rates.xlsx\nSHEET1\nA1=Qingdao",
                    }, ensure_ascii=False)),
                )
                connection.commit()
            finally:
                connection.close()
            with patch.object(server, "HERE", database), patch.dict(server.CFG, {"dev_mode": True}):
                files = server.dev_source_files("msg-test")
            self.assertEqual(1, len(files))
            self.assertEqual("rates.xlsx", files[0]["name"])
            self.assertEqual(["运价"], files[0]["sheets"])
            self.assertEqual("运价", files[0]["workbook"]["sheets"][0]["name"])
            self.assertIn("A1=Qingdao", files[0]["preview"])

    def test_missing_orchestrator_control_returns_no_files(self):
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(server, "HERE", Path(directory) / "Database"), \
                patch.dict(server.CFG, {"dev_mode": False}):
            self.assertEqual([], server.dev_source_files("msg-test"))


if __name__ == "__main__":
    unittest.main()
