import json
import sqlite3
import unittest

import manualdb
from ops.audit_port_mapping_chain import audit_business, audit_master


class PortMappingChainAuditTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        manualdb.init_schema(self.connection)

    def tearDown(self):
        self.connection.close()
        manualdb.invalidate_master()

    def test_definition_audit_detects_alias_collision_duplicate_scope_and_missing_member(self):
        self.connection.execute("INSERT INTO ports(name,aliases,active) VALUES('London','UK',1)")
        self.connection.execute("INSERT INTO ports(name,aliases,active) VALUES('Qingdao','',1)")
        self.connection.execute(
            "INSERT INTO port_groups(name,label,kind,members,aliases,active) VALUES(?,?,?,?,?,1)",
            ("英国基本港", "英国基本港", "pod", "Qingdao", "UK"),
        )
        self.connection.execute(
            "INSERT INTO port_groups(name,label,kind,members,aliases,active) VALUES(?,?,?,?,?,1)",
            ("英国重复群", "英国重复群", "pod", "Qingdao", ""),
        )
        self.connection.execute(
            "INSERT INTO port_groups(name,label,kind,members,aliases,active) VALUES(?,?,?,?,?,1)",
            ("缺成员群", "缺成员群", "pod", "Missing", ""),
        )

        report = audit_master(manualdb.Master(self.connection))

        self.assertFalse(report["definition_ok"])
        self.assertTrue(any(row["port"] == "London" and row["value"] == "UK"
                            for row in report["port_errors"]))
        self.assertTrue(any(row["group"] == "英国基本港" and row["value"] == "UK"
                            for row in report["group_errors"]))
        self.assertTrue(report["duplicate_group_scopes"])
        self.assertTrue(any(row["member"] == "Missing" for row in report["member_errors"]))

    def test_business_audit_separates_canonical_noncanonical_and_unknown_values(self):
        self.connection.execute(
            "INSERT INTO ports(name,aliases,active) VALUES('Visakhapatnam','VISA',1)"
        )
        self.connection.execute("INSERT INTO ports(name,active) VALUES('Shanghai',1)")
        self.connection.execute(
            "INSERT INTO freight_items(entry_id,content_key,record_type,pol,pod,status) "
            "VALUES('frt-1','key-1','rates','Shanghai','VISA','当前生效')"
        )
        self.connection.execute(
            "INSERT INTO freight_items(entry_id,content_key,record_type,pol,pod,status) "
            "VALUES('frt-2','key-2','rates','Shanghai','Not A Port','当前生效')"
        )
        self.connection.execute(
            "INSERT INTO pending_records(entry_id,kind,payload,review_status) VALUES(?,?,?,?)",
            ("pending-1", "rates", json.dumps({"目的港": "VISA"}), "awaiting"),
        )

        report = audit_business(self.connection, manualdb.Master(self.connection))

        self.assertEqual(1, len(report["current"]["noncanonical"]))
        self.assertEqual("Visakhapatnam", report["current"]["noncanonical"][0]["canonical"])
        self.assertEqual(1, len(report["current"]["unknown"]))
        self.assertEqual(1, len(report["awaiting"]["noncanonical"]))
        self.assertTrue(report["awaiting"]["ok"])
        self.assertFalse(report["current"]["ok"])


if __name__ == "__main__":
    unittest.main()
