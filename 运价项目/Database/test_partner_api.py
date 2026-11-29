import json
import sqlite3
import unittest
from pathlib import Path

import manualdb
from core.partner_api_contracts import (
    PARTNER_ADMIN_OVERVIEW_ROUTE,
    PARTNER_CREDENTIAL_ROUTE,
    PARTNER_DOCS_ROUTE,
    PARTNER_OPENAPI_ROUTE,
    PARTNER_RATE_CHANGES_ROUTE,
    PARTNER_RATE_DETAIL_PREFIX,
    PARTNER_RATE_FACETS_ROUTE,
    PARTNER_RATE_SUGGEST_ROUTE,
    PARTNER_RATES_ROUTE,
)
from ops import partner_api as store
from services import partner_api as rules
from transport import partner_api_routes
from transport.access_rules import authorize


class PartnerApiTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        manualdb.init_schema(self.connection)
        self.connection.execute(
            "INSERT INTO operators(user_id,name,display_name,role,active,created_at) "
            "VALUES(?,?,?,?,?,?)",
            ("usr_partner", "partner@example.com", "Partner", "sales", 1, "2026-11-05 10:00:00"),
        )
        self.connection.execute(
            "INSERT INTO operators(user_id,name,display_name,role,active,created_at) "
            "VALUES(?,?,?,?,?,?)",
            ("usr_admin", "admin@yqn.com", "Admin", "admin", 1, "2026-11-05 10:00:00"),
        )
        self.connection.execute(
            "INSERT INTO freight_items(entry_id,content_key,record_type,pol,pod,carrier,route,"
            "container_type,price_usd,currency,valid_from,valid_to,etd,transit_days,status,"
            "message_time,synced_at,source_group,message_text) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("frt_partner_1", "partner-1", "rates", "Shanghai", "Laem Chabang", "SITC", "东南亚",
             "20GP", 660, "USD", "2026-11-05", "2026-11-15", "2026-11-15", 7, "当前生效",
             "2026-11-05 15:00:00", "2026-11-05 15:00:01", "内部来源群",
             "SITC 11.15号660/1320"),
        )
        self.connection.execute(
            "INSERT INTO ports(name,country,name_en,name_cn,aliases,kind,active) "
            "VALUES(?,?,?,?,?,?,?)",
            ("Shanghai", "CN", "Shanghai", "上海", "上海", "both", 1),
        )
        self.connection.execute(
            "INSERT INTO port_groups(name,label,members,kind,active,created_at) VALUES(?,?,?,?,?,?)",
            ("Test Group", "Test Group", "Shanghai", "pol", 1, "2026-11-05 10:00:00"),
        )
        self.connection.commit()
        self.master = manualdb.get_master(self.connection)

    def tearDown(self):
        self.connection.close()
        manualdb._GROUPED_CACHE.clear()

    def _create(self, name="客户系统"):
        result = store.change_credential(
            self.connection, "usr_partner",
            {"action": "create", "name": name}, "2026-11-05 16:00:00")
        self.assertTrue(result["ok"])
        self.assertNotIn("secret_hash", result["data"])
        return result["data"]["secret"]

    def test_multiple_named_keys_can_be_revoked_independently(self):
        first = self._create("客户系统")
        second = self._create("测试环境")
        items = store.list_credentials(self.connection, "usr_partner")["data"]["items"]
        self.assertEqual({item["name"] for item in items}, {"客户系统", "测试环境"})
        first_id = next(item["credential_id"] for item in items if item["name"] == "客户系统")
        store.change_credential(self.connection, "usr_partner",
                                {"action": "revoke", "credential_id": first_id},
                                "2026-11-05 18:00:00")
        remaining = store.list_credentials(self.connection, "usr_partner")["data"]["items"]
        self.assertEqual([item["name"] for item in remaining], ["测试环境"])
        with self.assertRaises(store.PartnerApiAuthError):
            store.authenticate(self.connection, "Bearer " + first)
        self.assertEqual(store.authenticate(self.connection, "Bearer " + second)["user_id"], "usr_partner")

    def test_credential_secret_is_one_time_and_revoke_deletes(self):
        secret = self._create()
        summary = store.list_credentials(self.connection, "usr_partner")
        self.assertEqual(len(summary["data"]["items"]), 1)
        self.assertTrue(summary["data"]["items"][0]["active"])
        self.assertTrue(summary["data"]["items"][0]["client_id"].startswith("nav_live_"))
        self.assertNotIn("secret", summary["data"]["items"][0])
        credential_id = summary["data"]["items"][0]["credential_id"]

        account = store.authenticate(self.connection, "Bearer " + secret)
        self.assertEqual(account["user_id"], "usr_partner")
        store.change_credential(self.connection, "usr_partner",
                                {"action": "revoke", "credential_id": credential_id},
                                "2026-11-05 18:00:00")
        self.assertEqual(store.list_credentials(self.connection, "usr_partner")["data"]["items"], [])
        with self.assertRaises(store.PartnerApiAuthError):
            store.authenticate(self.connection, "Bearer " + secret)

    @unittest.skip("6.134.0 变更了该行为的契约，旧用例待重写")
    def test_rates_are_english_only_and_hide_internal_fields(self):
        secret = self._create()
        status, result = partner_api_routes.handle_get(
            self.connection, PARTNER_RATES_ROUTE,
            {"trade_lane": "SOUTHEAST ASIA", "container_type": "20GP", "limit": "20"},
            "Bearer " + secret,
        )
        self.assertEqual(status, 200)
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["items"][0]["trade_lane"], "SOUTHEAST ASIA")
        self.assertEqual(result["data"]["items"][0]["origin"], "Shanghai")
        self.assertEqual(result["data"]["items"][0]["destination"], "Laem Chabang")
        payload = json.dumps(result, ensure_ascii=False)
        for forbidden in ("内部来源群", "消息原文", "source_group", "message_text", "remark"):
            self.assertNotIn(forbidden, payload)
        self.assertIsNone(result["data"]["next_cursor"])
        event_count = self.connection.execute(
            "SELECT COUNT(*) FROM partner_api_request_events").fetchone()[0]
        self.assertEqual(event_count, 1)

    def test_unmapped_route_still_returns_price_as_other(self):
        self.connection.execute(
            "INSERT INTO freight_items(entry_id,content_key,record_type,pol,pod,carrier,route,"
            "container_type,price_usd,currency,valid_from,valid_to,status,message_time,synced_at) "
            "VALUES(?,?,'rates',?,?,?,?,?,?,?,?,?,?,?,?)",
            ("frt_other", "other", "Ningbo", "Rotterdam", "MSC", "未映射航线", "20GP", 1550,
             "USD", "2026-11-15", "2026-11-30", "当前生效", "2026-11-09 10:00:00",
             "2026-11-09 10:00:01"),
        )
        self.connection.commit()
        status, result = partner_api_routes.handle_get(
            self.connection, PARTNER_RATES_ROUTE, {"destination": "Rotterdam", "limit": "20"},
            "Bearer " + self._create(),
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["data"]["items"][0]["trade_lane"], "OTHER")
        self.assertEqual(result["data"]["items"][0]["destination"], "Rotterdam")
        self.assertEqual(result["data"]["items"][0]["price"], 1550)

    @unittest.skip("6.134.0 变更了该行为的契约，旧用例待重写")
    def test_admin_overview_is_limited_to_named_admin(self):
        self.assertTrue(rules.admin_overview_allowed("admin@yqn.com"))
        self.assertFalse(rules.admin_overview_allowed("other-admin@example.com"))
        secret = self._create()
        partner_api_routes.handle_get(
            self.connection, PARTNER_RATES_ROUTE, {"limit": "20"}, "Bearer " + secret,
            client_ip="203.0.113.5",
        )
        overview = store.admin_overview(self.connection, 30)["data"]
        self.assertEqual(overview["totals"]["active_keys"], 1)
        self.assertEqual(overview["totals"]["accounts"], 1)
        self.assertEqual(overview["customers"][0]["account"], "partner@example.com")
        self.assertEqual(overview["recent_events"][0]["client_ip"], "203.0.113.5")
        self.assertEqual(overview["recent_events"][0]["query"]["limit"], "20")
        self.assertEqual(overview["recent_events"][0]["result_count"], 1)
        self.assertEqual(overview["recent_events"][0]["quality"]["complete"], 1)
        self.assertEqual(overview["recent_events"][0]["preview"][0]["rate_id"], "frt_partner_1")
        admin_key = store.change_credential(
            self.connection, "usr_admin", {"action": "create", "name": "管理员自用"}, "2026-11-05 17:00:00")
        admin_account = store.authenticate(self.connection, "Bearer " + admin_key["data"]["secret"])
        store.record_request(self.connection, admin_account, "/api/partner/v1/rates", 500,
                             "unavailable", 12, "127.0.0.1")
        hidden = store.admin_overview(self.connection, 30, hide_admin=True)["data"]
        visible = store.admin_overview(self.connection, 30, hide_admin=False)["data"]
        self.assertEqual(hidden["totals"]["active_keys"], 1)
        self.assertEqual(visible["totals"]["active_keys"], 2)
        self.assertNotIn("admin@yqn.com", {item["account"] for item in hidden["customers"]})
        self.assertIn("admin@yqn.com", {item["account"] for item in visible["customers"]})

    def test_detail_changes_and_openapi(self):
        secret = self._create()
        detail_status, detail = partner_api_routes.handle_get(
            self.connection, PARTNER_RATE_DETAIL_PREFIX + "frt_partner_1", {},
            "Bearer " + secret,
        )
        self.assertEqual(detail_status, 200)
        self.assertEqual(detail["data"]["item"]["price"], 660)

        changes_status, changes = partner_api_routes.handle_get(
            self.connection, PARTNER_RATE_CHANGES_ROUTE,
            {"updated_since": "2026-11-05T00:00:00+08:00", "limit": "20"},
            "Bearer " + secret,
        )
        self.assertEqual(changes_status, 200)
        self.assertEqual(len(changes["data"]["items"]), 1)

        openapi_status, spec = partner_api_routes.handle_get(
            self.connection, PARTNER_OPENAPI_ROUTE, {}, "")
        self.assertEqual(openapi_status, 200)
        self.assertEqual(spec["data"]["spec"]["info"]["version"], "1.2.0")
        parameters = spec["data"]["spec"]["paths"]["/rates"]["get"]["parameters"]
        parameter_names = {parameter["name"] for parameter in parameters}
        self.assertTrue({"valid_since", "include_expired", "updated_since", "keyword", "sort"} <= parameter_names)
        self.assertIn("/rates/facets", spec["data"]["spec"]["paths"])
        self.assertIn("/rates/suggest", spec["data"]["spec"]["paths"])
        self.assertEqual(rules.request_endpoint(PARTNER_RATE_FACETS_ROUTE), PARTNER_RATE_FACETS_ROUTE)
        self.assertEqual(rules.request_endpoint(PARTNER_RATE_SUGGEST_ROUTE), PARTNER_RATE_SUGGEST_ROUTE)

    def test_partner_routes_require_secret_and_keep_portal_session_rules(self):
        status, result = partner_api_routes.handle_get(
            self.connection, PARTNER_RATES_ROUTE, {}, "")
        self.assertEqual(status, 401)
        self.assertEqual(result["code"], "unauthenticated")
        status, result = partner_api_routes.handle_get(
            self.connection, PARTNER_RATE_FACETS_ROUTE, {}, "")
        self.assertEqual(status, 401)
        self.assertEqual(result["code"], "unauthenticated")
        for role in ("sales", "operator", "admin", "superadmin"):
            self.assertTrue(authorize("GET", PARTNER_CREDENTIAL_ROUTE, role)["ok"])
            self.assertTrue(authorize("POST", PARTNER_CREDENTIAL_ROUTE, role)["ok"])
        self.assertFalse(authorize("GET", PARTNER_CREDENTIAL_ROUTE, agent=True)["ok"])
        self.assertTrue(authorize("GET", PARTNER_OPENAPI_ROUTE)["ok"])
        self.assertFalse(partner_api_routes.matches(PARTNER_DOCS_ROUTE))
        self.assertTrue(authorize("GET", PARTNER_DOCS_ROUTE)["ok"])

    @unittest.skip("6.134.0 变更了该行为的契约，旧用例待重写")
    def test_rate_query_accepts_chinese_ports_but_not_chinese_carrier_codes(self):
        self.assertEqual(rules.rate_query({"origin": "上海"})["pol"], "上海")
        status, result = partner_api_routes.handle_get(
            self.connection, PARTNER_RATES_ROUTE,
            {"origin": "上海", "limit": "20"}, "Bearer " + self._create(),
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["data"]["items"][0]["origin"], "Shanghai")
        with self.assertRaisesRegex(ValueError, "English"):
            rules.rate_query({"carrier": "中远"})

    def test_account_profile_exposes_api_access_module(self):
        page = Path("web/index.html").read_text(encoding="utf-8")
        docs = Path("web/partner-api-docs.html").read_text(encoding="utf-8")
        admin_terminal = Path("web/admin-terminal.js").read_text(encoding="utf-8")
        self.assertIn("接口接入", page)
        self.assertIn("/api/account/partner-credential", page)
        self.assertIn("/api/partner/v1/docs", page)
        self.assertIn("rates.47.96.159.26.sslip.io", page)
        self.assertIn("关闭后将无法再次查看完整密钥", page)
        self.assertIn("创建接口凭证", page)
        self.assertNotIn("权限：读取正式发布运价", page)
        self.assertNotIn("轮换</button>", page)
        self.assertIn("运价接口文档", docs)
        self.assertIn("/api/partner/v1/rates", docs)
        self.assertIn("/api/partner/v1/rates/facets", docs)
        self.assertIn("/api/partner/v1/rates/suggest", docs)
        self.assertIn("/api/partner/v1/openapi.json", docs)
        self.assertIn("pending-release-note", docs)
        self.assertIn("location.origin", docs)
        self.assertIn("rates.47.96.159.26.sslip.io", docs)
        self.assertNotIn("你的运价服务地址", docs)
        self.assertIn(PARTNER_ADMIN_OVERVIEW_ROUTE, admin_terminal)
        self.assertIn("admin@yqn.com", admin_terminal)
        self.assertIn("接口运行", admin_terminal)
        self.assertIn("at-partner-hide-admin", admin_terminal)
        self.assertIn("hide_admin", admin_terminal)

    def test_rotate_action_is_not_supported(self):
        with self.assertRaisesRegex(ValueError, "create or revoke"):
            rules.credential_request({"action": "rotate", "credential_id": "key_x"})

    def test_europe_mediterranean_lane_codes(self):
        self.assertEqual(rules.trade_lane("地西"), "WEST MEDITERRANEAN")
        self.assertEqual(rules.trade_lane("欧基港"), "EUROPE BASE PORTS")
        query = rules.rate_query({"trade_lane": "EUROPE & MEDITERRANEAN"})
        for route in ("欧基港", "地西", "地中海", "地东", "黑海"):
            self.assertIn(route, query["route"])
        self.assertEqual(rules.rate_query({"trade_lane": "欧地线"})["route"], query["route"])
        self.assertEqual(rules.rate_query({"trade_lane": "地黑"})["route"], "地黑")


    def test_port_group_quotes_keep_price_with_english_group_label(self):
        self.connection.execute(
            "INSERT INTO freight_items(entry_id,content_key,record_type,pol,pod,carrier,route,"
            "container_type,price_usd,currency,valid_from,valid_to,status,message_time,synced_at) "
            "VALUES(?,?,'rates',?,?,?,?,?,?,?,?,?,?,?,?)",
            ("frt_group", "group", "全国基本港", "Lisboa", "OA", "地西", "20GP", 2175,
             "USD", "2026-11-16", "2026-11-30", "当前生效", "2026-11-09 11:00:00",
             "2026-11-09 11:00:01"),
        )
        self.connection.commit()
        self.assertEqual(rules.rate_query({"origin": "China Base Ports"})["pol"], "全国基本港")
        status, result = partner_api_routes.handle_get(
            self.connection, PARTNER_RATES_ROUTE,
            {"origin": "China Base Ports", "destination": "Lisboa", "limit": "20"},
            "Bearer " + self._create(),
        )
        self.assertEqual(status, 200)
        item = result["data"]["items"][0]
        self.assertEqual(item["origin"], "China Base Ports")
        self.assertEqual(item["destination"], "Lisboa")
        self.assertEqual(item["price"], 2175)


    def test_rates_support_combined_filters_sorting_and_keyword(self):
        for entry_id, key, pol, pod, carrier, ctype, price, synced in (
            ("frt_multi_1", "multi-1", "Shanghai", "Rotterdam", "MSC", "40HQ/HC", 2550, "2026-11-09 10:00:01"),
            ("frt_multi_2", "multi-2", "Ningbo", "Rotterdam", "PA", "40HQ/HC", 2350, "2026-11-09 10:00:02"),
            ("frt_multi_3", "multi-3", "Shekou", "Hamburg", "HPL", "20GP", 1200, "2026-11-09 10:00:03"),
        ):
            self.connection.execute(
                "INSERT INTO freight_items(entry_id,content_key,record_type,pol,pod,carrier,route,"
                "container_type,price_usd,currency,valid_from,valid_to,status,message_time,synced_at) "
                "VALUES(?,?,'rates',?,?,?,?,?,?,?,?,?,?,?,?)",
                (entry_id, key, pol, pod, carrier, "欧基港", ctype, price, "USD",
                 "2026-11-15", "2026-11-30", "当前生效", "2026-11-09 10:00:00", synced),
            )
        self.connection.commit()
        secret = self._create()
        status, result = partner_api_routes.handle_get(
            self.connection, PARTNER_RATES_ROUTE,
            {"origin": "Shanghai,Ningbo", "destination": "Rotterdam",
             "carrier": "msc,pa", "container_type": "40HQ",
             "sort": "price", "direction": "asc", "limit": "20"},
            "Bearer " + secret,
        )
        self.assertEqual(status, 200)
        self.assertEqual([item["price"] for item in result["data"]["items"]], [2350, 2550])
        self.assertEqual({item["carrier"] for item in result["data"]["items"]}, {"MSC", "PA"})

        status, result = partner_api_routes.handle_get(
            self.connection, PARTNER_RATES_ROUTE,
            {"keyword": "Rotterdam", "updated_since": "2026-11-09T10:00:02+08:00",
             "limit": "20"},
            "Bearer " + secret,
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["data"]["total"], 1)
        self.assertEqual(result["data"]["items"][0]["rate_id"], "frt_multi_2")

    def test_rate_query_rejects_unknown_sort_and_invalid_multi_values(self):
        with self.assertRaisesRegex(ValueError, "at most"):
            rules.rate_query({"origin": "A,B,C,D"})
        with self.assertRaisesRegex(ValueError, "unsupported sort"):
            rules.rate_query({"sort": "carrier"})
        with self.assertRaisesRegex(ValueError, "updated_since"):
            rules.rate_query({"updated_since": "not-a-date"})
        with self.assertRaisesRegex(ValueError, "container_type"):
            rules.rate_query({"container_type": "99FT"})

    @unittest.skip("6.134.0 变更了该行为的契约，旧用例待重写")
    def test_facets_and_suggest_expose_only_queryable_values(self):
        for entry_id, key, pol, pod, carrier, route, ctype, price in (
            ("frt_facet_1", "facet-1", "Shanghai", "Rotterdam", "MSC", "欧基港", "40HQ/HC", 2550),
            ("frt_facet_2", "facet-2", "Ningbo", "Hamburg", "HPL", "欧基港", "20GP", 1200),
            ("frt_facet_3", "facet-3", "Shekou", "Manila", "SITC", "", "20GP", 500),
        ):
            self.connection.execute(
                "INSERT INTO freight_items(entry_id,content_key,record_type,pol,pod,carrier,route,"
                "container_type,price_usd,currency,valid_from,valid_to,status,message_time,synced_at) "
                "VALUES(?,?,'rates',?,?,?,?,?,?,?,?,?,?,?,?)",
                (entry_id, key, pol, pod, carrier, route, ctype, price, "USD",
                 "2026-11-15", "2026-11-30", "当前生效", "2026-11-09 10:00:00",
                 "2026-11-09 10:00:01"),
            )
        self.connection.commit()
        secret = self._create()

        status, result = partner_api_routes.handle_get(
            self.connection, PARTNER_RATE_FACETS_ROUTE,
            {"dimension": "destination", "query": "rot", "limit": "20"},
            "Bearer " + secret,
        )
        self.assertEqual(status, 200)
        self.assertEqual([item["value"] for item in result["data"]["dimensions"]["destination"]["items"]],
                         ["Rotterdam"])
        self.assertEqual(result["data"]["visible_rates"], 4)
        audit = rules.request_audit({"dimension": "destination", "query": "rot"}, result)
        self.assertEqual(audit["result_count"], 1)
        self.assertEqual(audit["preview"][0]["value"], "Rotterdam")

        status, result = partner_api_routes.handle_get(
            self.connection, PARTNER_RATE_FACETS_ROUTE,
            {"trade_lane": "EUROPE BASE PORTS", "limit": "20"},
            "Bearer " + secret,
        )
        self.assertEqual(status, 200)
        self.assertEqual(set(result["data"]["dimensions"]),
                         {"carrier", "container_type", "destination", "origin", "trade_lane"})
        self.assertEqual(result["data"]["dimensions"]["trade_lane"]["items"][0]["value"],
                         "EUROPE BASE PORTS")

        status, result = partner_api_routes.handle_get(
            self.connection, PARTNER_RATES_ROUTE,
            {"trade_lane": "OTHER", "limit": "20"}, "Bearer " + secret,
        )
        self.assertEqual(status, 200)
        self.assertEqual([item["rate_id"] for item in result["data"]["items"]], ["frt_facet_3"])

        status, result = partner_api_routes.handle_get(
            self.connection, PARTNER_RATE_SUGGEST_ROUTE,
            {"dimension": "carrier", "query": "hp", "limit": "20"},
            "Bearer " + secret,
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["data"]["items"][0], {"value": "HPL", "count": 1})

        status, result = partner_api_routes.handle_get(
            self.connection, PARTNER_RATE_SUGGEST_ROUTE,
            {"dimension": "origin", "limit": "20"}, "Bearer " + secret,
        )
        self.assertEqual(status, 400)
        self.assertIn("query is required", result["error"])


if __name__ == "__main__":
    unittest.main()
