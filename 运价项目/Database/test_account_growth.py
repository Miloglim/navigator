"""Account growth contract on disposable databases and real HTTP sessions."""
import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import manualdb
import manual_server as server
from ops import account_growth
from core.growth_contracts import (GROWTH_APPROVAL_EVENT, GROWTH_APPROVAL_POINTS,
                                   GROWTH_CORRECTION_EVENT, GROWTH_CORRECTION_POINTS,
                                   GROWTH_DAILY_ACTIVITY_POINTS,
                                   GROWTH_DETAIL_EVENT, GROWTH_DETAIL_POINTS,
                                   GROWTH_DING_EVENT, GROWTH_DING_POINTS,
                                   GROWTH_GROUP_APPROVAL_EVENT, GROWTH_GROUP_APPROVAL_POINTS,
                                   GROWTH_GOVERNANCE_EVENT, GROWTH_GOVERNANCE_POINTS,
                                   GROWTH_REVIEW_EVENT,GROWTH_RESET_EVENT,
                                   GROWTH_REALTIME_POINTS, GROWTH_TUTORIAL_POINTS,
                                   GROWTH_SEARCH_EVENT, GROWTH_SEARCH_POINTS,
                                   GROWTH_SYNC_TABLE)
from services.account_growth import GROWTH_XP_PER_CYCLE, map_legacy_xp, summary
from transport.access_rules import authorize


def seed_outbox_event(connection, user_id, event_id, event_type, subject_key, points,
                      rule_version=2, created_at='2026-09-30T09:00:00+08:00'):
    connection.execute(
        "INSERT INTO account_experience_events(event_id,user_id,event_type,subject_key,points,rule_version,created_at) "
        "VALUES(?,?,?,?,?,?,?)",
        (event_id, user_id, event_type, subject_key, points, rule_version, created_at))
    connection.execute(
        f"INSERT INTO {GROWTH_SYNC_TABLE}(event_id,user_id,status,attempts,created_at) "
        "VALUES(?,?,'pending',0,?)", (event_id, user_id, created_at))
    connection.commit()


