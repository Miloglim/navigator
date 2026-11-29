"""Bulk approval source boundaries; only disposable databases are written."""
import json
import sqlite3
import tempfile
import threading
import unittest
import urllib.request
import uuid
from pathlib import Path
from unittest.mock import patch

import manualdb as db
from test_port_routes import seed, quote


def stage(conn, master, mid, ctype="20GP", bad=False, kind="rates", sender="Alice"):
    record = dict(quote(), **{"消息ID": mid or "legacy-" + uuid.uuid4().hex, "柜型": ctype, "来源群": "bulk-test", "发送人": sender})
    if kind == "space":
        record.update({"船名航次": "TEST V001", "舱位类型": "现舱", "价格USD": "100"})
    if bad:
        record["船司"] = "UNKNOWN-BULK-TEST"
    ids = db.stage_pending(conn, master, kind, [record], auto_suggest=False, preserve_other_sources=True)
    if len(ids) != 1:
        raise AssertionError("fixture did not stage exactly one row")
    account=conn.execute('SELECT publisher_id FROM operators WHERE name=?',(sender,)).fetchone()
    publisher=conn.execute('SELECT publisher_id FROM pending_records WHERE id=?',(ids[0],)).fetchone()[0]
    if account and account['publisher_id'] != publisher:
        from test_publisher_identity import binding
        binding(conn,sender,publisher)
    if not mid:
        stored = json.loads(conn.execute("SELECT payload FROM pending_records WHERE id=?", (ids[0],)).fetchone()[0])
        stored["消息ID"] = mid
        encoded = json.dumps(stored)
        conn.execute("UPDATE pending_records SET payload=?,orig_payload=? WHERE id=?", (encoded, encoded, ids[0]))
        conn.commit()
    return ids[0]


def verify_group_gate(test, conn):
    seed(conn)
    db.invalidate_master()
    master = db.get_master(conn)
    good = [stage(conn, master, "whole", ct) for ct in ("20GP", "40HQ/HC")]
    held = []
    for mid in ("mixed", "normalized", "cross-kind"):
        stored_mid = "msg//normalized==" if mid == "normalized" else mid
        held.append(stage(conn, master, stored_mid))
        stage(conn, master, mid, "40HQ/HC", bad=True, kind="space" if mid == "cross-kind" else "rates")
    good.append(stage(conn, master, "rejected-sibling"))
    rejected = stage(conn, master, "rejected-sibling", "40HQ/HC", bad=True)
    conn.execute("UPDATE pending_records SET review_status='rejected' WHERE id=?", (rejected,))
    conn.commit()
    good.extend(stage(conn, master, mid, ct) for mid, ct in (("", "20GP"), (None, "40HQ/HC")))
    before = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM pending_records")}
    eligible = db.list_pending(conn, check="passed", whole_passed=True)
    test.assertEqual(eligible["total"], len(good))
    test.assertEqual({r["id"] for r in eligible["rows"]}, set(good))
    test.assertEqual(db.list_pending(conn, check="passed")["total"], len(good) + len(held))
    test.assertEqual(db.list_pending(conn, kind="space", check="passed", whole_passed=True)["total"], 0)
    result = db.approve_all_pending(conn, master, reviewed_by="bulk-fixture")
    test.assertEqual(result["approved"], len(good), result)
    test.assertEqual(result["approved_groups"], 4, result)
    test.assertEqual(result["held_by_group"], len(held))
    test.assertEqual(result["remaining_passed"], 0)
    for pid in held:
        test.assertEqual(dict(conn.execute("SELECT * FROM pending_records WHERE id=?", (pid,)).fetchone()), before[pid])
    test.assertEqual(db.approve_all_pending(conn, master)["approved"], 0)


