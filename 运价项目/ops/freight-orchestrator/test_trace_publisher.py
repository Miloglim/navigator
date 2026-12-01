# -*- coding: utf-8 -*-
"""Tests for the local trace publisher (no network, temporary SQLite)."""
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

from freight_flow.transport.trace_publisher import TracePublisher

SCHEMA = """
CREATE TABLE runs(id TEXT PRIMARY KEY, trigger_key TEXT, lane TEXT, mode TEXT, created REAL, input TEXT, priority INTEGER);
CREATE TABLE tasks(id TEXT PRIMARY KEY, run_id TEXT, stage TEXT, position INTEGER, status TEXT,
                   attempt INTEGER, generation INTEGER, result TEXT, error TEXT, failure_kind TEXT, recoveries INTEGER);
CREATE TABLE events(seq INTEGER PRIMARY KEY, run_id TEXT, at REAL, stage TEXT, message TEXT);
"""


class PublisherTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.db = Path(self.dir.name) / 'control.db'
        connection = sqlite3.connect(self.db)
        connection.executescript(SCHEMA)
        connection.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?)",
                           ('run-1', 'k', 'l', 'm', time.time(), '{}', 0))
        connection.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                           ('task-1', 'run-1', 'extract', 1, 'RUNNING', 1, 1, '{}', '', '', 0))
        connection.execute("INSERT INTO events VALUES(?,?,?,?,?)",
                           (1, 'run-1', time.time(), 'extract', 'started'))
        connection.commit()
        connection.close()
        self.calls = []
        self.publisher = TracePublisher(str(self.db), 'http://example/api', 'token', 'test')
        self.publisher._post = lambda payload: (self.calls.append(payload) or True)

    def test_initial_cycle_sends_nothing(self):
        self.publisher.cycle()
        self.assertEqual(self.calls, [])

    def test_changed_task_and_new_event_are_sent(self):
        self.publisher.cycle()
        connection = sqlite3.connect(self.db)
        connection.execute("UPDATE tasks SET status='SUCCEEDED' WHERE id='task-1'")
        connection.execute("INSERT INTO events VALUES(?,?,?,?,?)",
                           (2, 'run-1', time.time(), 'extract', 'done'))
        connection.commit()
        connection.close()
        self.publisher.cycle()
        tasks = [task for payload in self.calls for task in payload['tasks']]
        events = [event for payload in self.calls for event in payload['events']]
        self.assertEqual([task['status'] for task in tasks], ['SUCCEEDED'])
        self.assertEqual([event['seq'] for event in events], [2])
        self.assertEqual([run for payload in self.calls for run in payload['runs']], [])

    def test_failed_post_keeps_watermark(self):
        self.publisher.cycle()
        connection = sqlite3.connect(self.db)
        connection.execute("INSERT INTO events VALUES(?,?,?,?,?)",
                           (2, 'run-1', time.time(), 'extract', 'done'))
        connection.commit()
        connection.close()
        self.publisher._post = lambda payload: False
        self.publisher.cycle()
        self.assertEqual(self.publisher._last_seq, 1)
        self.publisher._post = lambda payload: (self.calls.append(payload) or True)
        self.publisher.cycle()
        self.assertEqual([event['seq'] for event in self.calls[0]['events']], [2])


if __name__ == '__main__':
    unittest.main()