def verify_growth(case, connect):
    connection = connect()
    try:
        connection.execute('DELETE FROM account_experience_events')
        connection.execute('DELETE FROM account_growth_sync_outbox')
        connection.execute('DELETE FROM auth_sessions')
        connection.execute('DELETE FROM operators')
        connection.commit()
        for name in ('growth-sales', 'growth-other'):
            manualdb.save_operator(connection, {'name': name, 'role': 'sales',
                                                'password_hash': server.password_hash('fixture-pass')})
    finally:
        connection.close()
    with patch.object(server, 'conn', side_effect=connect):
        http = server.FreightHTTPServer(('127.0.0.1', 0), server.Handler)
        thread = threading.Thread(target=http.serve_forever)
        thread.start()
        base = 'http://127.0.0.1:%d' % http.server_port

        def call(path, body=None, cookie='', headers=None):
            request = urllib.request.Request(base + path,
                data=json.dumps(body).encode() if body is not None else None,
                headers={'Content-Type': 'application/json', 'Cookie': cookie, **(headers or {})})
            try:
                result = urllib.request.urlopen(request, timeout=15)
            except urllib.error.HTTPError as error:
                result = error
            with result:
                return result.status, json.load(result), result.headers

        try:
            case.assertEqual(call('/api/account/growth')[0], 401)
            case.assertEqual(call('/api/account/growth/search', {})[0], 401)
            case.assertEqual(authorize('GET', '/api/account/growth', agent=True)['code'], 'forbidden')
            case.assertEqual(authorize('POST', '/api/account/growth/search', agent=True)['code'], 'forbidden')
            login = call('/api/auth/login', {'name': 'growth-sales', 'password': 'fixture-pass'})
            cookie_header = login[2].get('Set-Cookie') if login[2] is not None else None
            if not cookie_header:
                case.skipTest('本地密码登录已停用，跳过 HTTP 会话用例')
            cookie = cookie_header.split(';')[0]
            other = call('/api/auth/login', {'name': 'growth-other', 'password': 'fixture-pass'})[2]['Set-Cookie'].split(';')[0]
            connection = connect()
            try:
                growth_user_id = connection.execute("SELECT user_id FROM operators WHERE name='growth-sales'").fetchone()[0]
            finally:
                connection.close()
            with patch.dict(server.CFG, {'center_auth_url': 'https://center.example'}, clear=False), \
                    patch.object(server.Handler, '_session', return_value={'name': 'growth-sales', 'user_id': growth_user_id, 'role': 'sales'}), \
                    patch.object(server.Handler, '_center_profile', return_value={'growth': None}), \
                    patch.object(server.Handler, '_sync_growth_center'):
                fallback = call('/api/account/growth', cookie=cookie)[1]
            case.assertEqual(fallback['data']['summary']['total_xp'], 0)
            case.assertEqual(call('/api/account/growth?limit=0', cookie=cookie)[0], 400)
            case.assertEqual(call('/api/account/growth/search', {'user_id': 'someone-else'}, cookie)[0], 400)
            case.assertEqual(call('/api/account/growth/search', {}, cookie,
                                  {'Origin': 'https://external.invalid'})[0], 403)
            case.assertEqual(call('/api/account/growth', cookie=cookie)[1]['data']['summary']['total_xp'], 0)
            with ThreadPoolExecutor(max_workers=5) as executor:
                responses = list(executor.map(lambda _: call('/api/account/growth/search', {}, cookie), range(5)))
            case.assertEqual([status for status, _, _ in responses], [200] * 5)
            case.assertEqual(sum(int(result['data']['awarded']) for _, result, _ in responses), 3)
            case.assertEqual(call('/api/account/growth', cookie=cookie)[1]['data']['summary']['total_xp'], 18)
            case.assertEqual(call('/api/account/growth', cookie=other)[1]['data']['summary']['total_xp'], 0)
            case.assertEqual(call('/api/account/growth/search', {}, cookie)[1]['data']['awarded'], False)
            connection = connect()
            try:
                case.assertEqual(connection.execute('SELECT COUNT(*) FROM account_experience_events').fetchone()[0], 3)
                case.assertEqual(connection.execute("SELECT role FROM operators WHERE name='growth-sales'").fetchone()[0], 'sales')
            finally:
                connection.close()
        finally:
            http.shutdown()
            thread.join(timeout=10)
            http.server_close()