def verify_atomic_recheck(test, conn):
    seed(conn)
    db.invalidate_master()
    master = db.get_master(conn)
    first = stage(conn, master, "stale-group")
    stale = stage(conn, master, "stale-group", "40HQ/HC")
    fresh = stage(conn, master, "fresh-group", "40NOR")
    old = dict(conn.execute("SELECT * FROM pending_records WHERE id=?", (first,)).fetchone())
    payload = json.loads(conn.execute("SELECT payload FROM pending_records WHERE id=?", (stale,)).fetchone()[0])
    payload["船司"] = "UNKNOWN-BULK-TEST"
    conn.execute("UPDATE pending_records SET payload=? WHERE id=?", (json.dumps(payload), stale))
    conn.commit()
    result = db.approve_all_pending(conn, master, reviewed_by="bulk-fixture")
    test.assertEqual(result["approved"], 1, result)
    test.assertEqual({row["id"] for row in result["skipped"]}, {first, stale})
    test.assertEqual(result["held_by_group"], 1)
    test.assertEqual(dict(conn.execute("SELECT * FROM pending_records WHERE id=?", (first,)).fetchone()), old)
    test.assertEqual(conn.execute("SELECT check_status FROM pending_records WHERE id=?", (stale,)).fetchone()[0], "failed")
    released = {row[0] for row in conn.execute("SELECT entry_id FROM freight_items")}
    test.assertEqual(released, {conn.execute("SELECT entry_id FROM pending_records WHERE id=?", (fresh,)).fetchone()[0]})


def verify_stale_noninteger_field_skips_group(test, conn):
    seed(conn)
    db.invalidate_master()
    master = db.get_master(conn)
    first = stage(conn, master, "stale-integer", kind="space")
    second = stage(conn, master, "stale-integer", ctype="40HQ/HC", kind="space")
    payload = json.loads(conn.execute("SELECT payload FROM pending_records WHERE id=?", (first,)).fetchone()[0])
    payload["亏舱费"] = "200USD"
    conn.execute("UPDATE pending_records SET payload=? WHERE id=?", (json.dumps(payload, ensure_ascii=False), first))
    conn.commit()

    result = db.approve_all_pending(conn, master, reviewed_by="bulk-fixture")

    test.assertTrue(result["ok"], result)
    test.assertEqual(result["approved"], 0)
    test.assertEqual({row["id"] for row in result["skipped"]}, {first, second})
    test.assertEqual(conn.execute("SELECT check_status FROM pending_records WHERE id=?", (first,)).fetchone()[0], "failed")
    errors = json.loads(conn.execute("SELECT errors FROM pending_records WHERE id=?", (first,)).fetchone()[0])
    test.assertTrue(any(error.get("field") == "亏舱费" for error in errors), errors)
    test.assertEqual(conn.execute("SELECT COUNT(*) FROM freight_items").fetchone()[0], 0)


def verify_dead_freight_currency_release(test, conn):
    seed(conn)
    db.invalidate_master()
    master = db.get_master(conn)
    for kind in ("rates", "space"):
        pid = stage(conn, master, "dead-freight-currency-" + kind, kind=kind)
        result = db.update_pending(conn, master, pid, {
            "亏舱费": "300",
            "亏舱费币种": "CNY",
        }, kind=kind, actor="fixture", commit=True)
        test.assertTrue(result["ok"], result)
        test.assertEqual(result["check_status"], "passed", result)
        released = db.approve_pending(conn, master, pid, reviewed_by="fixture")
        test.assertTrue(released["ok"], released)
        row = conn.execute(
            "SELECT dead_freight,dead_freight_currency FROM freight_items ORDER BY id DESC LIMIT 1"
        ).fetchone()
        test.assertEqual((row["dead_freight"], row["dead_freight_currency"]), (300, "CNY"))


def verify_ownership_gate(test, conn):
    seed(conn)
    for name in ("Alice", "Bob"):
        db.save_operator(conn, {"name": name, "role": "operator"})
    db.invalidate_master()
    master = db.get_master(conn)
    own = stage(conn, master, "shared-owner")
    stage(conn, master, "shared-owner", "40HQ/HC", sender="Bob")
    test.assertEqual(db.list_pending(conn, check="passed", viewer="Alice")["total"], 1)
    test.assertEqual(db.list_pending(conn, check="passed", viewer="Alice", whole_passed=True)["total"], 0)
    result = db.approve_all_pending(conn, master, viewer="Alice")
    test.assertEqual(result["approved"], 0)
    test.assertEqual(result["held_by_group"], 1)
    test.assertEqual(conn.execute("SELECT review_status FROM pending_records WHERE id=?", (own,)).fetchone()[0], "awaiting")
    test.assertEqual(db.approve_all_pending(conn, master)["approved"], 2)


