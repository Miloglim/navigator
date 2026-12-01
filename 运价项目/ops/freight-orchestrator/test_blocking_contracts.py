# -*- coding: utf-8 -*-
"""单条消息失败不得永久阻塞整群。"""
from __future__ import annotations

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from freight_flow.transport.store import Store


STAGES = ["pull", "fanout", "reconcile", "watermark"]


class BlockingContractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "control.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def set_status(self, run_id, stage, status):
        with self.store.connect() as db:
            db.execute("UPDATE tasks SET status=? WHERE run_id=? AND stage=?", (status, run_id, stage))

    def test_failed_older_run_does_not_block_newer_batch(self):
        first = self.store.enqueue("k1", "group:g", {"group": {"slug": "g"}}, STAGES, mode="production-batch")
        for stage in ("pull", "fanout"):
            self.set_status(first, stage, "SUCCEEDED")
        self.set_status(first, "reconcile", "FAILED")
        self.set_status(first, "watermark", "SKIPPED")
        second = self.store.enqueue("k2", "group:g", {"group": {"slug": "g"}}, STAGES, mode="production-batch")

        task = self.store.claim("worker-1")

        self.assertIsNotNone(task)
        self.assertEqual(task["run_id"], second)
        self.assertEqual(task["stage"], "pull")

    def test_failed_child_does_not_block_parent_reconcile(self):
        parent = self.store.enqueue("k1", "group:g", {"group": {"slug": "g"}}, STAGES, mode="production-batch")
        child = self.store.enqueue("m1", "message:g:m1", {"message_id": "m1"}, ["prepare", "extract"],
                                   mode="production-message")
        with self.store.connect() as db:
            db.execute("INSERT INTO dependencies(parent, child) VALUES(?,?)", (parent, child))
        for stage in ("pull", "fanout"):
            self.set_status(parent, stage, "SUCCEEDED")
        self.set_status(child, "prepare", "SUCCEEDED")
        self.set_status(child, "extract", "FAILED")

        task = self.store.claim("worker-1")

        self.assertIsNotNone(task)
        self.assertEqual(task["run_id"], parent)
        self.assertEqual(task["stage"], "reconcile")

    def test_running_child_still_blocks_parent_reconcile(self):
        parent = self.store.enqueue("k1", "group:g", {"group": {"slug": "g"}}, STAGES, mode="production-batch")
        child = self.store.enqueue("m1", "message:g:m1", {"message_id": "m1"}, ["prepare", "extract"],
                                   mode="production-message")
        with self.store.connect() as db:
            db.execute("INSERT INTO dependencies(parent, child) VALUES(?,?)", (parent, child))
        for stage in ("pull", "fanout"):
            self.set_status(parent, stage, "SUCCEEDED")
        self.set_status(child, "prepare", "SUCCEEDED")

        task = self.store.claim("worker-1")

        self.assertIsNotNone(task)
        self.assertEqual(task["run_id"], child)
        self.assertEqual(task["stage"], "extract")

    def test_stale_lanes_flags_missing_batches_only_in_window(self):
        run_id = self.store.enqueue("k1", "group:g", {"group": {"slug": "g"}}, STAGES, mode="production-batch")
        old = datetime(2026, 11, 30, 8, 0).astimezone().timestamp()
        with self.store.connect() as db:
            db.execute("UPDATE runs SET created=? WHERE id=?", (old, run_id))
        noon = datetime(2026, 11, 30, 12, 0).astimezone().timestamp()
        self.assertEqual([item["lane"] for item in self.store.stale_lanes(now=noon)], ["g"])
        night = datetime(2026, 11, 30, 23, 0).astimezone().timestamp()
        self.assertEqual(self.store.stale_lanes(now=night), [])


if __name__ == "__main__":
    unittest.main()
