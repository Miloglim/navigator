import json
import tempfile
import unittest
from pathlib import Path

import manualdb
from core.activity_contracts import ACTIVITY_INTERACTIONS_ROUTE
from ops import user_activity
from transport.access_rules import authorize


class InteractionTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.connection = manualdb.connect(Path(self.directory.name) / "interactions.sqlite3")
        self.connection.execute(
            "INSERT INTO operators(user_id,name,display_name,role,active) VALUES(?,?,?,?,?)",
            ("usr_sales", "sales-test", "销售测试", "sales", 1),
        )
        self.connection.commit()
        self.identity = {
            "_actor_id": "usr_sales", "_role": "sales", "_actor_display": "销售测试",
            "_client_ip": "127.0.0.1",
        }

    def tearDown(self):
        self.connection.close()
        self.directory.cleanup()

    def test_authenticated_roles_can_submit_interactions(self):
        for role in ("superadmin", "admin", "operator", "sales"):
            self.assertTrue(authorize("POST", ACTIVITY_INTERACTIONS_ROUTE, role)["ok"])
        self.assertFalse(authorize("POST", ACTIVITY_INTERACTIONS_ROUTE, None)["ok"])

    def test_page_view_click_and_field_change_are_recorded_and_visible_in_timeline(self):
        self.connection.execute(
            "INSERT INTO operators(user_id,name,display_name,role,active) VALUES(?,?,?,?,1)",
            ("usr_admin", "admin-test", "管理员测试", "admin"),
        )
        self.connection.commit()
        body = {
            **self.identity,
            "events": [
                {
                    "event_type": "page_view", "client_event_id": "ui:test:page:0",
                    "page": "/", "component": "page", "component_label": "销售端 · 报价表",
                    "action": "view", "target": "销售端 · 报价表", "metadata": {"tab": "quote"},
                },
                {
                    "event_type": "ui_click", "client_event_id": "ui:test:click:1",
                    "page": "/#quote", "component": "button", "component_label": "复制报价表",
                    "action": "click", "target": "copy-quotation", "metadata": {"tab": "quote"},
                },
                {
                    "event_type": "field_change", "client_event_id": "ui:test:field:2",
                    "page": "/#quote", "component": "quote_editor", "component_label": "运价表",
                    "action": "field_change", "target": "r1:c3", "field_label": "20GP",
                    "before": "$1000", "after": "$1200",
                    "metadata": {"quote_kind": "rates", "quote_row_id": "r1", "quote_column_id": "c3",
                                 "quote_row_label": "Shanghai → Santos · MSK · 40HQ/HC",
                                 "quote_pol": "Shanghai", "quote_pod": "Santos",
                                 "quote_carrier": "MSK", "quote_container": "40HQ/HC",
                                 "quote_source": "company", "quote_item_id": "17",
                                 "quote_item_ids": "17,18", "quote_selection_key": "company-1"},
                },
            ],
        }
        result = user_activity.record_interactions(self.connection, body)
        self.assertEqual({"recorded": 3, "received": 3}, result["data"])
        repeated = user_activity.record_interactions(self.connection, body)
        self.assertEqual(0, repeated["data"]["recorded"])
        notices = [dict(row) for row in self.connection.execute(
            "SELECT title,summary FROM account_notifications "
            "WHERE kind='user_activity' ORDER BY created_at"
        )]
        self.assertEqual(3, len(notices))
        self.assertEqual({"用户行为 · 页面查看", "用户行为 · 点击", "用户行为 · 报价表修改"},
                         {row["title"] for row in notices})
        self.assertTrue(any("打开了 销售端 · 报价表" in row["summary"] for row in notices))
        self.assertTrue(any("在报价表点击了复制报价表" in row["summary"] for row in notices))
        self.assertTrue(any("运价表把“Shanghai → Santos · MSK · 40HQ/HC”的20GP从 $1000 改为 $1200" in row["summary"] for row in notices))

        timeline = user_activity.timeline(self.connection, {
            "days": "7", "limit": "10",
        })["data"]
        self.assertEqual(3, timeline["total"])
        by_action = {row["action"]: row for row in timeline["rows"]}
        self.assertEqual("access", by_action["page_view"]["category"])
        self.assertEqual("销售端 · 报价表", by_action["page_view"]["details"]["component_label"])
        self.assertEqual("复制报价表", by_action["ui_click"]["details"]["component_label"])
        self.assertEqual("$1000", by_action["field_change"]["details"]["before"])
        self.assertEqual("$1200", by_action["field_change"]["details"]["after"])
        self.assertEqual("Shanghai → Santos · MSK · 40HQ/HC",
                         by_action["field_change"]["details"]["quote_row_label"])
        self.assertEqual("17", by_action["field_change"]["details"]["quote_item_id"])
        self.assertEqual("17,18", by_action["field_change"]["details"]["quote_item_ids"])
        interactions = user_activity.timeline(self.connection, {
            "days": "7", "category": "interaction", "limit": "10",
        })["data"]
        self.assertEqual(2, interactions["total"])

    def test_announcement_click_notifies_manager_with_component_label(self):
        self.connection.execute(
            "INSERT INTO operators(user_id,name,display_name,role,active) VALUES(?,?,?,?,1)",
            ("usr_admin", "admin-test", "管理员测试", "admin"),
        )
        self.connection.commit()
        result = user_activity.record_interactions(self.connection, {
            **self.identity,
            "events": [{
                "event_type": "ui_click", "client_event_id": "ui:test:notice:1",
                "page": "/#dyn", "component": "notice_card", "component_label": "查看公告：南美东航线周报",
                "action": "click", "target": "notice-card-1", "metadata": {"tab": "dyn"},
            }],
        })
        self.assertEqual(1, result["data"]["recorded"])
        notice = self.connection.execute(
            "SELECT recipient_id,title,summary,payload_json FROM account_notifications "
            "WHERE kind='user_activity'"
        ).fetchone()
        self.assertEqual("usr_admin", notice["recipient_id"])
        self.assertEqual("用户行为 · 点击", notice["title"])
        self.assertIn("查看公告：南美东航线周报", notice["summary"])
        self.assertIn("在公告点击了", notice["summary"])
        self.assertNotIn("/#dyn", notice["summary"])
        self.assertEqual("ui_click", json.loads(notice["payload_json"])["event_type"])

    def test_rates_page_click_uses_quote_table_label(self):
        self.connection.execute(
            "INSERT INTO operators(user_id,name,display_name,role,active) VALUES(?,?,?,?,1)",
            ("usr_admin", "admin-test", "管理员测试", "admin"),
        )
        self.connection.commit()
        result = user_activity.record_interactions(self.connection, {
            **self.identity,
            "events": [{
                "event_type": "ui_click", "client_event_id": "ui:test:rates-page:1",
                "page": "/", "component": "input", "component_label": "起运港",
                "action": "click", "target": "sf-pol", "metadata": {"tab": "rates"},
            }],
        })
        self.assertEqual(1, result["data"]["recorded"])
        notice = self.connection.execute(
            "SELECT summary FROM account_notifications WHERE kind='user_activity'"
        ).fetchone()
        self.assertIn("在报价表点击了起运港", notice["summary"])
        self.assertNotIn("在运价页点击了", notice["summary"])

    def test_non_quote_field_change_is_recorded_without_message_center_notification(self):
        self.connection.execute(
            "INSERT INTO operators(user_id,name,display_name,role,active) VALUES(?,?,?,?,1)",
            ("usr_admin", "admin-test", "管理员测试", "admin"),
        )
        self.connection.commit()
        result = user_activity.record_interactions(self.connection, {
            **self.identity,
            "events": [{
                "event_type": "field_change", "client_event_id": "ui:test:generic-field:1",
                "page": "/", "component": "input", "component_label": "账号资料",
                "action": "field_change", "target": "display-name", "field_label": "显示名称",
                "before": "旧名字", "after": "新名字", "metadata": {"tab": "account"},
            }],
        })
        self.assertEqual(1, result["data"]["recorded"])
        self.assertEqual(0, self.connection.execute(
            "SELECT COUNT(*) FROM account_notifications WHERE kind='user_activity'"
        ).fetchone()[0])

    def test_interaction_validation_rejects_unknown_fields(self):
        with self.assertRaisesRegex(ValueError, "未允许字段"):
            user_activity.record_interactions(self.connection, {
                **self.identity,
                "events": [{"event_type": "ui_click", "client_event_id": "ui:test:bad", "component": "button",
                            "action": "click", "password": "must-not-store"}],
            })
        with self.assertRaisesRegex(ValueError, "字段名称"):
            user_activity.record_interactions(self.connection, {
                **self.identity,
                "events": [{"event_type": "field_change", "client_event_id": "ui:test:bad-field",
                            "component": "input", "action": "field_change", "before": "a", "after": "b"}],
            })
        with self.assertRaisesRegex(ValueError, "敏感字段"):
            user_activity.record_interactions(self.connection, {
                **self.identity,
                "events": [{"event_type": "field_change", "client_event_id": "ui:test:sensitive",
                            "component": "input", "action": "field_change", "field_label": "password",
                            "before": "old", "after": "new"}],
            })

    def test_missing_rate_report_records_context_and_notifies_admin(self):
        self.connection.execute(
            "INSERT INTO operators(user_id,name,display_name,role,active) VALUES(?,?,?,?,1)",
            ("usr_admin", "admin-test", "管理员测试", "admin"))
        self.connection.commit()
        body = {
            **self.identity,
            "events": [{
                "event_type": "ui_click", "client_event_id": "ui:test:missing-rate:1",
                "page": "/", "component": "sales_missing_rate", "component_label": "报告没查到预期价格",
                "action": "report_missing_rate", "target": "sales-missing-rate-ding",
                "metadata": {"query_id": "query-1", "pol": "Shanghai", "pod": "Jeddah",
                             "carrier": "MSK", "ctype": "40HQ/HC", "global_query": "1"},
            }],
        }
        result = user_activity.record_interactions(self.connection, body)
        self.assertEqual(1, result["data"]["recorded"])
        notice = self.connection.execute(
            "SELECT recipient_id,kind,title,summary,entity_type,payload_json "
            "FROM account_notifications WHERE kind='user_activity'").fetchone()
        payload = json.loads(notice["payload_json"])
        self.assertEqual(("usr_admin", "用户报告未查到预期价格", "user_activity"),
                         (notice["recipient_id"], notice["title"], notice["entity_type"]))
        self.assertIn("起运港 Shanghai", notice["summary"])
        self.assertEqual("sales_search", payload["event_type"])
        self.assertEqual("/api/rates_grouped", payload["endpoint"])
        self.assertEqual("Shanghai", payload["pol"])
        self.assertEqual("Jeddah", payload["pod"])
        self.assertTrue(payload["missing_rate_report"])
        repeated = user_activity.record_interactions(self.connection, body)
        self.assertEqual(0, repeated["data"]["recorded"])
        self.assertEqual(1, self.connection.execute(
            "SELECT COUNT(*) FROM account_notifications WHERE kind='user_activity'").fetchone()[0])


if __name__ == "__main__":
    unittest.main()
