import json
import sqlite3
import unittest

import manualdb as db
from test_port_routes import LANE_A, PORT_A, seed


class CutoffValidityTests(unittest.TestCase):
    def test_cutoff_date_caps_validity(self):
        self.assertEqual(db.cutoff_valid_to('11/03 全天截单', '2026-11-02 16:58:55'), '2026-11-03')
        self.assertEqual(db.cutoff_valid_to('3号 全天截单', '2026-11-02 16:58:55'), '2026-11-03')
        self.assertEqual(db.cutoff_valid_to('11月3号全天截港', '2026-10-30 10:00:00'), '2026-11-03')

    def test_pending_payload_ends_on_cutoff_before_etd(self):
        conn = sqlite3.connect(':memory:')
        conn.row_factory = sqlite3.Row
        try:
            db.init_schema(conn)
            seed(conn)
            master = db.get_master(conn)
            record = {
                '来源群': 'cutoff-test', '发送人': 'Alice', '发送人ID': 'cutoff-alice',
                '消息ID': 'cutoff-message', '消息时间': '2026-11-02 16:58:55',
                '消息原文': '11.7 SHANGHAI-IST 一高 4150 3号 全天截单 亏舱费 200USD',
                '起运港': 'Test Port Route Origin', '目的港': PORT_A, '船司': 'TESTPR',
                '航线': LANE_A, '柜型': '40HQ/HC', '海运费USD': '4150',
                '船期截关': '11/03 全天截单', '船期ETD': '2026-11-07',
                '有效期起': '2026-11-02', '有效期止': '2026-11-07',
            }
            ids = db.stage_pending(conn, master, 'rates', [record], auto_suggest=False)
            row = conn.execute('SELECT payload FROM pending_records WHERE id=?', (ids[0],)).fetchone()
            payload = json.loads(row['payload'])
            self.assertEqual(payload['有效期止'], '2026-11-03')
            self.assertEqual(payload['船期ETD'], '2026-11-07')
        finally:
            conn.close()
            db.invalidate_master()


if __name__ == '__main__':
    unittest.main()
