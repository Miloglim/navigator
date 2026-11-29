import sqlite3
import unittest

import manualdb
from services.space_offers import available_quantity, decorate_offers, spot_label


class SpaceOfferCollapseTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        manualdb.init_schema(self.conn)
        for port in ("Shekou", "Tokyo", "Osaka"):
            self.conn.execute("INSERT INTO ports(name,active) VALUES(?,1)", (port,))
        self.conn.execute("INSERT INTO carriers(code,active) VALUES(?,1)", ("EMC",))
        self.conn.commit()
        self.master = manualdb.Master(self.conn)

    def tearDown(self):
        self.conn.close()

    def add(self, entry, **overrides):
        row = {
            "entry_id": entry, "content_key": entry, "record_type": "space",
            "carrier": "EMC", "pol": "Shekou", "pod": "Tokyo", "route": "东南亚",
            "container_type": "40HQ/HC", "vessel_voyage": "EVER WARM 1767-018N",
            "etd": "2026-12-01", "valid_from": "2026-11-24", "valid_to": "2026-12-01",
            "box_qty": 2, "box_desc": "2*40HQ", "space_type": "现舱",
            "message_time": "2026-11-24 09:00:00", "synced_at": "2026-11-24 09:00:00",
            "status": "当前有效", "currency": "USD", "publisher_id": "pub_a",
            "sender": "Hank", "source_group": "华南群", "mid": "msg_" + entry,
        }
        row.update(overrides)
        cols = ",".join(row)
        marks = ",".join("?" for _ in row)
        self.conn.execute(f"INSERT INTO freight_items({cols}) VALUES({marks})",
                          list(row.values()))
        self.conn.commit()

    def offers(self, **query):
        params = {"spot_scope": "all"}
        params.update(query)
        return manualdb.query_space_offers(self.conn, self.master, params)

    def test_default_scope_hides_yesterday_spot_but_keeps_open_capacity(self):
        self.add("old-spot", message_time="2026-11-26 09:00:00",
                 valid_from="2026-11-26", valid_to="2026-12-31")
        self.add("open-space", space_type="放舱开放", message_time="2026-11-20 09:00:00",
                 valid_from="2026-11-20", valid_to="2026-12-31")
        result = manualdb.query_space_offers(self.conn, self.master, {})
        self.assertEqual([row["entry_id"] for row in result["rows"]], ["open-space"])

    def test_daily_rebroadcast_of_same_offer_collapses_to_one_row(self):
        self.add("d1", message_time="2026-11-24 09:00:00", valid_from="2026-11-24", valid_to="2026-12-01")
        self.add("d2", message_time="2026-11-25 09:00:00", valid_from="2026-11-25", valid_to="2026-12-02")
        self.add("d3", message_time="2026-11-26 09:00:00", valid_from="2026-11-26", valid_to="2026-12-03")
        result = self.offers()
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["record_total"], 3)
        row = result["rows"][0]
        self.assertEqual(row["entry_id"], "d3")
        self.assertEqual(row["_broadcast_count"], 3)

    def test_etd_drift_does_not_split_the_same_vessel(self):
        self.add("e1", etd="2026-12-01", message_time="2026-11-24 09:00:00")
        self.add("e2", etd="2026-12-02", message_time="2026-11-25 09:00:00")
        self.assertEqual(self.offers()["total"], 1)

    def test_different_vessel_stays_separate(self):
        self.add("v1")
        self.add("v2", vessel_voyage="EVER CONNECT 2103-075N")
        self.assertEqual(self.offers()["total"], 2)

    def test_missing_container_type_is_not_merged_with_a_typed_offer(self):
        self.add("c1")
        self.add("c2", container_type="", container_variant="")
        self.assertEqual(self.offers()["total"], 2)

    def test_publishers_keep_independent_capacity(self):
        self.add("p1", publisher_id="pub_a")
        self.add("p2", publisher_id="pub_b", sender="Bob")
        self.assertEqual(self.offers()["total"], 2)


class SpaceOfferDisplayTests(unittest.TestCase):
    def test_label_uses_message_day_not_query_day(self):
        self.assertEqual(spot_label("2026-11-26", "现舱"), "26号现舱")
        self.assertEqual(spot_label("2026-11-26", "放舱开放"), "")
        self.assertEqual(spot_label("", "现舱"), "")

    def test_decorate_marks_today_and_history(self):
        rows = [
            {"space_type": "现舱", "message_time": "2026-11-27 09:00:00", "box_qty": 2},
            {"space_type": "现舱", "message_time": "2026-11-26 09:00:00", "box_qty": 2},
        ]
        today, yesterday = decorate_offers(rows, "2026-11-27")
        self.assertEqual(today["spot_state"], "today")
        self.assertEqual(today["spot_label"], "27号现舱")
        self.assertEqual(yesterday["spot_state"], "expired")
        self.assertEqual(yesterday["spot_label"], "26号现舱")

    def test_reference_price_only_when_unique(self):
        rows = [{"carrier": "EMC", "pol": "Shekou", "pod": "Tokyo",
                 "container_type": "40HQ/HC", "space_type": "现舱",
                 "message_time": "2026-11-27 09:00:00"}]
        unique = decorate_offers(rows, "2026-11-27",
                                 {("EMC", "Shekou", "Tokyo", "40HQ/HC"): [1800.0]})
        self.assertEqual(unique[0]["reference_price"], 1800.0)
        ambiguous = decorate_offers(rows, "2026-11-27",
                                    {("EMC", "Shekou", "Tokyo", "40HQ/HC"): [1800.0, 2000.0]})
        self.assertIsNone(ambiguous[0]["reference_price"])
        self.assertTrue(ambiguous[0]["reference_ambiguous"])

    def test_spot_price_wins_over_reference(self):
        rows = [{"carrier": "EMC", "pol": "Shekou", "pod": "Tokyo",
                 "container_type": "40HQ/HC", "space_type": "现舱",
                 "message_time": "2026-11-27 09:00:00", "price_usd": 1500}]
        out = decorate_offers(rows, "2026-11-27",
                              {("EMC", "Shekou", "Tokyo", "40HQ/HC"): [1800.0]})
        self.assertEqual(out[0]["price_state"], "priced")
        self.assertIsNone(out[0]["reference_price"])

    def test_remaining_wording_wins_over_printed_total(self):
        self.assertEqual(available_quantity({"box_qty": 4, "remark": "余2"}), 2)
        self.assertEqual(available_quantity({"box_qty": 4}), 4)


if __name__ == "__main__":
    unittest.main()
