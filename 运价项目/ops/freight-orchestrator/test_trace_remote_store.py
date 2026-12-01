# -*- coding: utf-8 -*-
"""Tests for the production trace intake contract."""
import os
import unittest
from unittest import mock

from freight_flow.transport import trace_remote_store as store


def payload(**overrides):
    body = {
        "client_id": "local-8797",
        "runs": [{"id": "run-1", "trigger_key": "k", "lane": "l", "mode": "m", "created": 1.0,
                  "input": "{}", "priority": 0}],
        "tasks": [{"id": "task-1", "run_id": "run-1", "stage": "extract", "position": 1,
                   "status": "SUCCEEDED", "attempt": 0, "generation": 0, "result": "{}",
                   "error": "", "failure_kind": "", "recoveries": 0}],
        "events": [{"run_id": "run-1", "seq": 1, "at": 1.0, "stage": "extract", "message": "ok"}],
    }
    body.update(overrides)
    return body


class AuthTests(unittest.TestCase):
    def test_missing_token_is_rejected(self):
        with mock.patch.dict(os.environ, {"FREIGHT_TRACE_TOKEN": ""}, clear=False):
            self.assertFalse(store.authorized("Bearer x"))

    def test_wrong_token_is_rejected(self):
        with mock.patch.dict(os.environ, {"FREIGHT_TRACE_TOKEN": "secret"}, clear=False):
            self.assertFalse(store.authorized("Bearer other"))
            self.assertFalse(store.authorized(""))
            self.assertTrue(store.authorized("Bearer secret"))


class ValidationTests(unittest.TestCase):
    def test_accepts_minimal_batch(self):
        batch = store.validate(payload())
        self.assertEqual(batch["client_id"], "local-8797")
        self.assertEqual(len(batch["runs"]), 1)
        self.assertEqual(len(batch["tasks"]), 1)
        self.assertEqual(len(batch["events"]), 1)

    def test_rejects_empty_and_oversized_batch(self):
        with self.assertRaises(ValueError):
            store.validate({})
        events = [{"run_id": "r", "seq": i, "at": 0, "stage": "s", "message": "m"}
                  for i in range(store.MAX_ROWS + 1)]
        with self.assertRaises(ValueError):
            store.validate({"events": events})

    def test_rejects_missing_ids(self):
        with self.assertRaises(ValueError):
            store.validate({"runs": [{"trigger_key": "k"}]})
        with self.assertRaises(ValueError):
            store.validate({"events": [{"seq": 1}]})

    def test_ignores_unknown_fields(self):
        batch = store.validate(payload(extra="ignored",
                                        runs=[{"id": "r", "junk": "x"}]))
        self.assertEqual(set(batch["runs"][0]), set(store.RUN_FIELDS))


if __name__ == '__main__':
    unittest.main()