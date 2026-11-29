"""Source-group pagination for the admin-only space table."""
import sqlite3
import unittest

import manualdb


class SpaceSourceGroupTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(':memory:')
        self.conn.row_factory = sqlite3.Row
        manualdb.init_schema(self.conn)
        self.conn.execute("INSERT INTO chat_groups(name,region,active) VALUES('上海拉美群','华东',1)")
        self.conn.execute("INSERT INTO chat_groups(name,region,active) VALUES('深圳红海群','华南',1)")
        fixtures = [
            ('s1', '上海拉美群', '2026-11-11 15:20:00'),
            ('s2', '上海拉美群', '2026-11-11 15:10:00'),
            ('s3', '深圳红海群', '2026-11-11 14:30:00'),
            ('s4', '', '2026-11-11 13:30:00'),
        ]
        for suffix, group, message_time in fixtures:
            self.conn.execute(
                "INSERT INTO freight_items(entry_id,content_key,record_type,pol,pod,carrier,container_type,"
                "price_usd,source_group,message_time,status,valid_from,valid_to,origin) "
                "VALUES(?,?,'space','Ningbo','Santos','MSC','40HQ/HC',1800,?,?, '当前有效',"
                "'2026-11-01','2099-12-31','test')",
                ('space-source-'+suffix, 'space-source-key-'+suffix, group, message_time))
        self.conn.commit()
        self.master = manualdb.Master(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_pages_by_group_and_keeps_each_group_whole(self):
        first = manualdb.query_space_sources(
            self.conn, self.master, {'status': '当前有效'}, limit=2, offset=0)
        self.assertEqual(first['total'], 4)
        self.assertEqual(first['record_total'], 4)
        self.assertEqual(first['total_groups'], 3)
        self.assertEqual(first['pagination_unit'], 'groups')
        self.assertEqual([group['name'] for group in first['groups']], ['上海拉美群', '深圳红海群'])
        self.assertEqual(first['groups'][0]['region'], '华东')
        self.assertEqual([row['entry_id'] for row in first['groups'][0]['rows']],
                         ['space-source-s1', 'space-source-s2'])

        second = manualdb.query_space_sources(
            self.conn, self.master, {'status': '当前有效'}, limit=2, offset=2)
        self.assertEqual(len(second['groups']), 1)
        self.assertEqual(second['groups'][0]['name'], '未标注来源')
        self.assertEqual(second['groups'][0]['region'], '未归属')

    def test_group_filter_keeps_current_filter_semantics(self):
        result = manualdb.query_space_sources(
            self.conn, self.master, {'status': '当前有效', 'group': '深圳红海群'}, limit=3)
        self.assertEqual(result['total_groups'], 1)
        self.assertEqual(result['record_total'], 1)
        self.assertEqual(result['groups'][0]['rows'][0]['entry_id'], 'space-source-s3')


if __name__ == '__main__':
    unittest.main()
