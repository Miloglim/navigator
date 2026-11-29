import json
import sqlite3
import unittest

import manualdb as db
from test_port_routes import LANE_A, PORT_A, seed


class TransportExtensionTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        db.init_schema(self.conn)
        seed(self.conn)
        db.invalidate_master()
        self.master = db.get_master(self.conn)

    def tearDown(self):
        self.conn.close()
        db.invalidate_master()

    def record(self, message_id, from_date, to_date, **extra):
        value = {
            "来源群": "transport-extension-test", "发送人": "Alice",
            "发送人ID": "sender-alice", "消息ID": message_id,
            "消息原文": message_id, "起运港": "Test Port Route Origin",
            "目的港": PORT_A, "船司": "TESTPR", "航线": LANE_A,
            "柜型": "20GP", "海运费USD": "100", "币种": "USD",
            "有效期起": from_date, "有效期止": to_date,
        }
        value.update(extra)
        return value

    def test_transport_mode_is_normalized_from_field_or_explicit_text(self):
        self.assertEqual(db.normalize_transport_mode("直达"), "DIRECT")
        self.assertEqual(db.normalize_transport_mode("经新加坡转"), "VIA 新加坡")
        self.assertEqual(db.normalize_transport_mode("中转 · 釜山 / 新加坡"), "VIA 釜山 / 新加坡")
        self.assertEqual(db.normalize_transport_mode("中转"), "TRANS")
        self.assertEqual(db.normalize_transport_mode("TRANS"), "TRANS")
        self.assertEqual(db.normalize_transport_mode("VIA"), "TRANS")
        self.assertEqual(db.normalize_transport_mode("VIA JED  14FT"), "VIA JED")
        self.assertEqual(db.normalize_transport_mode("VIA SANTOS中"), "VIA SANTOS")
        self.assertEqual(db.normalize_transport_mode("VIA 通过NHAVA SHEVA中"), "VIA NHAVA SHEVA")
        self.assertEqual(db.normalize_transport_mode("VIA 全程 MUNDRA"), "VIA MUNDRA")
        self.assertEqual(db.normalize_transport_mode("VIA 卖价 JED"), "VIA JED")
        self.assertEqual(db.transport_mode_from_text("宁波直航"), "DIRECT")
        self.assertEqual(db.transport_mode_from_text("SOK转曼谷"), "VIA SOK")
        self.assertEqual(db.transport_mode_from_text("BUENOS AIRES (SANTOS中转)"), "VIA SANTOS")
        self.assertEqual(db.transport_mode_from_text("VIA SANTOS中"), "VIA SANTOS")
        self.assertEqual(db.transport_mode_from_text("有中转，中转港待定"), "TRANS")
        self.assertEqual(db.transport_mode_from_text("价格待确认"), "")

    def test_transport_mode_uses_row_evidence_and_does_not_broadcast_first_via(self):
        message = "RCL 直达 11.13\nAQA VIA SOK\nJED VIA PORT KLANG"
        ambiguous = self.record("transport-ambiguous", "2099-01-01", "2099-01-07",
                                消息原文=message)
        self.assertEqual(db.transport_mode_for_record(ambiguous), "")
        checked = db.validate_record(self.conn, self.master, "rates", ambiguous)
        self.assertTrue(checked["ok"])
        self.assertNotIn("运输方式", ambiguous)

        jeddah = self.record("transport-row-via", "2099-01-01", "2099-01-07",
                             消息原文=message, 证据="JED VIA PORT KLANG")
        self.assertEqual(db.transport_mode_for_record(jeddah), "VIA PORT KLANG")

    def test_validation_uses_only_explicit_direct_text_and_keeps_unspecified_blank(self):
        direct = self.record("validation-direct", "2099-01-01", "2099-01-07",
                             消息原文="WHL 红海线 直航船 现舱")
        checked = db.validate_record(self.conn, self.master, "rates", direct)
        self.assertTrue(checked["ok"])
        self.assertEqual(direct["运输方式"], "DIRECT")

        unspecified = self.record("validation-unspecified", "2099-01-01", "2099-01-07",
                                  消息原文="WHL 红海线 现舱")
        checked = db.validate_record(self.conn, self.master, "rates", unspecified)
        self.assertTrue(checked["ok"])
        self.assertNotIn("运输方式", unspecified)

        row_decided = self.record("validation-row-decided", "2099-01-01", "2099-01-07",
                                  消息原文="11.19/11.26直达MATNG\nAshdod 3750/5800/5800",
                                  _运输方式已判定=True)
        checked = db.validate_record(self.conn, self.master, "rates", row_decided)
        self.assertTrue(checked["ok"])
        self.assertNotIn("运输方式", row_decided)

    def test_direct_and_via_are_separate_product_identities(self):
        direct = self.record("transport-direct", "2099-01-01", "2099-01-07", 运输方式="DIRECT")
        via = self.record("transport-via", "2099-01-01", "2099-01-07", 运输方式="VIA 新加坡")
        trans = self.record("transport-trans", "2099-01-01", "2099-01-07", 运输方式="TRANS")
        ids = db.stage_pending(self.conn, self.master, "rates", [direct, via, trans], auto_suggest=False)
        self.assertEqual(len(ids), 3)
        payloads = [json.loads(row[0]) for row in self.conn.execute(
            "SELECT payload FROM pending_records ORDER BY id")]
        self.assertEqual({row["运输方式"] for row in payloads}, {"DIRECT", "VIA 新加坡", "TRANS"})
        self.assertTrue(all(row["check_status"] == "passed" for row in self.conn.execute(
            "SELECT check_status FROM pending_records")))

    def test_price_extension_detection_is_disabled(self):
        self.assertFalse(db.PRICE_EXTENSION_ENABLED)
        new = self.record("extension-no-base", "2099-02-01", "2099-02-07",
                          消息原文="EMC 巴拿马加勒比价格沿用", 海运费USD="")
        ids = db.stage_pending(self.conn, self.master, "rates", [new], auto_suggest=False)
        row = self.conn.execute("SELECT action,check_status,errors,payload FROM pending_records WHERE id=?", (ids[0],)).fetchone()
        self.assertEqual(row["action"], "new")
        self.assertEqual(row["check_status"], "failed")
        self.assertNotIn("价格沿用", "".join(item["msg"] for item in json.loads(row["errors"])))
        self.assertNotIn("_沿用匹配", json.loads(row["payload"]))

    def test_previous_candidates_are_not_attached_when_disabled(self):
        old_one = self.record("extension-old-one", "2099-03-01", "2099-03-07", 备注="候选一")
        old_two = self.record("extension-old-two", "2099-03-01", "2099-03-07", 备注="候选二")
        rows = [db.normalize(rec, "rates", "2026-11-02 00:00:00", "agent") for rec in (old_one, old_two)]
        db.upsert_rows(self.conn, "rates", rows)
        new = self.record("extension-ambiguous", "2099-03-08", "2099-03-14",
                          消息原文="价格沿用，延长至 2099-03-14", 海运费USD="")
        ids = db.stage_pending(self.conn, self.master, "rates", [new], auto_suggest=False)
        row = self.conn.execute("SELECT action,check_status,payload FROM pending_records WHERE id=?", (ids[0],)).fetchone()
        payload = json.loads(row["payload"])
        self.assertEqual(row["action"], "new")
        self.assertEqual(row["check_status"], "failed")
        self.assertNotIn("_沿用匹配", payload)
        self.assertNotIn("_沿用选择", payload)

    def test_editing_clears_legacy_extension_metadata_when_disabled(self):
        rec = self.record("extension-legacy", "2099-04-01", "2099-04-07")
        ids = db.stage_pending(self.conn, self.master, "rates", [rec], auto_suggest=False)
        row = self.conn.execute("SELECT payload FROM pending_records WHERE id=?", (ids[0],)).fetchone()
        payload = json.loads(row["payload"])
        payload.update({"_沿用匹配": {"status": "none"}, "_沿用选择": {"content_key": "old"},
                        "_沿用选择前": {"海运费USD": "100"}})
        self.conn.execute("UPDATE pending_records SET payload=?, action='extension_review' WHERE id=?",
                          (json.dumps(payload, ensure_ascii=False), ids[0]))
        self.conn.commit()

        result = db.update_pending(self.conn, self.master, ids[0], {}, actor="test")
        row = self.conn.execute("SELECT action,payload FROM pending_records WHERE id=?", (ids[0],)).fetchone()
        cleaned = json.loads(row["payload"])
        self.assertTrue(result["ok"])
        self.assertEqual(result["check_status"], "passed")
        self.assertEqual(row["action"], "new")
        self.assertFalse({"_沿用匹配", "_沿用选择", "_沿用选择前"} & set(cleaned))

    def test_editing_can_clear_resolved_partial_metadata(self):
        rec = self.record("partial-resolved", "2099-05-01", "2099-05-07")
        ids = db.stage_pending(self.conn, self.master, "rates", [rec], auto_suggest=False)
        row = self.conn.execute("SELECT payload FROM pending_records WHERE id=?", (ids[0],)).fetchone()
        payload = json.loads(row["payload"])
        payload.update({"partial_review": True, "partial_stage": "coverage",
                        "partial_reasons": ["old"], "message_partial_review": True,
                        "message_partial_stage": "coverage", "message_partial_reasons": ["old"]})
        warning = json.dumps([{"field": "港口覆盖率", "msg": "old warning"}], ensure_ascii=False)
        self.conn.execute("UPDATE pending_records SET payload=?, warnings=? WHERE id=?",
                          (json.dumps(payload, ensure_ascii=False), warning, ids[0]))
        self.conn.commit()

        result = db.update_pending(self.conn, self.master, ids[0], {"_清除部分解析标记": True}, actor="test")
        row = self.conn.execute("SELECT check_status,payload,warnings FROM pending_records WHERE id=?", (ids[0],)).fetchone()
        cleaned = json.loads(row["payload"])
        self.assertTrue(result["ok"])
        self.assertEqual(row["check_status"], "passed")
        self.assertFalse({key for key in cleaned if "partial" in key})
        self.assertEqual(json.loads(row["warnings"]), [])

    def test_revision_preserves_original_message_time(self):
        rec = self.record("revision-time", "2099-06-01", "2099-06-07",
                          消息时间="2026-10-20 10:00:00", 备注="old")
        row = db.normalize(rec, "rates", "2026-11-05 10:00:00", "agent")
        db.upsert_rows(self.conn, "rates", [row])
        result = db.revise_record(self.conn, self.master, "rates", row["content_key"],
                                  {"备注": "new"}, origin="manual")
        self.assertTrue(result["ok"])
        revised = self.conn.execute(
            "SELECT message_time,remark FROM freight_items WHERE content_key=?",
            (result["new_keys"][0],)).fetchone()
        self.assertEqual(revised["message_time"], "2026-10-20 10:00:00")
        self.assertEqual(revised["remark"], "new")

    def test_quoted_existing_price_is_sent_to_pending_with_duplicate_mark(self):
        original = self.record("quote-original", "2099-07-01", "2099-07-07",
                               消息时间="2026-10-22 15:47:34",
                               消息原文="宁波FE3 HMM 价格 1650/2600")
        row = db.normalize(original, "rates", "2026-11-05 10:00:00", "agent")
        db.upsert_rows(self.conn, "rates", [row])

        reply = self.record("quote-reply", "2099-07-01", "2099-07-07",
                            消息时间="2026-10-22 16:06:41",
                            消息原文="不行，HMM不接锂电池\n\n——引用 2026-10-22 15:47 杨志荣 mID=quote-original——\n宁波FE3 HMM 价格 1650/2600")
        ids = db.stage_pending(self.conn, self.master, "rates", [reply], auto_suggest=False)
        pending = self.conn.execute(
            "SELECT action,target_key,payload FROM pending_records WHERE id=?", (ids[0],)).fetchone()
        payload = json.loads(pending["payload"])
        self.assertEqual(pending["action"], "duplicate_review")
        self.assertEqual(pending["target_key"], row["content_key"])
        self.assertEqual(payload["_重复标记"], "疑似重复")
        self.assertEqual(payload["_重复目标"], row["content_key"])
        self.assertIn("不自动合并", payload["_重复原因"])
        self.assertEqual(self.conn.execute(
            "SELECT status FROM freight_items WHERE content_key=?", (row["content_key"],)).fetchone()[0],
            "当前生效")

    def test_quoted_inquiry_without_stored_quote_is_not_duplicate_review(self):
        reply = self.record("quote-inquiry-reply", "2099-07-01", "2099-07-07",
                            消息原文="TSL 3300/3500 11.22\n\n——引用 2026-11-05 16:06 杨恺怡 mID=quoted-inquiry——\nNingbo to Chennai?\n一大一小",
                            柜型="20GP", 海运费USD="3300", 船司="TSL", 起运港="Ningbo", 目的港="Chennai")
        ids = db.stage_pending(self.conn, self.master, "rates", [reply], auto_suggest=False)
        pending = self.conn.execute(
            "SELECT action,target_key,payload FROM pending_records WHERE id=?", (ids[0],)).fetchone()
        payload = json.loads(pending["payload"])
        self.assertNotEqual(pending["action"], "duplicate_review")
        self.assertNotIn("_重复标记", payload)
        self.assertNotIn("_重复目标", payload)

    def test_space_identity_keeps_distinct_box_quantities(self):
        one = {"船司": "MCC", "起运港": "Qingdao", "目的港": "Haiphong",
               "航线": "", "柜型": "40HQ/HC", "船名航次": "",
               "舱位类型": "现舱", "箱量": "1", "箱型箱量": "1*40HQ"}
        four = dict(one, 箱量="4", 箱型箱量="4*40HQ")
        self.assertNotEqual(db._pending_identity("space", one), db._pending_identity("space", four))

    def test_rate_identity_keeps_distinct_transit_days(self):
        short = self.record("transit-10", "2099-05-01", "2099-05-07")
        short.update({"船司": "SITC", "起运港": "Tianjin", "目的港": "Qui Nhon",
                      "柜型": "40GP", "海运费USD": 2150, "T/T航程": "10"})
        long = dict(short, **{"T/T航程": "30"})
        self.assertNotEqual(db._pending_identity("rates", short), db._pending_identity("rates", long))


if __name__ == "__main__":
    unittest.main()
