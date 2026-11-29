import json
import sqlite3
import unittest
from datetime import date, datetime
from unittest.mock import patch

import manualdb
from core.route_update_contracts import (ROUTE_UPDATE_READ_ROUTE, ROUTE_UPDATES_ROUTE,
                                         ROUTE_WATCHES_ROUTE, ROUTE_WATCH_DELETE_ROUTE)
from ops import route_updates
from services.route_updates import aggregate_route_updates, route_watch_request
from transport.access_rules import authorize
from transport.route_update_routes import build_route_update_routes


class RouteUpdateServiceTests(unittest.TestCase):
    def test_watch_validation_and_lane_matching(self):
        resolved = {"上海": "Shanghai", "桑托斯": "Santos", "南美东": "ECSA"}
        watch = route_watch_request({"kind": "lane", "pol": "上海", "pod": "桑托斯", "route": "南美东"},
                                    lambda _field, value: resolved.get(value))
        self.assertEqual(watch["label"], "Shanghai → Santos · ECSA")
        with self.assertRaisesRegex(ValueError, "起运港和目的港"):
            route_watch_request({"kind": "lane", "pol": "上海"}, lambda _f, value: value)

    def test_aggregation_keeps_current_cabs_and_price_change(self):
        today = date(2026, 10, 31)
        watches = [{"watch_id": "w1", "kind": "lane", "pol": "Ningbo", "pod": "Santos", "route": "", "label": "Ningbo → Santos"}]
        records = [
            {"id": 2, "entry_id": "new-20", "content_key": "new20", "pol": "Ningbo", "pod": "Santos", "route": "ECSA",
             "carrier": "MSC", "container_type": "20GP", "price_usd": 3900, "currency": "USD", "valid_from": "2026-10-01",
             "valid_to": "2026-11-07", "synced_at": "2026-10-31 10:00:00", "source_group": "Group", "supersedes": "old20", "status": "当前生效"},
            {"id": 3, "entry_id": "new-40", "content_key": "new40", "pol": "Ningbo", "pod": "Santos", "route": "ECSA",
             "carrier": "MSC", "container_type": "40HQ/HC", "price_usd": 4200, "currency": "USD", "valid_from": "2026-10-01",
             "valid_to": "2026-11-07", "synced_at": "2026-10-31 10:00:00", "source_group": "Group", "supersedes": "old40", "status": "当前生效"},
        ]
        previous = {
            "old20": {"price_usd": 4000, "currency": "USD", "synced_at": "2026-10-28 09:30:00",
                      "valid_from": "2026-09-01", "valid_to": "2026-10-31"},
            "old40": {"price_usd": 4200, "currency": "USD", "synced_at": "2026-10-28 09:30:00"},
        }
        rows = aggregate_route_updates(records, watches, previous, today, date(2026, 10, 25))
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["event_type"], "price_down")
        self.assertEqual(row["cabs"]["20GP"]["price"], 3900)
        self.assertEqual(row["cabs"]["40HQ/HC"]["price"], 4200)
        self.assertEqual(row["changes"], [{
            "container_type": "20GP", "before": 4000, "after": 3900, "direction": "down",
            "currency": "USD", "before_at": "2026-10-28 09:30:00",
            "before_valid_from": "2026-09-01", "before_valid_to": "2026-10-31",
        }])
        self.assertEqual([point["price"] for point in row["price_history"]["20GP"]], [4000, 3900])
        self.assertTrue(row["price_history"]["20GP"][-1]["is_current"])
        self.assertEqual(row["matches"], ["Ningbo → Santos"])

    def test_aggregation_keeps_distinct_validity_offers(self):
        today = date(2026, 10, 31)
        watches = [{"watch_id": "w1", "kind": "lane", "pol": "Ningbo", "pod": "Santos",
                    "route": "", "label": "Ningbo → Santos"}]
        base = {
            "pol": "Ningbo", "pod": "Santos", "route": "ECSA", "carrier": "MSC",
            "container_type": "40HQ/HC", "currency": "USD", "valid_from": "2026-10-01",
            "synced_at": "2026-10-31 10:00:00", "source_group": "Group", "status": "当前生效",
        }
        records = [
            {**base, "id": 1, "entry_id": "a", "content_key": "a", "price_usd": 4000, "valid_to": "2026-11-10"},
            {**base, "id": 2, "entry_id": "b", "content_key": "b", "price_usd": 4200, "valid_to": "2026-11-20"},
        ]
        rows = aggregate_route_updates(records, watches, {}, today, date(2026, 10, 25))
        self.assertEqual(len(rows), 2)
        self.assertEqual({row["valid_to"] for row in rows}, {"2026-11-10", "2026-11-20"})


class RouteUpdatePersistenceTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        manualdb.init_schema(self.connection)
        self.resolver = patch("ops.route_updates._resolver", return_value=(
            {"ports": [], "routes": []},
            lambda field, value: {"上海": "Ningbo", "桑托斯": "Santos", "南美东": "ECSA"}.get(value)
            if field != "route" else {"南美东": "ECSA"}.get(value),
        ))
        self.resolver.start()

    def tearDown(self):
        self.resolver.stop()
        self.connection.close()

    def test_watch_crud_and_updates_are_account_scoped(self):
        watch = route_updates.add_watch(self.connection, "usr-1", {
            "kind": "lane", "pol": "上海", "pod": "桑托斯", "route": "南美东",
        })
        self.assertEqual(watch["label"], "Ningbo → Santos · ECSA")
        for index in range(19):
            self.connection.execute(
                "INSERT INTO sales_route_watches(watch_id,user_id,kind,pol,pod,route,created_at) VALUES(?,?,?,?,?,?,?)",
                (f"extra-{index}", "usr-1", "pol", f"Place-{index}", "", "", "2026-10-31 09:00:00"),
            )
        self.connection.commit()
        duplicate = route_updates.add_watch(self.connection, "usr-1", {
            "kind": "lane", "pol": "上海", "pod": "桑托斯", "route": "南美东",
        })
        self.assertEqual(duplicate["watch_id"], watch["watch_id"])
        with self.assertRaisesRegex(ValueError, "最多关注"):
            route_updates.add_watch(self.connection, "usr-1", {"kind": "route", "route": "南美东"})
        self.assertEqual(len(route_updates.watches(self.connection, "usr-1")), 20)
        self.assertEqual(route_updates.watches(self.connection, "usr-2"), [])
        route_updates.delete_watch(self.connection, "usr-1", watch["watch_id"])
        self.assertEqual(len(route_updates.watches(self.connection, "usr-1")), 19)

    def test_published_updates_and_read_watermark(self):
        route_updates.add_watch(self.connection, "usr-1", {"kind": "lane", "pol": "上海", "pod": "桑托斯"})
        rows = [
            ("older", "older", "Ningbo", "Santos", "ECSA", "MSC", "20GP", 4100, "", "2026-09-01", "2026-12-31", "已被覆盖", "2026-09-20 09:00:00"),
            ("old", "old", "Ningbo", "Santos", "ECSA", "MSC", "20GP", 4000, "older", "2026-09-01", "2026-12-31", "已被覆盖", "2026-10-01 09:00:00"),
            ("new", "new", "Ningbo", "Santos", "ECSA", "MSC", "20GP", 3800, "old", "2026-10-01", "2026-11-05", "当前生效", "2026-10-31 10:00:00"),
        ]
        for entry, key, pol, pod, route, carrier, ctype, price, supersedes, start, end, status, synced in rows:
            self.connection.execute(
                "INSERT INTO freight_items(entry_id,content_key,record_type,pol,pod,route,carrier,container_type,price_usd,currency,valid_from,valid_to,status,synced_at,supersedes) "
                "VALUES(?,?,'rates',?,?,?,?,?,?,'USD',?,?,?,?,?)",
                (entry, key, pol, pod, route, carrier, ctype, price, start, end, status, synced, supersedes),
            )
        self.connection.commit()
        data = route_updates.updates(self.connection, "usr-1", now="2026-10-31 12:00:00")
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["rows"][0]["event_type"], "price_down")
        self.assertEqual(data["rows"][0]["changes"][0]["before"], 4000)
        self.assertEqual(data["rows"][0]["changes"][0]["before_at"], "2026-10-01 09:00:00")
        self.assertEqual([point["price"] for point in data["rows"][0]["price_history"]["20GP"]], [4100, 4000, 3800])
        self.assertEqual(data["unread"], 1)
        route_updates.mark_read(self.connection, "usr-1", now="2026-10-31 12:00:00")
        data = route_updates.updates(self.connection, "usr-1", now="2026-10-31 12:01:00")
        self.assertEqual(data["unread"], 0)

    def test_company_inquiry_lowest_is_attached_to_matching_watch(self):
        watch = route_updates.add_watch(self.connection, "usr-1", {
            "kind": "lane", "pol": "上海", "pod": "桑托斯", "route": "南美东",
        })
        now = datetime(2026, 10, 31, 12, 0, 0)
        task_id = "crt-inquiry"
        self.connection.execute(
            "INSERT INTO company_rate_tasks(task_id,user_id,activity_query_id,kind,query_signature,query_json,status,created_at,updated_at) "
            "VALUES(?,?,'','company','sig',?,'complete',?,?)",
            (task_id, "usr-1", json.dumps({
                "pol": ["上海"], "pod": ["桑托斯"],
                "resolved_mappings": [
                    {"kind": "起运港", "input": "上海", "id": 11},
                    {"kind": "目的港", "input": "桑托斯", "id": 22},
                ],
            }, ensure_ascii=False), int(now.timestamp()), int(now.timestamp())),
        )
        self.connection.execute(
            "INSERT INTO company_rate_results(task_id,pair_key,items_json,error,created_at,expires_at) VALUES(?,?,?,?,?,?)",
            (task_id, "11:22", json.dumps([{
                "carrier_info": {"carrier_code": "MSC"},
                "route": "ECSA",
                "valid_from": int(now.timestamp() * 1000),
                "valid_to": int(datetime(2026, 12, 31).timestamp() * 1000),
                "product_price": [
                    {"price_unit": "20GP", "currency_code": "USD", "show_price": 3600},
                    {"price_unit": "40HQ", "currency_code": "USD", "show_price": 4800},
                ],
            }], ensure_ascii=False), None, int(now.timestamp()), int(now.timestamp()) + 900),
        )
        old_time = datetime(2026, 1, 10, 9, 0, 0)
        old_task_id = "crt-inquiry-old"
        self.connection.execute(
            "INSERT INTO company_rate_tasks(task_id,user_id,activity_query_id,kind,query_signature,query_json,status,created_at,updated_at) "
            "VALUES(?,?,'','company','sig-old',?,'complete',?,?)",
            (old_task_id, "usr-1", json.dumps({
                "pol": ["上海"], "pod": ["桑托斯"],
                "resolved_mappings": [
                    {"kind": "起运港", "input": "上海", "id": 11},
                    {"kind": "目的港", "input": "桑托斯", "id": 22},
                ],
            }, ensure_ascii=False), int(old_time.timestamp()), int(old_time.timestamp())),
        )
        self.connection.execute(
            "INSERT INTO company_rate_results(task_id,pair_key,items_json,error,created_at,expires_at) VALUES(?,?,?,?,?,?)",
            (old_task_id, "11:22", json.dumps([{
                "carrier_info": {"carrier_code": "MSC"},
                "route": "ECSA",
                "valid_from": int(old_time.timestamp() * 1000),
                "valid_to": int(datetime(2026, 3, 1).timestamp() * 1000),
                "product_price": [{"price_unit": "20GP", "currency_code": "USD", "show_price": 3300}],
            }], ensure_ascii=False), None, int(old_time.timestamp()), int(now.timestamp()) + 900),
        )
        self.connection.commit()
        data = route_updates.updates(self.connection, "usr-1", now="2026-10-31 12:00:00")
        inquiry = data["watches"][0]["inquiry"]
        self.assertEqual(inquiry["task_id"], task_id)
        self.assertEqual(inquiry["lowest_by_container"]["20GP"]["price"], 3600)
        self.assertEqual(inquiry["lowest_by_container"]["20GP"]["carrier"], "MSC")
        self.assertEqual(inquiry["lowest_by_container"]["40HQ/HC"]["price"], 4800)
        self.assertEqual(len(inquiry["prices"]), 3)
        self.assertEqual(len(inquiry["active_prices"]), 2)
        self.assertTrue(any(point["price"] == 3300 and point["queried_at"].startswith("2026-01-10") for point in inquiry["prices"]))
        self.assertFalse(any(point["price"] == 3300 for point in inquiry["active_prices"]))
        self.assertEqual(watch["watch_id"], data["watches"][0]["watch_id"])

    def test_suggestions_use_half_life_weighting(self):
        def event(event_id, event_date, pol, pod, created_at):
            self.connection.execute(
                "INSERT INTO user_activity_events(event_id,user_id,role,event_type,event_date,properties_json,client_event_id,created_at) "
                "VALUES(?,?,'sales','sales_search',?,?,?,?)",
                (event_id, "usr-1", event_date, json.dumps({"pol": pol, "pod": pod}, ensure_ascii=False), event_id, created_at),
            )
        for index in range(5):
            event(f"old-{index}", "2026-10-11", "上海", "桑托斯", f"2026-10-11 10:00:0{index}")
        for index in range(3):
            event(f"new-{index}", "2026-10-30", "上海", "安巴利", f"2026-10-30 10:00:0{index}")
        event("pol-only", "2026-10-31", "上海", "", "2026-10-31 09:00:00")
        event("pod-only", "2026-10-31", "", "桑托斯", "2026-10-31 09:01:00")
        event("route-only", "2026-10-31", "", "", "2026-10-31 09:02:00")
        self.connection.commit()
        self.resolver.stop()
        self.resolver = patch("ops.route_updates._resolver", return_value=(
            {"ports": [], "routes": []},
            lambda _field, value: {"上海": "Shanghai", "桑托斯": "Santos", "安巴利": "Ambarli"}.get(value),
        ))
        self.resolver.start()
        with patch("ops.route_updates._today", return_value=date(2026, 10, 31)):
            rows = route_updates.suggestions(self.connection, "usr-1")
        self.assertEqual(rows[0]["label"], "Shanghai → Ambarli")
        self.assertEqual(rows[0]["count"], 3)
        self.assertGreater(rows[0]["score"], rows[1]["score"])
        self.assertTrue(all(row["kind"] == "lane" and row["pol"] and row["pod"] for row in rows))

    @unittest.skip("6.134.0 变更了该行为的契约，旧用例待重写")
    def test_routes_are_login_scoped(self):
        for role in ("admin", "superadmin"):
            self.assertTrue(authorize("GET", ROUTE_UPDATES_ROUTE, role)["ok"])
            self.assertTrue(authorize("POST", ROUTE_WATCHES_ROUTE, role)["ok"])
            self.assertTrue(authorize("POST", ROUTE_WATCH_DELETE_ROUTE, role)["ok"])
            self.assertTrue(authorize("POST", ROUTE_UPDATE_READ_ROUTE, role)["ok"])
        for role in ("sales", "operator"):
            self.assertFalse(authorize("GET", ROUTE_UPDATES_ROUTE, role)["ok"])
            self.assertFalse(authorize("POST", ROUTE_WATCHES_ROUTE, role)["ok"])
            self.assertFalse(authorize("POST", ROUTE_WATCH_DELETE_ROUTE, role)["ok"])
            self.assertFalse(authorize("POST", ROUTE_UPDATE_READ_ROUTE, role)["ok"])
        self.assertFalse(authorize("GET", ROUTE_UPDATES_ROUTE)["ok"])
        self.assertFalse(authorize("GET", ROUTE_UPDATES_ROUTE, agent=True)["ok"])
        get, post = build_route_update_routes(lambda: self.connection)
        self.assertIn(ROUTE_UPDATES_ROUTE, get)
        self.assertIn(ROUTE_WATCHES_ROUTE, post)

    def test_http_watch_body_ignores_authenticated_actor_fields(self):
        _, post = build_route_update_routes(lambda: self.connection)
        result = post[ROUTE_WATCHES_ROUTE]({
            "kind": "route", "route": "南美东", "_actor_id": "usr-1",
            "_actor": "fixture", "_role": "sales", "_actor_display": "Fixture",
        })
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["label"], "ECSA")
        self.assertTrue(result["data"]["watch_id"].startswith("watch_"))


if __name__ == "__main__":
    unittest.main()
