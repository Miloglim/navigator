"""Source pagination boundaries, using records larger than an entry page."""
import json
import sqlite3
import unittest
import manualdb

LARGE_SOURCE_ROWS = 61
SOURCE_PAGE_SIZE = 1


def verify_whole_group_pages(test, connection):
    for index in range(LARGE_SOURCE_ROWS):
        mid = 'msg//oversized==' if index % 2 else 'oversized'
        payload = json.dumps({'消息ID': mid, '消息原文':'source paging regression', '柜型':'20GP'})
        connection.execute('INSERT INTO pending_records(entry_id,kind,payload,check_status,review_status,created_at) VALUES(?,?,?,?,?,?)',
                           ('paging-large-'+str(index),'rates',payload,'failed' if index == 0 else 'passed','awaiting','2026-09-28 10:00:00'))
    connection.execute('INSERT INTO pending_records(entry_id,kind,payload,check_status,review_status,created_at) VALUES(?,?,?,?,?,?)',
                       ('paging-small','rates',json.dumps({'消息ID':'small'}),'passed','awaiting','2026-09-28 10:00:00'))
    connection.commit()
    snapshot=[dict(r) for r in connection.execute('SELECT id,payload,check_status,review_status FROM pending_records ORDER BY id')]
    pages=[manualdb.list_pending_sources(connection,limit=SOURCE_PAGE_SIZE,offset=offset) for offset in range(2)]
    json.dumps(pages, ensure_ascii=False)
    test.assertEqual([p['total'] for p in pages],[2,2])
    test.assertEqual([p['record_total'] for p in pages],[LARGE_SOURCE_ROWS+1,LARGE_SOURCE_ROWS+1])
    test.assertEqual(sorted(len(p['rows']) for p in pages),[1,LARGE_SOURCE_ROWS])
    keys=[{r['source_key'] for r in p['rows']} for p in pages]
    test.assertFalse(keys[0] & keys[1])
    identities=[{r['entry_id'] for r in p['rows']} for p in pages]
    test.assertFalse(identities[0] & identities[1])
    test.assertEqual(len(identities[0] | identities[1]),LARGE_SOURCE_ROWS+1)
    failed=manualdb.list_pending_sources(connection,check='failed',limit=SOURCE_PAGE_SIZE)
    test.assertEqual(failed['total'],1)
    test.assertEqual(len(failed['rows']),LARGE_SOURCE_ROWS)
    test.assertEqual(sum(r['check_status']=='passed' for r in failed['rows']),LARGE_SOURCE_ROWS-1)
    first_group=manualdb.list_pending_sources(connection,limit=1)
    test.assertEqual(first_group['rows'][0]['source_key'],'oversized')
    test.assertTrue(any(r['check_status']=='failed' for r in first_group['rows']))
    by_id=manualdb.list_pending_sources(connection,id_query='paging-large-0',limit=SOURCE_PAGE_SIZE)
    test.assertEqual(len(by_id['rows']),LARGE_SOURCE_ROWS)
    test.assertEqual(manualdb.list_pending(connection,id_query='paging-large-0')['total'],1)
    row_id=connection.execute(
        "SELECT id FROM pending_records WHERE entry_id='paging-large-0'").fetchone()[0]
    by_row=manualdb.list_pending_sources(connection,id_query=str(row_id),limit=SOURCE_PAGE_SIZE)
    test.assertEqual(len(by_row['rows']),LARGE_SOURCE_ROWS)
    test.assertEqual({r['source_key'] for r in by_row['rows']},{'oversized'})
    by_message=manualdb.list_pending_sources(connection,id_query='组:oversized',limit=SOURCE_PAGE_SIZE)
    test.assertEqual(len(by_message['rows']),LARGE_SOURCE_ROWS)
    test.assertEqual({r['source_key'] for r in by_message['rows']},{'oversized'})
    test.assertEqual([dict(r) for r in connection.execute('SELECT id,payload,check_status,review_status FROM pending_records ORDER BY id')],snapshot)


class PendingSourcePageTests(unittest.TestCase):
    def test_whole_group_pages_sqlite(self):
        connection=sqlite3.connect(':memory:')
        connection.row_factory=sqlite3.Row
        try:
            manualdb.init_schema(connection)
            verify_whole_group_pages(self,connection)
        finally:
            connection.close()

    def test_pending_search_matches_group_or_sender_and_keeps_group_whole(self):
        connection=sqlite3.connect(':memory:')
        connection.row_factory=sqlite3.Row
        try:
            manualdb.init_schema(connection)
            rows=[
                ('frt_group_a','msg-group-a','East China Rates','张航管'),
                ('frt_group_b','msg-group-b','East China Rates','李航管'),
                ('frt_other','msg-other','中东红海','孙丽洁'),
            ]
            for entry_id,mid,group,sender in rows:
                payload=json.dumps({'消息ID':mid,'来源群':group,'发送人':sender,'柜型':'20GP'},ensure_ascii=False)
                connection.execute(
                    'INSERT INTO pending_records(entry_id,kind,payload,check_status,review_status,created_at) '
                    'VALUES(?,?,?,?,?,?)',
                    (entry_id,'rates',payload,'passed','awaiting','2026-11-02 10:00:00'))
            connection.commit()

            by_group=manualdb.list_pending_sources(connection,id_query='east china',limit=10)
            self.assertEqual(2,by_group['total'])
            self.assertEqual({'msg-group-a','msg-group-b'},{row['source_key'] for row in by_group['rows']})
            self.assertEqual(2,by_group['record_total'])

            by_sender=manualdb.list_pending(connection,id_query='孙丽')
            self.assertEqual(1,by_sender['total'])
            self.assertEqual('frt_other',by_sender['rows'][0]['entry_id'])

            by_id=manualdb.list_pending(connection,id_query='frt_group_a')
            self.assertEqual(1,by_id['total'])
        finally:
            connection.close()
