# -*- coding: utf-8 -*-
"""Tests for the trace batch intake contract."""
import unittest

from core import trace_batch_contracts as contracts


def payload(**overrides):
    body = {
        "client_id": "local-8797",
        "runs": [{"id": "r", "created": 1.0}],
        "tasks": [{"id": "t", "run_id": "r"}],
        "events": [{"run_id": "r", "seq": 1}],
    }
    body.update(overrides)
    return body


class ContractTests(unittest.TestCase):
    def test_accepts_minimal_batch(self):
        batch = contracts.validate(payload())
        self.assertEqual(batch["client_id"], "local-8797")
        self.assertEqual(len(batch["runs"]), 1)

    def test_rejects_empty_oversized_and_missing_ids(self):
        with self.assertRaises(ValueError):
            contracts.validate({})
        events = [{"run_id": "r", "seq": i} for i in range(contracts.MAX_ROWS + 1)]
        with self.assertRaises(ValueError):
            contracts.validate({"events": events})
        with self.assertRaises(ValueError):
            contracts.validate({"tasks": [{"run_id": "r"}]})
        with self.assertRaises(ValueError):
            contracts.validate({"events": [{"seq": 1}]})

    def test_ignores_unknown_fields(self):
        batch = contracts.validate(payload(runs=[{"id": "r", "junk": "x"}]))
        self.assertEqual(set(batch["runs"][0]), set(contracts.RUN_FIELDS))


if __name__ == '__main__':
    unittest.main()