"""Contract, ambiguity, scope and read-only transport checks."""
import sqlite3
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace

import manualdb
from core.master_resolution_contracts import MASTER_RESOLVE_ROUTE
from services.master_resolution import NameResolver, validate_request
from transport.access_rules import authorize
from transport.master_resolution_routes import build_master_resolution_routes


class ResolutionTests(unittest.TestCase):
    def setUp(self):
        self.ports = [{"name": "Pecém", "aliases": "佩森港"},
                      {"name": "Colón"}, {"name": "Cristóbal", "aliases": "Colon"},
                      {"name": "Gdansk", "country": "PL", "aliases": "格但斯克"}]
        self.groups = [{"name": "NEB", "label": "北巴", "kind": "pod"}]
        self.resolver = NameResolver(self.ports, [], [], self.groups, [])

    def test_example_and_canonical_priority(self):
        self.assertEqual(self.resolver.resolve("pod", "北巴")["canonical"], "NEB")
        self.assertEqual(self.resolver.resolve("pod", "佩森港")["canonical"], "Pecém")
        self.assertEqual(self.resolver.resolve("pod", "Colon")["canonical"], "Colón")
        self.assertEqual(self.resolver.resolve("pol", "北巴")["status"], "unknown")

    def test_nb_ship_aliases_resolve_to_nbos(self):
        carrier = {"code": "NBOS", "name_en": "Ningbo Ocean Shipping",
                   "name_cn": "宁波远洋", "aliases": "NB船,宁波远洋,Ningbo Ocean Shipping"}
        resolver = NameResolver([], [carrier], [], [], [])
        for value in ("NB船", "宁波远洋", "Ningbo Ocean Shipping", "NBOS"):
            with self.subTest(value=value):
                self.assertEqual(resolver.resolve("carrier", value)["canonical"], "NBOS")

    def test_port_country_suffix_uses_the_same_port_lookup_convention(self):
        for value in ("Gdansk, Poland", "Gdansk ,PL", "格但斯克, Poland"):
            with self.subTest(value=value):
                self.assertEqual(self.resolver.resolve("pod", value)["canonical"], "Gdansk")

    def test_conflicting_folded_canonical_and_alias(self):
        resolver = NameResolver([{"name":"Vitoria"}, {"name":"Vitória"}], [], [], [], [])
        self.assertEqual(resolver.resolve("pod", "Vitoria")["status"], "ambiguous")
        resolver = NameResolver([{"name":"A", "aliases":"same"}, {"name":"B", "aliases":"same"}], [], [], [], [])
        self.assertIsNone(resolver.resolve("pod", "same")["canonical"])
        groups = [{"name":"A", "label":"same", "kind":"pod"}, {"name":"B", "label":"same", "kind":"pod"}]
        self.assertEqual(NameResolver([],[],[],groups,[]).resolve("pod","same")["status"], "ambiguous")

    def test_city_and_country_fields_do_not_override_port_group_aliases(self):
        ports = [{"name": "London", "city": "United Kingdom"},
                 {"name": "Longkou", "city": "烟台"},
                 {"name": "Yantai", "city": "烟台", "aliases": "烟台"}]
        groups = [{"name": "英国基本港", "aliases": "UK,UNITED KINGDOM", "kind": "pod"}]
        resolver = NameResolver(ports, [], [], groups, [])
        self.assertEqual(resolver.resolve("pod", "UK")["canonical"], "英国基本港")
        self.assertEqual(resolver.resolve("pod", "UNITED KINGDOM")["canonical"], "英国基本港")
        self.assertEqual(resolver.resolve("pol", "烟台")["canonical"], "Yantai")

    def test_scope_target_precedes_global_canonical(self):
        scopes = [{"alias":"local", "kind":"pod", "scope_group":"G", "target":"NEB"},
                  {"alias":"bad", "kind":"pod", "scope_group":"G", "target":"missing"},
                  {"alias":"Colón", "kind":"pod", "scope_group":"G", "target":"Cristóbal"}]
        resolver = NameResolver(self.ports, [], [], self.groups, scopes)
        self.assertEqual(resolver.resolve("pod","local","G")["canonical"], "NEB")
        self.assertEqual(resolver.resolve("pod","local","Other")["status"], "unknown")
        self.assertEqual(resolver.resolve("pod","bad","G")["status"], "invalid_target")
        self.assertEqual(resolver.resolve("pod","Colón","G")["canonical"], "Cristóbal")
        self.assertEqual(resolver.resolve("pod","Colón","Other")["canonical"], "Colón")

    def test_group_scope_can_disambiguate_bare_canonical_name(self):
        ports = [{"name": "Caldera", "country": "CR"},
                 {"name": "Caldera(CL)", "country": "CL"}]
        scopes = [{"alias": "Caldera", "kind": "pod",
                   "scope_group": "青岛拉美运价（海外）", "target": "Caldera(CL)"}]
        resolver = NameResolver(ports, [], [], [], scopes)

        self.assertEqual(resolver.resolve("pod", "Caldera")["canonical"], "Caldera")
        self.assertEqual(
            resolver.resolve("pod", "Caldera", "青岛拉美运价（海外）")["canonical"],
            "Caldera(CL)",
        )

    def test_route_field_accepts_multiple_routes_and_query_matches_any(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        try:
            manualdb.init_schema(conn)
            conn.execute("INSERT INTO ports(name,active) VALUES('Shekou',1)")
            conn.execute("INSERT INTO carriers(code,active) VALUES('MSC',1)")
            conn.executemany("INSERT INTO routes(name,active) VALUES(?,1)",
                             [('墨西哥',), ('南美西',), ('中美洲',)])
            manualdb.invalidate_master()
            master = manualdb.Master(conn)

            checked = manualdb.validate_record(conn, master, 'space', {
                '起运港': 'Shekou', '目的港': '', '船司': 'MSC',
                '航线': '墨西哥,南美西,中美洲',
                '有效期起': '2026-11-01', '有效期止': '2026-12-31',
            })
            self.assertTrue(checked['ok'])
            self.assertEqual(checked['resolved']['航线'], '墨西哥,南美西,中美洲')

            conn.execute(
                "INSERT INTO freight_items(entry_id,content_key,record_type,pol,route,carrier,"
                "valid_from,valid_to,status,message_time) VALUES(?,?,?,?,?,?,?,?,?,?)",
                ('frt_route_multi_1', 'route-multi-1', 'space', 'Shekou',
                 '墨西哥,南美西,中美洲', 'MSC', '2026-11-01', '2026-12-31',
                 '当前生效', '2026-11-04 10:00:00'))
            result = manualdb.query(conn, master, 'space', {
                'route': '南美西,中美洲', 'limit': '10',
            })
            self.assertEqual(result['total'], 1)
        finally:
            conn.close()
            manualdb.invalidate_master()

    def test_existing_inland_group_is_searchable_without_forced_sea_gateway(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        try:
            manualdb.init_schema(conn)
            conn.executemany("INSERT INTO ports(name,active) VALUES(?,1)",
                             [('TKD',), ('DADRI',), ('ICD F',), ('Shanghai',)])
            conn.execute("INSERT INTO carriers(code,active) VALUES('CSL',1)")
            manualdb.master_save(conn, 'port_groups', {
                'name': 'India ICD', 'label': '印度 ICD', 'kind': 'pod', 'active': 1,
                'aliases': 'India ICD,印度 ICD',
                'members': 'TKD|DADRI|ICD F',
            })
            master = manualdb.Master(conn)

            checked = manualdb.validate_record(conn, master, 'space', {
                '起运港': 'Shanghai', '目的港': 'India ICD', '船司': 'CSL',
                '有效期起': '2026-11-04', '有效期止': '2026-11-18',
            })
            self.assertTrue(checked['ok'], checked['errors'])
            self.assertEqual(checked['resolved']['目的港'], 'India ICD')
        finally:
            conn.close()
            manualdb.invalidate_master()

    def test_request_and_permissions(self):
        for body in ({}, {"items":[]}, {"items":[{"type":[],"value":"a"}]},
                     {"items":[{"type":"pod","value":1}]}, {"items":[{"type":"pod","value":"x"}]*201}):
            with self.assertRaises(ValueError):
                validate_request(body)
        for role in ("sales", "operator", "admin"):
            self.assertTrue(authorize("POST", MASTER_RESOLVE_ROUTE, role)["ok"])
        self.assertTrue(authorize("POST", MASTER_RESOLVE_ROUTE, agent=True)["ok"])
        self.assertFalse(authorize("POST", MASTER_RESOLVE_ROUTE)["ok"])

    def test_unknown_carrier_shape_accepts_real_name_tokens(self):
        self.assertTrue(manualdb.CARRIER_SHAPE.match('TRI'))
        self.assertTrue(manualdb.CARRIER_SHAPE.match('BENLINE'))
        self.assertTrue(manualdb.CARRIER_SHAPE.match('BEN LINE'))
        self.assertFalse(manualdb.CARRIER_SHAPE.match('29号直达'))

    def test_carrier_website_accepts_http_https_and_rejects_unsafe_urls(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        try:
            manualdb.init_schema(conn)
            manualdb.master_save(conn, "carriers", {
                "code": "TRL", "website_url": "http://www.tritonshipping.cn/", "active": "1",
            })
            self.assertEqual(
                "http://www.tritonshipping.cn/",
                conn.execute("SELECT website_url FROM carriers WHERE code='TRL'").fetchone()[0],
            )
            manualdb.master_save(conn, "carriers", {
                "code": "TRL", "website_url": "https://www.example.com/", "active": "1",
            })
            with self.assertRaisesRegex(ValueError, "http:// 或 https://"):
                manualdb.master_save(conn, "carriers", {
                    "code": "TRL", "website_url": "javascript:alert(1)", "active": "1",
                })
            with self.assertRaisesRegex(ValueError, "无账号密码"):
                manualdb.master_save(conn, "carriers", {
                    "code": "TRL", "website_url": "https://user:secret@example.com/", "active": "1",
                })
        finally:
            conn.close()

    def test_carrier_code_name_and_alias_use_the_same_unique_resolution(self):
        resolver = NameResolver([], [{
            'code': 'TRL', 'name_en': 'Triton Shipping',
            'name_cn': '特里同船务', 'aliases': 'TRI,特里同',
        }], [], [], [])
        for value in ('TRL', 'Triton Shipping', '特里同船务', 'TRI', '特里同'):
            with self.subTest(value=value):
                result = resolver.resolve('carrier', value)
                self.assertEqual((result['status'], result['canonical']), ('resolved', 'TRL'))

    def test_document_audit_preserves_business_instructions(self):
        from ops.audit_master_resolution import audit
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        try:
            manualdb.init_schema(conn)
            conn.execute("INSERT INTO ports(name,active) VALUES('Ningbo',1)")
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                folder = root / "test"
                folder.mkdir()
                (folder / "rules.md").write_text(
                    "| 写法 | 归一目标 | 作用域 |\n|---|---|---|\n"
                    "| `NB` `SH` | 各自规范港名（`NB`=Ningbo） | 起运港 |\n"
                    "| `不经巴拿马` | 不是港口，进 `备注` | 目的港 |\n", encoding="utf-8")
                result = audit(manualdb.Master(conn), root)["data"]
                self.assertEqual(result["document_counts"], {"review":2})
                self.assertTrue(all("alias" not in row for row in result["document_inventory"]))
        finally:
            conn.close()

    def test_transport_closes_connection_without_write(self):
        events = []
        connection = SimpleNamespace(close=lambda:events.append("close"))
        routes = build_master_resolution_routes(lambda:connection, lambda _:SimpleNamespace(name_resolver=self.resolver))
        result = routes[MASTER_RESOLVE_ROUTE]({"items":[{"type":"pod","value":"佩森港"}]})
        self.assertEqual(result["data"][0]["canonical"], "Pecém")
        self.assertEqual(events, ["close"])

    def test_invalid_transit_days_error_keeps_the_received_value_visible(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        try:
            manualdb.init_schema(conn)
            conn.execute("INSERT INTO ports(name,active) VALUES('Qingdao',1),('Muara',1)")
            conn.execute("INSERT INTO carriers(code,active) VALUES('MCC',1)")
            result = manualdb.validate_record(conn, manualdb.Master(conn), "rates", {
                "起运港": "Qingdao", "目的港": "Muara", "船司": "MCC",
                "柜型": "40HQ/HC", "海运费USD": "1900", "币种": "USD",
                "有效期起": "2026-11-01", "有效期止": "2026-11-07",
                "T/T航程": "18-25",
            })
            error = next(item for item in result["errors"] if item["field"] == "T/T航程")
            self.assertEqual(error["input"], "18-25")
            self.assertIn("18-25", error["msg"])
        finally:
            conn.close()

    def test_40gp_shares_40hq_bucket_and_keeps_its_variant(self):
        self.assertTrue(manualdb.ctype_ok("40GP"))
        self.assertEqual(manualdb.ctype_list("40GP"), ["40HQ/HC"])
        self.assertTrue(manualdb.ctype_ok("40HC"))
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        try:
            manualdb.init_schema(conn)
            conn.execute("INSERT INTO ports(name,active) VALUES('Qingdao',1),('Chittagong',1)")
            conn.execute("INSERT INTO carriers(code,active) VALUES('MCC',1)")
            result = manualdb.validate_record(conn, manualdb.Master(conn), "rates", {
                "起运港": "Qingdao", "目的港": "Chittagong", "船司": "MCC",
                "柜型": "40GP", "海运费USD": "3550", "币种": "USD",
                "有效期起": "2026-10-01", "有效期止": "2026-11-08",
            })
            self.assertTrue(result["ok"])
            expanded = manualdb.Master(conn).expand_cn({
                "起运港": "Qingdao", "目的港": "Chittagong", "船司": "MCC",
                "柜型": "40GP", "海运费USD": "3550", "币种": "USD",
                "有效期起": "2026-10-01", "有效期止": "2026-11-08",
            }, conn=conn)
            normalized = manualdb.normalize(expanded[0], "rates", "2026-10-31 10:00:00", "agent")
            self.assertEqual(normalized["container_type"], "40HQ/HC")
            self.assertEqual(normalized["container_variant"], "40GP")
            base = {"船司": "MCC", "起运港": "Qingdao", "目的港": "Chittagong",
                    "柜型": "40HQ/HC", "船期ETD": "", "航线服务": "", "目的码头": ""}
            self.assertNotEqual(manualdb._pending_identity("rates", dict(base, 柜型细分="40GP")),
                                manualdb._pending_identity("rates", dict(base, 柜型细分="")))
        finally:
            conn.close()

    def test_shadow_does_not_change_legacy_conclusions(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        try:
            manualdb.init_schema(conn)
            conn.execute("INSERT INTO ports(name,active) VALUES('Vitoria',1),('Vitória',1)")
            master = manualdb.Master(conn)
            record = {"目的港":"Vitoria"}
            resolved, errors = manualdb.resolve_core(master, "rates", record)
            actual = manualdb.validate_record(conn, master, "rates", record)
            self.assertEqual(actual["resolved"], resolved)
            self.assertEqual(actual["errors"], errors)
            self.assertTrue(actual["name_resolution"]["equal"])
            self.assertTrue(any(error['field'] == '目的港' for error in errors))
        finally:
            conn.close()