def verify_partial_group_is_not_bulk_approved(test, conn):
    seed(conn)
    db.invalidate_master()
    master = db.get_master(conn)
    partial = stage(conn, master, "partial-source")
    partial_failed = stage(conn, master, "partial-source", "40HQ/HC", bad=True)
    normal = stage(conn, master, "normal-source")
    for pid in (partial, partial_failed):
        payload = json.loads(conn.execute("SELECT payload FROM pending_records WHERE id=?", (pid,)).fetchone()[0])
        payload.update({"message_partial_review": True, "message_partial_stage": "coverage",
                        "message_partial_reasons": ["覆盖未闭合"]})
        conn.execute("UPDATE pending_records SET payload=? WHERE id=?", (json.dumps(payload, ensure_ascii=False), pid))
    conn.commit()
    result = db.approve_all_pending(conn, master, reviewed_by="bulk-fixture")
    test.assertEqual(result["approved"], 1)
    test.assertEqual(conn.execute("SELECT review_status FROM pending_records WHERE id=?", (partial,)).fetchone()[0], "awaiting")
    test.assertEqual(conn.execute("SELECT review_status FROM pending_records WHERE id=?", (partial_failed,)).fetchone()[0], "awaiting")
    test.assertEqual(conn.execute("SELECT review_status FROM pending_records WHERE id=?", (normal,)).fetchone()[0], "approved")
    test.assertEqual(result["held_by_group"], 1)
    individual = db.approve_pending_ids(conn, master, [partial], kind="rates", reviewed_by="passed-only-review")
    test.assertTrue(individual["approved"][0]["res"]["ok"], individual)
    test.assertEqual(conn.execute("SELECT review_status FROM pending_records WHERE id=?", (partial,)).fetchone()[0], "approved")
    test.assertEqual(conn.execute("SELECT review_status FROM pending_records WHERE id=?", (partial_failed,)).fetchone()[0], "awaiting")


def verify_passed_partial_groups_are_released(test, conn):
    """Partial/edited labels stay releasable; only failed siblings block."""
    seed(conn)
    db.invalidate_master()
    master = db.get_master(conn)
    for index in range(10):
        message_id = f"partial-prefetch-{index}"
        first = stage(conn, master, message_id)
        second = stage(conn, master, message_id, "40HQ/HC")
        for pid in (first, second):
            payload = json.loads(conn.execute("SELECT payload FROM pending_records WHERE id=?", (pid,)).fetchone()[0])
            payload.update({"partial_review": True, "message_partial_review": True})
            conn.execute("UPDATE pending_records SET payload=? WHERE id=?",
                         (json.dumps(payload, ensure_ascii=False), pid))
    for index in range(10):
        message_id = f"edited-prefetch-{index}"
        first = stage(conn, master, message_id)
        stage(conn, master, message_id, "40HQ/HC")
        conn.execute("UPDATE pending_records SET edit_log=? WHERE id=?",
                     (json.dumps([{"actor": "agent", "field": "目的港", "old": "", "new": "Mundra"}]), first))
    conn.commit()
    with patch.object(db, "_load_pending_source_rows", wraps=db._load_pending_source_rows) as preload:
        result = db.approve_all_pending(conn, master, reviewed_by="bulk-fixture")
    preload.assert_called_once()
    test.assertEqual(result["approved"], 40)
    test.assertEqual(result["approved_groups"], 20)
    test.assertEqual(result["held_by_group"], 0)
    test.assertEqual(conn.execute("SELECT COUNT(*) FROM freight_items").fetchone()[0], 40)


