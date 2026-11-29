"""Sales result annotations for concrete ports matched by group queries."""
import sqlite3
import unittest

import manualdb


class SalesPortMatchTests(unittest.TestCase):
    def setUp(self):
        manualdb.invalidate_master()
        manualdb._GROUPED_CACHE.clear()
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        manualdb.init_schema(self.connection)
        self.connection.executemany(
            "INSERT INTO ports(name,kind,active) VALUES(?,?,1)",
            [("Shanghai", "both"), ("Shekou", "both"), ("Yantian", "both"),
             ("Jeddah", "pod"), ("Piraeus", "pod")],
        )
        self.connection.execute(
            "INSERT INTO port_groups(name,label,aliases,members,specials,kind,active) "
            "VALUES('South China','South China','',?,'','pol',1)",
            ("Shekou,Yantian",),
        )
        rows = [
            ("group-pol", "South China", "Jeddah"),
            ("member-pol", "Shekou", "Jeddah"),
            ("other-pol", "Shanghai", "Piraeus"),
        ]
        for key, pol, pod in rows:
            self.connection.execute(
                "INSERT INTO freight_items(entry_id,content_key,record_type,carrier,pol,pod,"
                "container_type,price_usd,status,valid_from,valid_to,message_time) "
                "VALUES(?,?,'rates','MSK',?,?,'20GP',1000,'当前生效','2000-01-01','2099-12-31',?)",
                ("frt_" + key, key, pol, pod, "2026-10-30 10:00:00"),
            )
        self.connection.commit()
        self.master = manualdb.Master(self.connection)

    def tearDown(self):
        self.connection.close()
        manualdb.invalidate_master()
        manualdb._GROUPED_CACHE.clear()

    def test_multi_port_query_returns_concrete_matches(self):
        rows = manualdb.query(self.connection, self.master, "rates", {
            "pol": "Shekou,Yantian", "pod": "Jeddah", "limit": "10",
        })["rows"]
        by_key = {row["content_key"]: row for row in rows}
        self.assertEqual(by_key["group-pol"]["pol_matches"], ["Shekou", "Yantian"])
        self.assertEqual(by_key["member-pol"]["pol_matches"], ["Shekou"])

    def test_group_query_annotates_grouped_quote(self):
        result = manualdb.query_grouped(self.connection, self.master, "rates", {
            "pol": "South China", "pod": "Jeddah", "limit": "10",
        })
        quotes = [group["current"] for group in result["groups"] if group.get("current")]
        pol_values = {quote["pol"]: quote["pol_matches"] for quote in quotes}
        self.assertEqual(pol_values["South China"], ["Shekou", "Yantian"])
        self.assertEqual(pol_values["Shekou"], ["Shekou"])


if __name__ == "__main__":
    unittest.main()
