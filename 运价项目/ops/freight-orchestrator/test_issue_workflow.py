import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.request import urlopen

from freight_flow.core.contracts import MAX_ATTEMPTS, PARTIAL_REVIEW, PARTIAL_REVIEW_COMPLETE
from freight_flow.transport.issue_worker import process_one, reconcile
from freight_flow.transport.server import server
from freight_flow.transport.store import Store


SOURCE = {
    'message_id': 'issue-message', 'message_time': '2026-11-11 10:00:00',
    'text': 'test evidence', 'group': {'name': '测试群', 'slug': 'test'},
}


class IssueWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runtime = Path(self.tmp.name)
        self.store = Store(self.runtime / 'control.sqlite3')

    def tearDown(self):
        self.tmp.cleanup()

    def failed_issue(self, error, retryable=False, stage='prepare'):
        run = self.store.enqueue('issue-' + stage, 'message:test', SOURCE,
                                 (stage,), mode='production-message')
        task = self.store.claim('worker')
        with self.store.connect() as db:
            db.execute('UPDATE tasks SET attempt=? WHERE id=?', (MAX_ATTEMPTS, task['id']))
        self.store.finish(task, error=error, retryable=retryable)
        alerts = self.store.quality_state()['quality_alerts']
        self.store.ingest_quality_alerts(alerts)
        issue = self.store.list_issues(limit=1)[0]
        return run, issue

    def partial_timeout_issue(self, pending_ids=None, submission=None):
        run = self.store.enqueue('issue-partial', 'message:partial', SOURCE,
                                 ('prepare', 'extract', 'inventory'), mode='production-message')
        prepare = self.store.claim('worker')
        self.store.finish(prepare, result={'ok': True})
        extract = self.store.claim('worker')
        reason = 'Agent 超时，未完成本阶段'
        self.store.finish_partial(extract, {
            'ok': True,
            'status': PARTIAL_REVIEW_COMPLETE,
            'failed_stage': 'extract',
            'failure_reason': reason,
            'failure_kind': 'technical',
            'records': {'rates': 0},
            'submission': submission,
            'readback': None,
            'pending_ids': pending_ids or [],
        }, reason)
        alerts = self.store.quality_state()['quality_alerts']
        self.store.ingest_quality_alerts(alerts)
        issue = self.store.list_issues(limit=1)[0]
        return run, issue

    def settings(self):
        return {'codex_exe': '', 'model': 'test-model'}

    def test_safe_technical_failure_replays_then_closes(self):
        run, issue = self.failed_issue('network unavailable', retryable=True)
        self.assertEqual(issue['type'], 'technical_failure')

        result = process_one(self.store, self.runtime, self.settings(), invoke=False, replay=True)
        self.assertTrue(result['claimed'])
        self.assertEqual(result['issue']['status'], 'REPLAYING')
        self.assertEqual(self.store.detail(run)['tasks'][0]['status'], 'QUEUED')
        self.assertTrue((self.runtime / 'issues' / issue['id'] / 'packet.json').is_file())

        task = self.store.claim('worker')
        self.store.finish(task, result={'ok': True})
        changed = reconcile(self.store, self.store.quality_state())
        self.assertEqual(changed['changed'][0]['status'], 'CLOSED')
        self.assertEqual(self.store.get_issue(issue['id'])['status'], 'CLOSED')

    def test_business_failure_escalates_without_replay(self):
        run, issue = self.failed_issue('报价未提取任何条目', retryable=False, stage='normalize')
        result = process_one(self.store, self.runtime, self.settings(), invoke=False, replay=True)
        self.assertEqual(result['issue']['status'], 'ESCALATED')
        self.assertEqual(self.store.detail(run)['tasks'][0]['status'], 'FAILED')

    def test_partial_timeout_without_submission_replays_failed_stage(self):
        run, issue = self.partial_timeout_issue()
        self.assertEqual(issue['type'], 'agent_timeout')
        self.assertEqual(issue['stage'], 'extract')

        result = process_one(self.store, self.runtime, self.settings(), invoke=False, replay=True)
        self.assertEqual(result['issue']['status'], 'REPLAYING')
        tasks = self.store.detail(run)['tasks']
        self.assertEqual(tasks[0]['status'], 'SUCCEEDED')
        self.assertEqual(tasks[1]['status'], 'QUEUED')
        self.assertEqual(tasks[2]['status'], 'QUEUED')
        self.assertIsNone(tasks[1]['result'])

    def test_partial_timeout_with_pending_records_escalates(self):
        run, issue = self.partial_timeout_issue(pending_ids=[101], submission={'ok': True})
        self.assertEqual(issue['type'], 'agent_timeout')

        result = process_one(self.store, self.runtime, self.settings(), invoke=False, replay=True)
        self.assertEqual(result['issue']['status'], 'ESCALATED')
        tasks = self.store.detail(run)['tasks']
        self.assertEqual(tasks[1]['status'], PARTIAL_REVIEW)
        self.assertEqual(tasks[2]['status'], 'SKIPPED')

    def test_expired_execution_stall_replays(self):
        run = self.store.enqueue('issue-stall', 'message:stall', SOURCE,
                                 ('extract', 'inventory'), mode='production-message')
        task = self.store.claim('worker')
        with self.store.connect() as db:
            db.execute('UPDATE tasks SET lease_until=? WHERE id=?', (time.time() - 1, task['id']))
        alerts = self.store.quality_state()['quality_alerts']
        self.store.ingest_quality_alerts(alerts)
        issue = self.store.list_issues(limit=1)[0]
        self.assertEqual(issue['type'], 'execution_stall')

        result = process_one(self.store, self.runtime, self.settings(), invoke=False, replay=True)
        self.assertEqual(result['issue']['status'], 'REPLAYING')
        tasks = self.store.detail(run)['tasks']
        self.assertEqual(tasks[0]['status'], 'QUEUED')
        self.assertEqual(tasks[1]['status'], 'QUEUED')

    def test_issue_http_routes_return_ticket_and_timeline(self):
        _, issue = self.failed_issue('network unavailable', retryable=True)
        http = server(self.store, Path(__file__).parent / 'web' / 'index.html', port=0)
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            base = f'http://127.0.0.1:{http.server_port}'
            with urlopen(base + '/api/issues?limit=10') as response:
                payload = __import__('json').load(response)
            self.assertTrue(payload['ok'])
            self.assertEqual(payload['data']['issues'][0]['id'], issue['id'])
            with urlopen(base + '/api/issues/detail?id=' + issue['id']) as response:
                detail = __import__('json').load(response)
            self.assertEqual(detail['data']['events'][0]['action'], 'open')
        finally:
            http.shutdown()
            http.server_close()
            thread.join()

    def test_targeted_claim_only_returns_selected_run(self):
        selected = self.store.enqueue('selected-run', 'message:selected', SOURCE,
                                      ('prepare',), mode='production-message', priority=0)
        self.store.enqueue('other-run', 'message:other', SOURCE,
                           ('prepare',), mode='production-message', priority=100)

        task = self.store.claim('targeted-worker', run_id=selected)

        self.assertEqual(task['run_id'], selected)

    def test_diagnosed_issue_is_reclaimed_after_timeout(self):
        _, issue = self.partial_timeout_issue()
        with self.store.connect() as db:
            db.execute("UPDATE quality_issues SET status='DIAGNOSED', updated=? WHERE id=?",
                       (time.time() - 1000, issue['id']))

        claimed = self.store.claim_issue('worker')

        self.assertEqual(claimed['id'], issue['id'])

    def test_replay_closes_only_after_full_run_done(self):
        _, issue = self.partial_timeout_issue()
        replay = process_one(self.store, self.runtime, self.settings(), invoke=False, replay=True)
        self.assertEqual(replay['issue']['status'], 'REPLAYING')

        extract = self.store.claim('worker')
        self.store.finish(extract, error='覆盖检查失败', retryable=False)

        changed = reconcile(self.store, self.store.quality_state())
        self.assertEqual(changed['changed'][0]['status'], 'ESCALATED')
        self.assertEqual(self.store.get_issue(issue['id'])['status'], 'ESCALATED')


if __name__ == '__main__':
    unittest.main()
