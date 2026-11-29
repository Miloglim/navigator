import sqlite3
import unittest

import manualdb
from ops import normalize_port_names as normalize


class PortNameNormalizationTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        manualdb.init_schema(self.connection)
        self.connection.executemany(
            "INSERT INTO ports(name,name_en,country,aliases,kind,active) VALUES(?,?,?,?,?,?)",
            [
                ("Mělník", "Mělník", "CZ", "Melnik CZ", "both", 1),
                ("Vitória", "Vitória", "BR", "", "both", 0),
                ("Vitoria", "Vitoria", "BR", "Old Vitoria", "both", 1),
                ("Abu al Bukhoosh", "Abu al Bukhoosh", "AE", "", "both", 1),
                ("Đà Nẵng", "Đà Nẵng", "VN", "Da Nang", "both", 1),
                ("Pasir Gudang, Johor", "Pasir Gudang, Johor", "MY", "Pasir Gudang,MYPGU", "both", 1),
            ],
        )
        self.connection.executemany(
            "INSERT INTO routes(name,active) VALUES(?,1)", [("Route A",), ("Route B",)])
        self.connection.executemany(
            "INSERT INTO port_routes(port_name,route_name,source,created_at) VALUES(?,?,?,?)",
            [("Mělník", "Route A", "test", "now"), ("Mělník", "Route B", "test", "now")])
        self.connection.execute(
            "INSERT INTO port_groups(name,label,members,kind,active) VALUES(?,?,?,?,1)",
            ("CZ", "CZ", "Mělník,Abu al Bukhoosh", "pod"))
        self.connection.execute(
            "INSERT INTO alias_scope(alias,kind,target,scope_group,note,source,created_at) "
            "VALUES(?,?,?,?,?,?,?)", ("Elbe", "pod", "Mělník", "*", "", "manual", "now"))
        self.connection.execute(
            "INSERT INTO chat_groups(name,default_pol,active) VALUES(?,?,1)",
            ("CZ group", "Mělník"))
        self.connection.execute(
            "INSERT INTO company_mappings(business_user_id,kind,local_name,company_id,company_code,company_name,country,status,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?)", (1, "port", "Mělník", 1, "CZMLN", "MELNIK", "CZ", "confirmed", 0))
        self.connection.commit()

    def tearDown(self):
        self.connection.close()

    def test_transliteration_handles_latin_special_characters(self):
        self.assertEqual(normalize.canonical_port_name("Mělník"), "Melnik")
        self.assertEqual(normalize.canonical_port_name("Đà Nẵng"), "Da Nang")
        self.assertEqual(normalize.canonical_port_name("Łódź"), "Lodz")
        self.assertEqual(normalize.canonical_port_name("København"), "Kobenhavn")
        self.assertEqual(normalize.canonical_port_name("Abu al Bukhoosh"), "Abu Al Bukhoosh")
        self.assertEqual(normalize.canonical_port_name("'Aqaba"), "Aqaba")
        self.assertEqual(normalize.canonical_port_name("Pasir Gudang, Johor"), "Pasir Gudang")
        self.assertEqual(normalize.canonical_port_name("LNG Terminal"), "LNG Terminal")

    def test_preview_does_not_write(self):
        result = normalize.normalize_port_names(self.connection, apply=False)
        self.assertFalse(result["data"]["applied"])
        self.assertEqual(self.connection.execute(
            "SELECT name_en FROM ports WHERE name='Mělník'").fetchone()[0], "Mělník")

    def test_apply_renames_merges_and_updates_references(self):
        result = normalize.normalize_port_names(self.connection, apply=True)
        self.connection.commit()
        self.assertTrue(result["data"]["applied"])
        row = self.connection.execute(
            "SELECT name_en,aliases FROM ports WHERE name='Melnik'").fetchone()
        self.assertEqual(row[0], "MELNIK")
        self.assertIn("Mělník", row[1])
        self.assertEqual(self.connection.execute(
            "SELECT COUNT(*) FROM port_routes WHERE port_name='Melnik'").fetchone()[0], 2)
        self.assertEqual(self.connection.execute(
            "SELECT members FROM port_groups WHERE name='CZ'").fetchone()[0],
            "Melnik,Abu Al Bukhoosh")
        self.assertEqual(self.connection.execute(
            "SELECT target FROM alias_scope WHERE alias='Elbe'").fetchone()[0], "Melnik")
        self.assertEqual(self.connection.execute(
            "SELECT default_pol FROM chat_groups WHERE name='CZ group'").fetchone()[0], "Melnik")
        self.assertEqual(self.connection.execute(
            "SELECT local_name FROM company_mappings WHERE company_code='CZMLN'").fetchone()[0], "Melnik")
        self.assertIsNone(self.connection.execute(
            "SELECT name FROM ports WHERE name='Vitória'").fetchone())
        aliases = self.connection.execute(
            "SELECT aliases FROM ports WHERE name='Vitoria'").fetchone()[0]
        self.assertIn("Vitória", aliases)
        self.assertIn("Old Vitoria", aliases)
        self.assertEqual(self.connection.execute(
            "SELECT COUNT(*) FROM ports WHERE name_en <> UPPER(name_en)").fetchone()[0], 0)

    def test_apply_is_idempotent(self):
        normalize.normalize_port_names(self.connection, apply=True)
        self.connection.commit()
        second = normalize.normalize_port_names(self.connection, apply=True)
        self.assertEqual(second["data"]["rename"], 0)
        self.assertEqual(second["data"]["name_en"], 0)
        self.assertEqual(second["data"]["aliases"], 0)
        self.assertEqual(second["data"]["merge"], 0)
        self.assertEqual(second["data"]["unchanged"], 5)

    def test_active_collision_is_rejected(self):
        self.connection.execute(
            "INSERT INTO ports(name,name_en,kind,active) VALUES(?,?,?,1)",
            ("Melnik", "Melnik", "both"))
        with self.assertRaisesRegex(ValueError, "重名港口"):
            normalize.build_plan(self.connection)


if __name__ == "__main__":
    unittest.main()
