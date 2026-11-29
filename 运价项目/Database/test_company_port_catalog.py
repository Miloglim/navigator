import sqlite3
import unittest

import manualdb
from ops.sync_company_port_catalog import country_codes, reconcile_local_ports, upsert_catalog


class CompanyPortCatalogTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        manualdb.init_schema(self.connection)

    def tearDown(self):
        self.connection.close()

    def test_catalog_write_and_local_reconcile_preserve_display_aliases(self):
        catalog = [{
            "company_id": 1017671, "company_code": "USPEB",
            "company_name": "PORT ELIZABETH,NJ", "company_cn_name": "伊丽莎白",
            "country_code": "US", "country_name": "UNITED STATES",
            "state_name": "NEW JERSEY", "city_name": "ELIZABETH",
            "port_type": 1, "base_port_type": 0,
        }]
        upsert_catalog(self.connection, 99, catalog, synced_at=100)
        self.connection.execute(
            "INSERT INTO ports(name,name_en,name_cn,aliases,locode_ref,country,active) "
            "VALUES('Port Elizabeth(US)','Port Elizabeth(US)','伊丽莎白','Elizabeth','USPEB','US',1)"
        )
        self.connection.commit()

        result = reconcile_local_ports(self.connection, 99, catalog)
        port = self.connection.execute(
            "SELECT name,name_en,locode_ref,aliases FROM ports WHERE name='Port Elizabeth(US)'"
        ).fetchone()
        mapping = self.connection.execute(
            "SELECT company_id,company_code,status FROM company_mappings WHERE local_name='Port Elizabeth(US)'"
        ).fetchone()

        self.assertEqual(["Port Elizabeth(US)"], result["inserted_mappings"])
        self.assertEqual(("Port Elizabeth(US)", "Port Elizabeth(US)", "USPEB", "Elizabeth"),
                         (port["name"], port["name_en"], port["locode_ref"], port["aliases"]))
        self.assertEqual((1017671, "USPEB", "confirmed"),
                         (mapping["company_id"], mapping["company_code"], mapping["status"]))

    def test_country_code_probe_is_full_cartesian_product(self):
        codes = country_codes()
        self.assertEqual(676, len(codes))
        self.assertIn("CN", codes)
        self.assertIn("US", codes)


if __name__ == "__main__":
    unittest.main()
