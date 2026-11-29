import unittest
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import manualdb
from ops import notifications
from services.notifications import action_request, event_fields, page_request, read_request, update_request


class NotificationRequestTests(unittest.TestCase):
    def test_read_request_accepts_subject_and_login_fields(self):
        body = {
            "id": "ntf_read",
            "_actor": "admin@yqn.com",
            "_actor_id": "usr_admin",
            "_actor_display": "Admin",
            "_role": "admin",
            "_center_token": "server-issued-token",
            "_subject_id": "center-user-id",
            "_login_at": "2026-11-25T08:00:00+08:00",
        }
        self.assertEqual(("ntf_read", False), read_request(body))

    def test_read_request_accepts_server_center_token(self):
        body = {
            "id": "ntf_read",
            "_actor": "admin@yqn.com",
            "_actor_id": "usr_admin",
            "_actor_display": "Admin",
            "_role": "admin",
            "_center_token": "server-issued-token",
        }
        self.assertEqual(("ntf_read", False), read_request(body))

    def test_action_request_accepts_server_center_token(self):
        body = {
            "id": "ntf_action",
            "action": "approve",
            "_actor": "admin@yqn.com",
            "_actor_id": "usr_admin",
            "_actor_display": "Admin",
            "_role": "admin",
            "_center_token": "server-issued-token",
        }
        self.assertEqual(("ntf_action", "approve"), action_request(body))

    def test_unknown_client_field_is_still_rejected(self):
        with self.assertRaisesRegex(ValueError, "未知字段"):
            read_request({"id": "ntf_read", "client_field": True})

    def test_page_request_supports_unread_and_read_views(self):
        self.assertEqual((20, 0, "unread"), page_request({"status": "unread"}))
        self.assertEqual((20, 0, "read"), page_request({"status": "read"}))
        self.assertEqual((20, 0, "unread"), page_request({"unread": "1"}))
        self.assertEqual((200, 0, "all"), page_request({"limit": "200"}))
        with self.assertRaisesRegex(ValueError, "分页参数"):
            page_request({"limit": "201"})
        with self.assertRaisesRegex(ValueError, "已读状态"):
            page_request({"status": "unknown"})

    def test_update_request_limits_audience_tag_and_color(self):
        self.assertEqual(
            {"title": "运价查询更新", "summary": "新增功能说明", "audience": "sales", "tag": "功能更新", "color": "teal"},
            update_request({"title": " 运价查询更新 ", "summary": "新增功能说明", "audience": "sales", "tag": " 功能更新 ", "color": "teal"}),
        )
        with self.assertRaisesRegex(ValueError, "范围无效"):
            update_request({"title": "更新", "summary": "正文", "audience": "unknown"})
        with self.assertRaisesRegex(ValueError, "颜色无效"):
            update_request({"title": "更新", "summary": "正文", "color": "unknown"})
        with self.assertRaisesRegex(ValueError, "标签不能超过"):
            update_request({"title": "更新", "summary": "正文", "tag": "标" * 25})
        fields = event_fields({
            "kind": "admin_update", "title": "更新", "summary": "说明" * 400,
            "dedupe_key": "admin-update:test",
        })
        self.assertEqual("说明" * 400, fields["summary"])


class NotificationRetentionTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.connection = manualdb.connect(Path(self.directory.name) / "notifications.sqlite3")

    def tearDown(self):
        self.connection.close()
        self.directory.cleanup()

    def _event(self, index):
        return {
            "actor_name": "测试用户",
            "kind": "user_activity",
            "title": "用户行为",
            "summary": "查询 " + str(index),
            "payload": {"event_type": "sales_search", "pol": "Nansha", "pod": "Buenaventura"},
            "dedupe_key": "retention-" + str(index),
        }

    def test_each_recipient_keeps_only_latest_200_messages(self):
        base = datetime(2026, 1, 1, 8, 0, 0)
        for index in range(205):
            notifications.notify_user(
                self.connection,
                "usr_super",
                self._event(index),
                (base + timedelta(minutes=index)).isoformat(timespec="seconds"),
            )
        notifications.notify_user(
            self.connection,
            "usr_other",
            {**self._event(999), "dedupe_key": "retention-other"},
            base.isoformat(timespec="seconds"),
        )
        self.connection.commit()

        super_count = self.connection.execute(
            "SELECT COUNT(*) FROM account_notifications WHERE recipient_id=?",
            ("usr_super",),
        ).fetchone()[0]
        keys = [row[0] for row in self.connection.execute(
            "SELECT dedupe_key FROM account_notifications WHERE recipient_id=? ORDER BY created_at",
            ("usr_super",),
        )]
        self.assertEqual(200, super_count)
        self.assertEqual("retention-5", keys[0])
        self.assertEqual("retention-204", keys[-1])
        self.assertEqual(1, self.connection.execute(
            "SELECT COUNT(*) FROM account_notifications WHERE recipient_id=?",
            ("usr_other",),
        ).fetchone()[0])

    def test_read_filter_and_replay_permission(self):
        stamp = "2026-01-01T08:00:00+08:00"
        notifications.notify_user(self.connection, "usr_super", self._event(1), stamp)
        notifications.notify_user(self.connection, "usr_super", {
            **self._event(2), "dedupe_key": "retention-2-unread",
        }, stamp)
        self.connection.commit()
        first_id = self.connection.execute(
            "SELECT notification_id FROM account_notifications WHERE dedupe_key='retention-1'"
        ).fetchone()[0]
        notifications.mark_read(self.connection, {"id": first_id, "_actor_id": "usr_super"}, stamp)

        unread = notifications.list_notifications(
            self.connection, {"_actor_id": "usr_super", "_role": "superadmin", "status": "unread"}
        )["data"]
        read_admin = notifications.list_notifications(
            self.connection, {"_actor_id": "usr_super", "_role": "admin", "status": "read"}
        )["data"]
        read_operator = notifications.list_notifications(
            self.connection, {"_actor_id": "usr_super", "_role": "operator", "status": "read"}
        )["data"]
        self.assertEqual(1, unread["total"])
        self.assertTrue(unread["rows"][0]["replayable"])
        self.assertEqual(1, read_admin["total"])
        self.assertTrue(read_admin["rows"][0]["replayable"])
        self.assertEqual(1, read_operator["total"])
        self.assertFalse(read_operator["rows"][0]["replayable"])

    def test_interaction_activity_remains_replayable_for_admins(self):
        notifications.notify_user(self.connection, "usr_super", {
            **self._event(3), "dedupe_key": "interaction-replay",
            "payload": {"event_type": "ui_click", "page": "/#dyn", "tab": "dyn",
                        "component_label": "查看公告"},
        }, "2026-01-01T08:00:00+08:00")
        self.connection.commit()
        rows = notifications.list_notifications(
            self.connection,
            {"_actor_id": "usr_super", "_role": "admin", "status": "unread"},
        )["data"]["rows"]
        self.assertEqual(1, len(rows))
        self.assertTrue(rows[0]["replayable"])

    def test_sales_search_notification_restores_per_source_counts(self):
        stamp = "2026-01-01T08:00:00+08:00"
        event_id = "act_notify_counts"
        self.connection.execute(
            "INSERT INTO user_activity_events(event_id,user_id,role,event_type,event_date,properties_json,result_count,client_ip,client_event_id,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (event_id, "usr_sales", "sales", "sales_search", "2026-01-01",
             '{"pol":"Xingang","pod":"Kolkata","query_id":"q-notify"}', 1, "", "notify-counts", stamp),
        )
        for task_id, kind, items in (
            ("task-company", "company", [{"product": 1}, {"product": 2}]),
            ("task-realtime", "realtime", [{"result": [{}, {}]}, {"result": [{}]}]),
        ):
            self.connection.execute(
                "INSERT INTO company_rate_tasks(task_id,user_id,activity_query_id,kind,query_signature,query_json,status,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                (task_id, "usr_sales", "q-notify", kind, task_id, "{}", "complete", 1, 1),
            )
            self.connection.execute(
                "INSERT INTO company_rate_results(task_id,pair_key,items_json,created_at,expires_at) "
                "VALUES(?,?,?,?,?)",
                (task_id, "pair", __import__("json").dumps(items), 1, 9999999999),
            )
        notifications.notify_user(self.connection, "usr_super", {
            "actor_id": "usr_sales", "actor_name": "销售甲", "kind": "user_activity", "title": "用户行为 · 业务查询",
            "summary": "销售甲 查询 Xingang → Kolkata，返回 1 条",
            "entity_type": "user_activity", "entity_id": event_id,
            "payload": {"event_type": "sales_search", "pol": "Xingang", "pod": "Kolkata", "query_id": "q-notify"},
            "dedupe_key": "notify-counts",
        }, stamp)
        self.connection.commit()
        rows = notifications.list_notifications(
            self.connection,
            {"_actor_id": "usr_super", "_role": "admin", "status": "unread"},
        )["data"]["rows"]
        self.assertEqual(1, len(rows))
        self.assertEqual(
            "销售甲 查询 Xingang → Kolkata，钉钉群聊 1 条 / 内询单 2 条 / 船司线上 3 条，共 6 条",
            rows[0]["summary"],
        )
        self.assertEqual(3, rows[0]["result_counts"]["realtime"]["count"])
        self.assertEqual("usr_sales", rows[0]["actor_id"])

    def test_legacy_api_request_notifications_are_hidden_from_list_and_unread_count(self):
        stamp = "2026-01-01T08:00:00+08:00"
        notifications.notify_user(self.connection, "usr_super", {
            **self._event(4), "dedupe_key": "legacy-api-message",
            "summary": "销售测试 查询运价 · GET /api/rates_grouped · HTTP 200",
            "payload": {"event_type": "api_request", "path": "/api/rates_grouped", "status_code": 200},
        }, stamp)
        notifications.notify_user(self.connection, "usr_super", {
            **self._event(5), "dedupe_key": "readable-activity-message",
            "payload": {"event_type": "ui_click", "page": "/", "component_label": "查询"},
        }, stamp)
        self.connection.commit()
        rows = notifications.list_notifications(
            self.connection,
            {"_actor_id": "usr_super", "_role": "admin", "status": "all"},
        )["data"]["rows"]
        unread = notifications.unread_count(
            self.connection, {"_actor_id": "usr_super", "_role": "admin"},
        )["data"]["count"]
        self.assertEqual(1, len(rows))
        self.assertEqual("查询 5", rows[0]["summary"])
        self.assertNotIn("HTTP", rows[0]["summary"])
        self.assertEqual(1, unread)

    def test_publish_update_targets_active_audience_and_sets_tag_style(self):
        for user_id, name, role, active in (
                ("usr_sales", "销售甲", "sales", 1),
                ("usr_operator", "航管甲", "operator", 1),
                ("usr_disabled", "停用销售", "sales", 0)):
            self.connection.execute(
                "INSERT INTO operators(user_id,name,role,active) VALUES(?,?,?,?)",
                (user_id, name, role, active),
            )
        self.connection.commit()
        result = notifications.publish_update(self.connection, {
            "title": "消息中心更新", "summary": "新增管理员主动通知。",
            "audience": "sales", "tag": "功能更新", "color": "violet",
            "_actor_id": "usr_admin", "_actor_display": "管理员甲",
            "_actor": "admin", "_role": "admin",
        }, "2026-11-11T10:00:00+08:00")
        self.assertTrue(result["ok"])
        self.assertEqual(1, result["data"]["recipient_count"])
        row = self.connection.execute(
            "SELECT recipient_id,kind,actor_name,payload_json FROM account_notifications"
        ).fetchone()
        self.assertEqual("usr_sales", row["recipient_id"])
        self.assertEqual("admin_update", row["kind"])
        self.assertEqual("管理员甲", row["actor_name"])
        self.assertIn('"tag":"功能更新"', row["payload_json"])
        self.assertIn('"color":"violet"', row["payload_json"])


if __name__ == "__main__":
    unittest.main()