class GrowthTests(unittest.TestCase):
    def test_reset_debit_is_visible_without_reopening_total(self):
        with tempfile.TemporaryDirectory() as directory:
            connection = manualdb.connect(Path(directory) / 'growth.db')
            try:
                connection.execute("INSERT INTO operators(user_id,name,role,active) VALUES('usr_reset','reset','admin',1)")
                stamp = '2026-10-09T09:00:00+08:00'
                account_growth._record(connection,'usr_reset',GROWTH_SEARCH_EVENT,'2026-10-09:1',GROWTH_SEARCH_POINTS,stamp)
                connection.execute(
                    'INSERT INTO account_experience_events(event_id,user_id,event_type,subject_key,points,rule_version,created_at) VALUES(?,?,?,?,?,?,?)',
                    ('xp_reset','usr_reset',GROWTH_RESET_EVENT,'reset',GROWTH_SEARCH_POINTS,2,stamp))
                state = account_growth._read(connection,'usr_reset','2026-10-09',10,0)
                self.assertEqual(state['summary']['total_xp'],0)
                self.assertEqual(state['today_xp'],GROWTH_SEARCH_POINTS)
                result = account_growth._record(connection,'usr_reset',GROWTH_DETAIL_EVENT,'detail:1',1,stamp)
                self.assertEqual(result['points'],1)
                self.assertEqual(account_growth._read(connection,'usr_reset','2026-10-09',10,0)['today_xp'],7)
            finally:
                connection.close()

    def test_projection_and_day_rollover(self):
        self.assertEqual(GROWTH_XP_PER_CYCLE, 960)
        self.assertEqual(summary(79, False)['level'], 1)
        self.assertEqual(summary(80, True)['level'], 2)
        self.assertEqual(summary(GROWTH_XP_PER_CYCLE, False)['cycle'], 2)
        self.assertEqual(summary(GROWTH_XP_PER_CYCLE, False)['level'], 1)
        legacy_admin = summary(map_legacy_xp(3930), False)
        self.assertEqual((legacy_admin['cycle'], legacy_admin['level']), (33, 10))
        with tempfile.TemporaryDirectory() as directory:
            connect = lambda: manualdb.connect(Path(directory) / 'growth.db')
            c = connect()
            try:
                c.execute("INSERT INTO operators(user_id,name,role,active) VALUES('usr_growth','growth','sales',1)")
                c.commit()
            finally:
                c.close()
            session = {'user_id': 'usr_growth'}
            self.assertTrue(account_growth.award_search(connect, session, {}, lambda: '2026-09-30')['data']['awarded'])
            self.assertTrue(account_growth.award_search(connect, session, {}, lambda: '2026-09-30')['data']['awarded'])
            self.assertTrue(account_growth.award_search(connect, session, {}, lambda: '2026-09-30')['data']['awarded'])
            self.assertFalse(account_growth.award_search(connect, session, {}, lambda: '2026-09-30')['data']['awarded'])
            self.assertTrue(account_growth.award_search(connect, session, {}, lambda: '2026-10-01')['data']['awarded'])
            self.assertEqual(account_growth.read(connect, session, {}, lambda: '2026-10-01')['data']['summary']['total_xp'], 24)

    def test_single_approval_award_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            connect = lambda: manualdb.connect(Path(directory) / 'growth.db')
            connection = connect()
            try:
                connection.execute("INSERT INTO operators(user_id,name,role,active) VALUES('usr_growth','growth','operator',1)")
                first = account_growth.award_event(connection, 'usr_growth', GROWTH_APPROVAL_EVENT,
                                                   'pending:1', GROWTH_APPROVAL_POINTS,
                                                   '2026-09-30T09:00:00+08:00')
                self.assertEqual(first['awarded_points'], GROWTH_APPROVAL_POINTS)
                second = account_growth.award_event(connection, 'usr_growth', GROWTH_APPROVAL_EVENT,
                                                    'pending:1', GROWTH_APPROVAL_POINTS,
                                                    '2026-09-30T10:00:00+08:00')
                self.assertEqual(second['awarded_points'], 0)
                third = account_growth.award_event(connection, 'usr_growth', GROWTH_APPROVAL_EVENT,
                                                   'pending:2', GROWTH_APPROVAL_POINTS,
                                                   '2026-09-30T11:00:00+08:00')
                self.assertEqual(third['awarded_points'], GROWTH_APPROVAL_POINTS)
                self.assertEqual(third['today_xp'], GROWTH_APPROVAL_POINTS * 2)
                self.assertIsNone(third['daily_cap'])
                self.assertEqual(connection.execute(
                    'SELECT SUM(points) FROM account_experience_events WHERE user_id=?', ('usr_growth',)).fetchone()[0],
                    GROWTH_APPROVAL_POINTS * 2)
            finally:
                connection.close()

    def test_center_growth_outbox_is_durable_and_marks_sent(self):
        with tempfile.TemporaryDirectory() as directory:
            connection = manualdb.connect(Path(directory) / 'growth.db')
            try:
                connection.execute("INSERT INTO operators(user_id,name,role,active) VALUES('usr_sync','sync','sales',1)")
                seed_outbox_event(connection, 'usr_sync', 'xp_sync', GROWTH_APPROVAL_EVENT,
                                  'pending:sync', GROWTH_APPROVAL_POINTS)
                pending = connection.execute(
                    f"SELECT event_id,status,attempts FROM {GROWTH_SYNC_TABLE}").fetchall()
                self.assertEqual(len(pending), 1)
                self.assertTrue(all(row['status'] == 'pending' and row['attempts'] == 0 for row in pending))
                with patch.object(account_growth.center_auth, 'record_growth_event', return_value={'awarded': True}):
                    self.assertEqual(account_growth.sync_center(connection, 'http://center', 'token', 'usr_sync'), 1)
                sent = connection.execute(
                    f"SELECT status,attempts,sent_at FROM {GROWTH_SYNC_TABLE} ORDER BY event_id").fetchall()
                self.assertTrue(all(row['status'] == 'sent' and row['attempts'] == 1 and row['sent_at'] for row in sent))
            finally:
                connection.close()

    def test_group_approval_award_is_aggregated_and_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            connection = manualdb.connect(Path(directory) / 'growth.db')
            try:
                connection.execute("INSERT INTO operators(user_id,name,role,active) VALUES('usr_bulk','bulk','operator',1)")
                points = 250 * GROWTH_GROUP_APPROVAL_POINTS
                first = account_growth.award_event(
                    connection, 'usr_bulk', GROWTH_GROUP_APPROVAL_EVENT, 'batch:1', points,
                    '2026-09-30T09:00:00+08:00')
                expected = 250 * GROWTH_GROUP_APPROVAL_POINTS
                self.assertEqual(first['awarded_points'], expected)
                second = account_growth.award_event(
                    connection, 'usr_bulk', GROWTH_GROUP_APPROVAL_EVENT, 'batch:1', points,
                    '2026-09-30T10:00:00+08:00')
                self.assertEqual(second['awarded_points'], 0)
                count = connection.execute(
                    'SELECT COUNT(*) FROM account_experience_events WHERE user_id=?',
                    ('usr_bulk',)).fetchone()[0]
                self.assertEqual(count, 1)
            finally:
                connection.close()

    def test_center_growth_outbox_keeps_event_pending_on_center_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            connection = manualdb.connect(Path(directory) / 'growth.db')
            try:
                connection.execute("INSERT INTO operators(user_id,name,role,active) VALUES('usr_sync_fail','sync','sales',1)")
                seed_outbox_event(connection, 'usr_sync_fail', 'xp_fail', GROWTH_APPROVAL_EVENT,
                                  'pending:fail', GROWTH_APPROVAL_POINTS)
                with patch.object(account_growth.center_auth, 'record_growth_event',
                                  side_effect=account_growth.center_auth.CenterAuthError('offline')):
                    self.assertEqual(account_growth.sync_center(connection, 'http://center', 'token', 'usr_sync_fail'), 0)
                pending = connection.execute(
                    f"SELECT status,attempts,last_error,next_attempt_at FROM {GROWTH_SYNC_TABLE} ORDER BY event_id").fetchall()
                self.assertTrue(all(row['status'] == 'pending' for row in pending))
                self.assertEqual([row['attempts'] for row in pending], [1])
                self.assertEqual([row['last_error'] for row in pending if row['attempts'] == 1], ['offline'])
                self.assertTrue(pending[0]['next_attempt_at'])
                with patch.object(account_growth.center_auth, 'record_growth_event') as sender:
                    self.assertEqual(account_growth.sync_center(connection, 'http://center', 'token', 'usr_sync_fail'), 0)
                    sender.assert_not_called()
            finally:
                connection.close()

    def test_center_sync_holds_events_the_center_does_not_support(self):
        with tempfile.TemporaryDirectory() as directory:
            connection = manualdb.connect(Path(directory) / 'growth.db')
            try:
                connection.execute("INSERT INTO operators(user_id,name,role,active) VALUES('usr_hold','hold','sales',1)")
                seed_outbox_event(connection, 'usr_hold', 'xp_v3', GROWTH_APPROVAL_EVENT,
                                  'pending:v3', GROWTH_APPROVAL_POINTS, rule_version=3)
                with patch.object(account_growth.center_auth, 'record_growth_event') as sender:
                    self.assertEqual(account_growth.sync_center(connection, 'http://center', 'token', 'usr_hold'), 0)
                    sender.assert_not_called()
                row = connection.execute(
                    f"SELECT status,last_error FROM {GROWTH_SYNC_TABLE} WHERE event_id='xp_v3'").fetchone()
                self.assertEqual(row['status'], 'held')
                self.assertIn('规则v3', row['last_error'])
            finally:
                connection.close()

    def test_interaction_awards_cap_details_and_dedupe_ding(self):
        with tempfile.TemporaryDirectory() as directory:
            connection = manualdb.connect(Path(directory) / 'growth.db')
            try:
                connection.execute("INSERT INTO operators(user_id,name,role,active) VALUES('usr_ix','ix','sales',1)")
                events = [{'event_type':'ui_click','client_event_id':f'ix:{i}','component':'sales_rate_detail',
                           'action':'open','metadata':{}} for i in range(35)]
                events.append({'event_type':'ui_click','client_event_id':'ix:ding','component':'sales_missing_rate',
                               'action':'report_missing_rate','metadata':{'query_id':'query-1'}})
                events.append({'event_type':'ui_click','client_event_id':'ix:realtime','component':'sales_realtime_query',
                               'action':'submit','metadata':{}})
                events.append({'event_type':'ui_click','client_event_id':'ix:tutorial','component':'tutorial',
                               'action':'complete','metadata':{}})
                first = account_growth.award_interactions(connection, {'_actor_id':'usr_ix','events':events},
                                                          '2026-09-30T09:00:00+08:00')
                self.assertEqual(first['awarded_points'], 30 * GROWTH_DETAIL_POINTS + GROWTH_DING_POINTS
                                 + GROWTH_REALTIME_POINTS + GROWTH_TUTORIAL_POINTS)
                second = account_growth.award_interactions(connection, {'_actor_id':'usr_ix','events':events},
                                                           '2026-09-30T10:00:00+08:00')
                self.assertEqual(second['awarded_points'], 0)
                self.assertEqual(connection.execute(
                    'SELECT COUNT(*) FROM account_experience_events WHERE user_id=? AND event_type=?',
                    ('usr_ix', GROWTH_DETAIL_EVENT)).fetchone()[0], 30)
                self.assertEqual(connection.execute(
                    'SELECT COUNT(*) FROM account_experience_events WHERE user_id=? AND event_type=?',
                    ('usr_ix', GROWTH_DING_EVENT)).fetchone()[0], 1)
            finally:
                connection.close()

    def test_admin_debug_bypasses_search_and_detail_daily_limits(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'growth-admin-debug.db'
            connection = manualdb.connect(path)
            try:
                connection.execute("INSERT INTO operators(user_id,name,role,active) VALUES('usr_admin_debug','admin-debug','admin',1)")
                events = [{'event_type':'ui_click','client_event_id':f'admin:{i}','component':'sales_rate_detail',
                           'action':'open','metadata':{}} for i in range(35)]
                detail_award = account_growth.award_interactions(
                    connection, {'_actor_id':'usr_admin_debug','events':events},
                    '2026-09-30T09:00:00+08:00')
                self.assertEqual(detail_award['awarded_points'], 35 * GROWTH_DETAIL_POINTS)
            finally:
                connection.close()
            connect = lambda: manualdb.connect(path)
            for expected in (6, 12, 18, 24):
                result = account_growth.award_search(
                    connect, {'user_id':'usr_admin_debug'}, {}, today=lambda: '2026-09-30')
                self.assertTrue(result['data']['awarded'])
                self.assertEqual(result['data']['summary']['total_xp'], expected + 35 * GROWTH_DETAIL_POINTS)

    def test_center_sync_caps_legacy_points_and_skips_poison_event(self):
        with tempfile.TemporaryDirectory() as directory:
            connection = manualdb.connect(Path(directory) / 'growth.db')
            try:
                connection.execute("INSERT INTO operators(user_id,name,role,active) VALUES('usr_sync','sync','operator',1)")
                connection.execute(
                    "INSERT INTO account_experience_events(event_id,user_id,event_type,subject_key,points,rule_version,created_at) "
                    "VALUES(?,?,?,?,?,?,?)",
                    ('xp_legacy_gov','usr_sync',GROWTH_GOVERNANCE_EVENT,'2026-09-30',18,2,
                     '2026-09-30T09:00:00+08:00'))
                connection.execute(
                    "INSERT INTO account_experience_events(event_id,user_id,event_type,subject_key,points,rule_version,created_at) "
                    "VALUES(?,?,?,?,?,?,?)",
                    ('xp_poison','usr_sync',GROWTH_REVIEW_EVENT,'2026-09-30',18,2,
                     '2026-09-30T10:00:00+08:00'))
                connection.execute(
                    "INSERT INTO account_experience_events(event_id,user_id,event_type,subject_key,points,rule_version,created_at) "
                    "VALUES(?,?,?,?,?,?,?)",
                    ('xp_good','usr_sync',GROWTH_APPROVAL_EVENT,'pending:1',2,2,
                     '2026-09-30T11:00:00+08:00'))
                connection.execute(
                    f"INSERT INTO {GROWTH_SYNC_TABLE}(event_id,user_id,status,attempts,created_at) "
                    "VALUES(?,?,'pending',0,?),(?,?,'pending',0,?),(?,?,'pending',0,?)",
                    ('xp_legacy_gov','usr_sync','2026-09-30T09:00:00+08:00',
                     'xp_poison','usr_sync','2026-09-30T10:00:00+08:00',
                     'xp_good','usr_sync','2026-09-30T11:00:00+08:00'))
                sent_points = []

                def record(_base, _token, payload):
                    sent_points.append((payload['eventId'], payload['points']))
                    if payload['eventId'] == 'xp_poison':
                        raise account_growth.center_auth.CenterAuthInvalid('单条无效')
                    return {'awarded': True}

                with patch.object(account_growth.center_auth, 'record_growth_event', side_effect=record):
                    self.assertEqual(account_growth.sync_center(connection, 'http://center', 'token', 'usr_sync'), 2)
                self.assertEqual(sent_points, [('xp_legacy_gov', GROWTH_GOVERNANCE_POINTS),
                                               ('xp_poison', 18), ('xp_good', 2)])
                statuses = {row['event_id']: row for row in connection.execute(
                    f"SELECT event_id,status,attempts,last_error FROM {GROWTH_SYNC_TABLE}")}
                self.assertEqual(statuses['xp_legacy_gov']['status'], 'sent')
                self.assertEqual(statuses['xp_poison']['status'], 'invalid')
                self.assertEqual(statuses['xp_poison']['last_error'], '单条无效')
                self.assertEqual(statuses['xp_good']['status'], 'sent')
                self.assertEqual(account_growth.sync_center(connection, 'http://center', 'token', 'usr_sync'), 0)
            finally:
                connection.close()

    def test_growth_center_sync_is_async_and_throttled_per_user(self):
        sent = []
        release = threading.Event()

        class StubConnection:
            def close(self):
                pass

        def slow_sync(_connection, _base, _token, user_id):
            sent.append(user_id)
            release.wait(2)
            return 0

        handler = object.__new__(server.Handler)
        with patch.dict(server.CFG, {'center_auth_url': 'https://center.example'}, clear=False), \
                patch.object(server.Handler, '_center_token', return_value='token'), \
                patch.object(server, 'conn', side_effect=lambda: StubConnection()), \
                patch.object(account_growth, 'sync_center', side_effect=slow_sync):
            server.GROWTH_SYNC_STARTED_AT.pop('usr_async', None)
            started = time.monotonic()
            handler._sync_growth_center({'user_id': 'usr_async'})
            elapsed = time.monotonic() - started
            handler._sync_growth_center({'user_id': 'usr_async'})
            release.set()
        self.assertLess(elapsed, 0.2)
        time.sleep(0.1)
        self.assertEqual(sent, ['usr_async'])

    def test_growth_outbox_stats_and_alerts(self):
        from ops import growth_outbox
        with tempfile.TemporaryDirectory() as directory:
            connection = manualdb.connect(Path(directory) / 'growth.db')
            try:
                connection.execute("INSERT INTO operators(user_id,name,role,active) VALUES('usr_stat','stat','sales',1)")
                seed_outbox_event(connection, 'usr_stat', 'xp_a', GROWTH_APPROVAL_EVENT, 'a', 2,
                                  created_at='2026-09-30T01:00:00+08:00')
                seed_outbox_event(connection, 'usr_stat', 'xp_b', GROWTH_APPROVAL_EVENT, 'b', 2,
                                  created_at='2026-09-30T02:00:00+08:00')
                connection.execute(f"UPDATE {GROWTH_SYNC_TABLE} SET status='held' WHERE event_id='xp_b'")
                connection.commit()
                snapshot = growth_outbox.stats(connection)
                self.assertEqual(snapshot['pending'], 1)
                self.assertEqual(snapshot['held'], 1)
                self.assertEqual(snapshot['oldest_pending_at'], '2026-09-30T01:00:00+08:00')
                self.assertTrue(growth_outbox.alerts({'pending': 250, 'oldest_pending_hours': 3}))
                self.assertFalse(growth_outbox.alerts({'pending': 1, 'oldest_pending_hours': 0.1}))
            finally:
                connection.close()

    def test_sqlite_http(self):
        with tempfile.TemporaryDirectory() as directory:
            verify_growth(self, lambda: manualdb.connect(Path(directory) / 'growth.db'))

    def test_quote_edit_and_interaction_routes_return_scoped_awards(self):
        with tempfile.TemporaryDirectory() as directory:
            connect = lambda: manualdb.connect(Path(directory) / 'growth.db')
            connection = connect()
            try:
                connection.execute("INSERT INTO operators(user_id,name,role,active) VALUES('usr_ui','ui','sales',1)")
                connection.commit()
            finally:
                connection.close()
            with patch.object(server, 'conn', side_effect=connect):
                quote = server.act_activity_quote_usage({
                    '_actor':'ui', '_actor_id':'usr_ui', '_role':'sales',
                    'action':'cell_edited', 'quote_kind':'rates', 'item_count':1, 'field_type':'price'})
                self.assertEqual(quote['growth_award']['awarded_points'], 20)
                quote_again = server.act_activity_quote_usage({
                    '_actor':'ui', '_actor_id':'usr_ui', '_role':'sales',
                    'action':'cell_edited', 'quote_kind':'rates', 'item_count':1, 'field_type':'port'})
                self.assertNotIn('growth_award', quote_again)
                body = {'_actor':'ui','_actor_id':'usr_ui','_role':'sales','_actor_display':'ui','events':[
                    {'event_type':'ui_click','client_event_id':'ui-detail-1','page':'/','component':'sales_rate_detail','component_label':'查看运价详情','action':'open','target':'1-c','metadata':{}},
                    {'event_type':'ui_click','client_event_id':'ui-ding-1','page':'/','component':'sales_missing_rate','component_label':'报告未查到预期价格','action':'report_missing_rate','target':'ding','metadata':{'query_id':'q1'}},
                ]}
                interactions = server.act_activity_interactions(body)
                self.assertEqual(interactions['growth_award']['awarded_points'], 51)
                duplicate = server.act_activity_interactions(body)
                self.assertNotIn('growth_award', duplicate)

    def test_reject_has_no_award_and_verified_single_approval_has_feedback(self):
        with tempfile.TemporaryDirectory() as directory:
            connect = lambda: manualdb.connect(Path(directory) / 'growth.db')
            connection = connect()
            try:
                connection.execute(
                    "INSERT INTO operators(user_id,name,role,active) VALUES('usr_ops','ops-growth','operator',1)")
                cursor = connection.execute(
                    "INSERT INTO pending_records(entry_id,kind,payload,check_status,review_status,created_at) "
                    "VALUES(?,?,?,?,?,?)",
                    ('growth-reject', 'rates', '{}', 'failed', 'awaiting', '2026-09-30 09:00:00'))
                pending_id = cursor.lastrowid
                connection.commit()
            finally:
                connection.close()
            with patch.object(server, 'conn', side_effect=connect):
                result = server.act_pending_reject({
                    'id': pending_id, 'note': '字段需复核', '_actor': 'ops-growth',
                    '_actor_id': 'usr_ops'})
            self.assertTrue(result['ok'])
            self.assertNotIn('growth_award', result)
            connection = connect()
            try:
                growth = server.award_growth_points_safe(
                    connection, {'_actor':'ops-growth','_actor_id':'usr_ops'},
                    GROWTH_APPROVAL_EVENT, 'pending:verified', GROWTH_APPROVAL_POINTS)
            finally:
                connection.close()
            self.assertEqual(growth['awarded_points'], GROWTH_APPROVAL_POINTS)
            self.assertEqual(growth['today_xp'], GROWTH_APPROVAL_POINTS)
            self.assertIn('summary', growth)

    def test_snapshot_includes_growth_and_accepts_older_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            connection = manualdb.connect(Path(directory) / 'growth.db')
            try:
                snapshot = manualdb.export_all(connection)
                self.assertIn('account_experience_events', snapshot)
                snapshot.pop('account_experience_events')
                self.assertIsInstance(manualdb.load_snapshot(connection, snapshot), str)
            finally:
                connection.close()


if __name__ == '__main__':
    unittest.main()