def verify_http_bulk(test, connect):
    import manual_server
    conn = connect()
    try:
        seed(conn)
        for name in ("Alice", "Bob"):
            db.save_operator(conn, {"name": name, "role": "operator"})
        db.invalidate_master()
        master = db.get_master(conn)
        for ct in ("20GP", "40HQ/HC"):
            stage(conn, master, "http-whole", ct)
        stage(conn, master, "http-held")
        stage(conn, master, "http-held", "40HQ/HC", bad=True)
        stage(conn, master, "http-other", sender="Bob")
    finally:
        conn.close()
    session = {"user_id": "usr_bulk_fixture", "name": "Alice", "role": "operator"}
    with patch.object(manual_server, "conn", side_effect=connect), patch.object(manual_server.Handler, "_session", return_value=session), patch.object(manual_server, "log"):
        server = manual_server.FreightHTTPServer(("127.0.0.1", 0), manual_server.Handler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            base = "http://127.0.0.1:" + str(server.server_port)
            def call(path, payload=None):
                data = json.dumps(payload).encode() if payload is not None else None
                request = urllib.request.Request(base + path, data=data, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(request) as response:
                    return json.load(response)
            path = "/api/pending?status=awaiting&check=passed&kind=rates&limit=1"
            test.assertEqual(call(path)["total"], 3)
            test.assertEqual(call(path + "&whole_passed=1")["total"], 2)
            test.assertEqual(call(path + "&whole_passed=1&ownership=all")["total"], 3)
            result = call("/api/pending/approve_all", {"ownership": "mine"})
            test.assertEqual(result["approved"], 2)
            test.assertEqual(result["approved_groups"], 1)
            test.assertEqual(result["held_by_group"], 1)
            test.assertEqual(call(path + "&whole_passed=1")["total"], 0)
            test.assertEqual(call(path)["total"], 1)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


def verify_duplicate_content_key_batch(test, conn):
    seed(conn)
    db.invalidate_master()
    master = db.get_master(conn)
    first = stage(conn, master, "duplicate-content-key", "20GP")
    duplicate_entry = db.new_entry_id()
    conn.execute(
        "INSERT INTO pending_records(publisher_id,entry_id,kind,payload,origin,resolved,action,target_key,"
        "check_status,errors,warnings,review_status,final_key,reviewed_by,reviewed_at,note,created_at) "
        "SELECT publisher_id,?,kind,payload,origin,resolved,action,target_key,check_status,errors,warnings,"
        "review_status,final_key,reviewed_by,reviewed_at,note,created_at FROM pending_records WHERE id=?",
        (duplicate_entry, first),
    )
    conn.commit()
    ids = {row["id"] for row in conn.execute(
        "SELECT id FROM pending_records WHERE review_status='awaiting' AND kind='rates'")}
    test.assertEqual(len(ids), 2, "fixture must contain two identical pending products")
    result = db.approve_all_pending(conn, master, reviewed_by="bulk-fixture")
    test.assertEqual(result["approved"], 2, result)
    test.assertEqual(result["approved_groups"], 1, result)
    test.assertEqual(conn.execute("SELECT COUNT(*) FROM freight_items").fetchone()[0], 1,
                     "identical content keys must collapse to one production record")
    rows = list(conn.execute("SELECT id,final_key FROM pending_records WHERE id IN (?,?) ORDER BY id", tuple(sorted(ids))))
    test.assertEqual([row["final_key"] for row in rows], [rows[0]["final_key"]] * 2,
                     "both source rows should retain the same confirmed production key")


class WholeGroupBulkTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        db.init_schema(self.conn)

    def tearDown(self):
        self.conn.close()
        db.invalidate_master()

    def test_whole_source_gate_and_preserved_checks(self):
        verify_group_gate(self, self.conn)

    def test_stale_check_rolls_back_whole_group(self):
        verify_atomic_recheck(self, self.conn)

    def test_stale_noninteger_field_skips_group(self):
        verify_stale_noninteger_field_skips_group(self, self.conn)

    def test_dead_freight_currency_releases_for_rates_and_space(self):
        verify_dead_freight_currency_release(self, self.conn)

    def test_ownership_does_not_cut_a_group(self):
        verify_ownership_gate(self, self.conn)

    def test_partial_group_with_failed_member_stays_held(self):
        verify_partial_group_is_not_bulk_approved(self, self.conn)

    def test_edited_or_partial_groups_remain_bulk_eligible(self):
        verify_passed_partial_groups_are_released(self, self.conn)

    def test_http_count_matches_release(self):
        with tempfile.TemporaryDirectory(prefix="bulk-whole-http-") as directory:
            path = Path(directory) / "isolated.db"
            def connect():
                connection = sqlite3.connect(path)
                connection.row_factory = sqlite3.Row
                return connection
            connection = connect()
            db.init_schema(connection)
            connection.close()
            verify_http_bulk(self, connect)

    def test_duplicate_content_key_in_batch_is_idempotent(self):
        verify_duplicate_content_key_batch(self, self.conn)


if __name__ == "__main__":
    unittest.main()
