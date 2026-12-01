# -*- coding: utf-8 -*-
"""Tests for the best-effort PostgreSQL write mirror."""
import os
import unittest
from unittest import mock

import postgres_mirror
import postgresdb


class FakeCursor:
    description = None
    rowcount = 1

    def fetchone(self):
        return (1,)

    def fetchall(self):
        return []


class FakeRaw:
    def __init__(self):
        self.closed = False
        self.broken = False
        self.statements = []
        self.committed = False
        self.rolled_back = False

    def execute(self, statement, parameters=()):
        self.statements.append((statement, parameters))
        return FakeCursor()

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


class TableMatchTests(unittest.TestCase):
    def test_table_of_handles_insert_update_delete_and_schema(self):
        self.assertEqual(postgres_mirror.table_of('INSERT INTO freight_items(a) VALUES(?)'), 'freight_items')
        self.assertEqual(postgres_mirror.table_of('UPDATE "freight_items" SET a=?'), 'freight_items')
        self.assertEqual(postgres_mirror.table_of('DELETE FROM navigator.pending_records WHERE id=?'), 'pending_records')
        self.assertEqual(postgres_mirror.table_of('SELECT 1'), '')

    def test_is_mirrorable_uses_whitelist(self):
        with mock.patch.dict(os.environ, {'FREIGHT_MIRROR_DSN': 'postgresql://u:p@h/db',
                                          'FREIGHT_MIRROR_TABLES': 'pending_records,freight_items'}, clear=False):
            self.assertTrue(postgres_mirror.is_mirrorable('INSERT INTO pending_records(id) VALUES(?)'))
            self.assertTrue(postgres_mirror.is_mirrorable('UPDATE freight_items SET a=? WHERE id=?'))
            self.assertFalse(postgres_mirror.is_mirrorable('INSERT INTO sessions(id) VALUES(?)'))
            self.assertFalse(postgres_mirror.is_mirrorable('SELECT 1'))

    def test_disabled_without_dsn(self):
        with mock.patch.dict(os.environ, {'FREIGHT_MIRROR_DSN': ''}, clear=False):
            self.assertFalse(postgres_mirror.is_mirrorable('INSERT INTO freight_items(a) VALUES(?)'))


class ConnectionCaptureTests(unittest.TestCase):
    def setUp(self):
        self.raw = FakeRaw()
        patcher = mock.patch.object(postgresdb.psycopg, 'connect', return_value=self.raw)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_commit_enqueues_only_whitelisted_dml(self):
        with mock.patch.dict(os.environ, {'FREIGHT_MIRROR_DSN': 'postgresql://u:p@h/db',
                                          'FREIGHT_MIRROR_TABLES': 'pending_records,freight_items'}, clear=False):
            connection = postgresdb.Connection('dsn')
            with mock.patch.object(postgres_mirror, 'enqueue') as enqueue:
                connection.execute('INSERT INTO freight_items(a) VALUES(?)', ('v',))
                connection.execute('INSERT INTO sessions(a) VALUES(?)', ('v',))
                connection.execute('SELECT 1')
                connection.commit()
        enqueue.assert_called_once()
        batch = enqueue.call_args[0][0]
        self.assertEqual(len(batch), 1)
        self.assertIn('freight_items', batch[0][0])
        self.assertEqual(batch[0][1], ('v',))
        self.assertIn('%s', batch[0][0])

    def test_rollback_discards_batch(self):
        with mock.patch.dict(os.environ, {'FREIGHT_MIRROR_DSN': 'postgresql://u:p@h/db',
                                          'FREIGHT_MIRROR_TABLES': 'pending_records,freight_items'}, clear=False):
            connection = postgresdb.Connection('dsn')
            with mock.patch.object(postgres_mirror, 'enqueue') as enqueue:
                connection.execute('INSERT INTO freight_items(a) VALUES(?)', ('v',))
                connection.rollback()
                connection.commit()
        enqueue.assert_not_called()


class DuplicateError(Exception):
    def __init__(self, sqlstate):
        self.sqlstate = sqlstate


class MirrorCursor:
    description = None

    def __init__(self, log, fail_statement=None):
        self.log = log
        self.fail_statement = fail_statement

    def execute(self, statement, parameters=()):
        self.log.append(statement)
        if self.fail_statement and statement == self.fail_statement:
            raise DuplicateError('23505')

    def fetchall(self):
        return []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class MirrorConnection:
    def __init__(self, log, fail_statement=None):
        self.log = log
        self.fail_statement = fail_statement
        self.committed = False
        self.rolled_back = False
        self.closed = False

    def cursor(self):
        return MirrorCursor(self.log, self.fail_statement)

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


class DeliveryTests(unittest.TestCase):
    def test_duplicate_key_is_skipped_and_batch_continues(self):
        log = []
        connection = MirrorConnection(log, fail_statement='INSERT INTO freight_items(a) VALUES(%s)')
        writer = postgres_mirror.MirrorWriter.__new__(postgres_mirror.MirrorWriter)
        writer._dsn = 'dsn'
        writer._connect = lambda: connection
        writer._deliver([('INSERT INTO pending_records(id) VALUES(%s)', (1,)),
                         ('INSERT INTO freight_items(a) VALUES(%s)', ('v',))])
        self.assertTrue(connection.committed)
        self.assertFalse(connection.rolled_back)
        self.assertIn('ROLLBACK TO SAVEPOINT mirror_stmt', log)
        self.assertIn('RELEASE SAVEPOINT mirror_stmt', log)


if __name__ == '__main__':
    unittest.main()