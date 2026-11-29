import sqlite3
import unittest

import manualdb


class PortCanonicalNameTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        manualdb.init_schema(self.connection)
        manualdb.invalidate_master()

    def tearDown(self):
        self.connection.close()
        manualdb.invalidate_master()

    def test_new_port_canonical_name_rejects_generic_port_suffix(self):
        with self.assertRaisesRegex(ValueError, "通用单位 Port"):
            manualdb.master_save(
                self.connection, "ports",
                {"name": "Hamad Port", "kind": "pod", "active": 1},
            )

    def test_old_generic_writing_remains_available_as_alias(self):
        manualdb.master_save(
            self.connection, "ports",
            {"name": "Hamad", "kind": "pod", "aliases": "Hamad Port,QAHMD", "active": 1},
        )

        master = manualdb.get_master(self.connection)

        self.assertEqual(("Hamad", True), master.lookup_port("Hamad Port"))

    def test_master_save_normalizes_port_name_and_uppercases_english_name(self):
        saved = manualdb.master_save(
            self.connection, "ports",
            {"name": "Mělník", "name_en": "Mělník", "kind": "both", "active": 1},
        )

        self.assertEqual(saved["key"], "Melnik")
        row = self.connection.execute(
            "SELECT name,name_en,aliases FROM ports WHERE name='Melnik'").fetchone()
        self.assertEqual((row["name"], row["name_en"]), ("Melnik", "MELNIK"))
        self.assertIn("Mělník", row["aliases"])
        master = manualdb.get_master(self.connection)
        self.assertEqual(("Melnik", True), master.lookup_port("MĚLNÍK"))

    def test_master_save_update_uses_normalized_existing_key(self):
        manualdb.master_save(
            self.connection, "ports",
            {"name": "Đà Nẵng", "kind": "both", "active": 1},
        )
        updated = manualdb.master_save(
            self.connection, "ports",
            {"name": "Đà Nẵng", "note": "updated", "active": 1},
        )

        self.assertEqual(updated["action"], "updated")
        rows = self.connection.execute(
            "SELECT name,name_en,aliases,note FROM ports").fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["name"], rows[0]["name_en"], rows[0]["note"]),
                         ("Da Nang", "DA NANG", "updated"))
        self.assertIn("Đà Nẵng", rows[0]["aliases"])

    def test_city_is_metadata_not_a_port_alias(self):
        for row in (
            {"name": "London", "kind": "both", "city": "United Kingdom", "active": 1},
            {"name": "Longkou", "kind": "both", "city": "烟台", "active": 1},
            {"name": "Yantai", "kind": "both", "city": "烟台", "aliases": "烟台", "active": 1},
        ):
            manualdb.master_save(self.connection, "ports", row)
        manualdb.master_save(
            self.connection, "port_groups",
            {"name": "英国基本港", "label": "英国基本港", "kind": "pod",
             "aliases": "UK,UNITED KINGDOM", "active": 1},
        )

        master = manualdb.Master(self.connection)

        self.assertEqual("英国基本港", master.group_for("UK", "pod"))
        self.assertEqual(("UK", False), master.lookup_port("UK", "pod"))
        self.assertEqual(("Yantai", True), master.lookup_port("烟台", "pol"))
        self.assertNotIn("烟台", master.name_variants["Longkou"])
        _sql, values = master.port_filter("pod", "UK")
        self.assertNotIn("London", values)
        self.assertIn("英国基本港", values)


if __name__ == "__main__":
    unittest.main()
