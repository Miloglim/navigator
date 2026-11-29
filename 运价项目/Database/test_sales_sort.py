"""Sales ordering checks on disposable databases, including pagination and cache reuse."""
import sqlite3
import unittest
from copy import deepcopy
from unittest.mock import patch
import manualdb
from services.sales_sort import sort_sales_groups

def seed_sales_sort(connection):
    # Keep fixtures in the future so the grouped query's real expiry filter
    # does not make this ordering test depend on the calendar date.
    specs = [("A", 500, "2099-11-03", "2099-10-02", "2099-11-30", "2026-09-29 12:00:00"),
             ("B", 100, "2099-11-01", "2099-10-01", "2099-10-31", "2026-09-29 11:00:00"),
             ("C", 300, "2099-11-02", "2099-10-01", "2099-10-15", "2026-09-29 10:00:00"),
             ("D", None, "", "2099-10-01", "2099-11-30", ""),
             ("E", 0, "2099-11-01", "2099-10-01", "2099-10-15", "2026-09-29 09:00:00")]
    for kind in ("rates", "space"):
        for label, price, etd, start, end, stamp in specs:
            for ctype in (("20GP", "40GP", "40HQ/HC", "40NOR") if kind == "rates" else ("40HQ/HC",)):
                data = dict(entry_id=kind+label+ctype, content_key=kind+label+ctype,record_type=kind,
                            pod=label,pol="Tianjin",carrier="CMA",route="Test",container_type=ctype,
                            price_usd=price,etd=etd,valid_from=start,valid_to=end,synced_at=stamp,
                            message_time="2026-09-29 08:00:00",status="当前生效" if kind == "rates" else "当前有效")
                connection.execute("INSERT INTO freight_items ("+",".join(data)+") VALUES ("+",".join("?" for _ in data)+")",tuple(data.values()))
    connection.commit()

def verify_sales_sort(case, connection):
    today_patcher = patch.object(manualdb, "today_cn", return_value="2099-10-15")
    today_patcher.start()
    case.addCleanup(today_patcher.stop)
    manualdb._GROUPED_CACHE.clear()
    seed_sales_sort(connection)
    master=manualdb.Master(connection)
    def flat(field, direction, offset=0, limit=20):
        return manualdb.query(connection,master,"space",dict(sort=field,direction=direction,limit=str(limit),offset=str(offset)))["rows"]
    def grouped(field, direction, offset=0, limit=20):
        return manualdb.query_grouped(connection,master,"rates",dict(sort=field,direction=direction,limit=str(limit),offset=str(offset)))["groups"]
    def labels(rows, group=False):
        return [r["current"]["pod"] if group else r["pod"] for r in rows]
    for field in ("price_20gp", "price_40gp", "price_40hq", "price_40nor"):
        case.assertEqual(labels(grouped(field,"asc"),True),["E","B","C","A","D"])
        case.assertEqual(labels(grouped(field,"desc"),True),["A","C","B","E","D"])
        case.assertEqual(labels(grouped(field,"asc",2,2),True),["C","A"])
    case.assertEqual(labels(flat("price","asc")),["E","B","C","A","D"])
    case.assertEqual(labels(flat("price","desc",2,2)),["B","E"])
    case.assertEqual(labels(flat("synced_at","desc")),["A","B","C","E","D"])
    case.assertEqual(labels(grouped("synced_at","asc"),True),["E","C","B","A","D"])
    case.assertEqual(labels(flat("validity","asc"))[-2:],["D","A"])
    case.assertEqual(labels(grouped("validity","asc"),True)[:2],["E","C"])
    case.assertEqual(labels(grouped("validity","desc"),True),["A","D","B","E","C"])
    case.assertEqual(labels(grouped("etd","desc"),True),["A","C","E","B","D"])
    case.assertEqual(labels(flat("etd","asc"))[-2:],["A","D"])
    baseline=manualdb.query_grouped(connection,master,"rates",{})
    grouped("price_20gp","asc");grouped("price_20gp","desc")
    case.assertEqual(manualdb.query_grouped(connection,master,"rates",{}),baseline)
    groups=grouped("price_20gp","asc",0,2)
    case.assertEqual(len(groups),2);case.assertEqual(len(groups[0]["current"]["cab"]),4)
    for bad in ({"sort":"price; DROP TABLE freight_items"},{"sort":"price","direction":"sideways"}):
        with case.assertRaises(ValueError):manualdb.query(connection,master,"space",bad)
    case.assertEqual(connection.execute("SELECT COUNT(*) FROM freight_items").fetchone()[0],25)

class SalesSortTests(unittest.TestCase):
    def test_include_expired_keeps_current_and_marks_only_expired_rows(self):
        connection=sqlite3.connect(":memory:");connection.row_factory=sqlite3.Row
        try:
            manualdb.init_schema(connection)
            rows=[
                ("current","current","CUR","当前生效","2026-10-01","2099-12-31"),
                ("recent","recent","RECENT","当前生效","2026-09-01","2026-10-07"),
                ("ancient","ancient","ANCIENT","当前生效","2026-08-01","2026-10-06"),
                ("covered","covered","COVERED","已被覆盖","2026-09-01","2026-10-01"),
            ]
            connection.executemany(
                "INSERT INTO freight_items(entry_id,content_key,record_type,pol,pod,carrier,container_type,price_usd,status,valid_from,valid_to,message_time) VALUES(?,?,'rates','Shanghai',?,'MSC','20GP',1000,?,?,?,'2026-10-01 08:00:00')",
                rows)
            connection.commit()
            master=manualdb.Master(connection)
            with patch.object(manualdb,"today_cn",return_value="2026-11-05"):
                current=manualdb.query_grouped(connection,master,"rates",{"limit":"20"})
                included=manualdb.query_grouped(connection,master,"rates",{"limit":"20","include_expired":"1"})
                flat=manualdb.query(connection,master,"rates",{"limit":"20","include_expired":"1"})
            current_rows={group["current"]["pod"]:group["current"] for group in current["groups"]}
            included_rows={group["current"]["pod"]:group["current"] for group in included["groups"]}
            flat_rows={row["pod"]:row for row in flat["rows"]}
            self.assertEqual(set(current_rows),{"CUR"})
            self.assertEqual(set(included_rows),{"CUR","RECENT"})
            self.assertFalse(included_rows["CUR"]["expired"])
            self.assertTrue(included_rows["RECENT"]["expired"])
            self.assertFalse(flat_rows["CUR"]["expired"])
            self.assertTrue(flat_rows["RECENT"]["expired"])
            self.assertNotIn("ANCIENT",flat_rows)
            self.assertNotIn("COVERED",flat_rows)
        finally:
            connection.close();manualdb._GROUPED_CACHE.clear()

    def test_sqlite_global_sort_before_pagination(self):
        connection=sqlite3.connect(":memory:");connection.row_factory=sqlite3.Row
        try:
            manualdb.init_schema(connection);verify_sales_sort(self,connection)
        finally:connection.close();manualdb._GROUPED_CACHE.clear()

    def test_grouped_result_is_not_silently_truncated(self):
        count = 10001
        connection=sqlite3.connect(":memory:");connection.row_factory=sqlite3.Row
        try:
            manualdb.init_schema(connection);manualdb._GROUPED_CACHE.clear()
            connection.executemany("INSERT INTO freight_items(entry_id,content_key,record_type,pod,carrier,container_type,price_usd,status,valid_from,valid_to) VALUES(?,?,'rates',?,'CMA','20GP',?,'当前生效','2000-01-01','2099-12-31')",
                                   (("bulk-"+str(i),"bulk-"+str(i),"P"+str(i),count-i) for i in range(count)))
            connection.commit()
            result=manualdb.query_grouped(connection,manualdb.Master(connection),"rates",{"sort":"price_20gp","direction":"asc","limit":"1"})
            self.assertEqual(result["total"],count)
            self.assertEqual(result["groups"][0]["current"]["pod"],"P10000")
        finally:connection.close();manualdb._GROUPED_CACHE.clear()

    def test_grouped_preview_reads_and_returns_one_page_only(self):
        connection=sqlite3.connect(":memory:");connection.row_factory=sqlite3.Row
        try:
            manualdb.init_schema(connection);manualdb._GROUPED_CACHE.clear()
            seed_sales_sort(connection)
            connection.executemany(
                "INSERT INTO freight_items(entry_id,content_key,record_type,pod,carrier,container_type,price_usd,status,valid_from,valid_to,message_time) VALUES(?,?,'rates',?,'CMA','20GP',?,'当前生效','2099-01-01','2099-12-31','2026-09-30 08:00:00')",
                (("preview-"+str(i),"preview-"+str(i),"PV"+str(i),1000+i) for i in range(300)))
            connection.commit()
            with patch.object(manualdb,"annotate_publishers",wraps=manualdb.annotate_publishers) as annotate:
                result=manualdb.query_grouped(connection,manualdb.Master(connection),"rates",
                                              {"preview":"1","limit":"2"})
            self.assertEqual(annotate.call_count,1,"preview must stop after its first full scan batch")
            self.assertEqual(len(annotate.call_args.args[1]),200)
            self.assertTrue(result["preview"])
            self.assertEqual(result["total"],2)
            self.assertEqual(len(result["groups"]),2)
            self.assertTrue(all(not group["history"] for group in result["groups"]))
        finally:connection.close();manualdb._GROUPED_CACHE.clear()

    def test_history_and_missing_values_stay_attached(self):
        groups=[{"current":{"cab":{"20GP":200}},"history":[{"entry_id":"old-a"}]},
                {"current":{"cab":{"20GP":100}},"history":[{"entry_id":"old-b"}]}]
        before=deepcopy(groups)
        ordered=sort_sales_groups(groups,{"sort":"price_20gp","direction":"asc"})
        self.assertEqual(ordered[0]["history"][0]["entry_id"],"old-b");self.assertEqual(groups,before)

    def test_selected_group_sort_is_primary_with_message_time_as_tiebreaker(self):
        groups=[
            {"current":{"pod":"latest-high","message_time":"2026-10-02 12:00:00","cab":{"20GP":500}},"history":[]},
            {"current":{"pod":"old-low","message_time":"2026-10-01 12:00:00","cab":{"20GP":100}},"history":[]},
            {"current":{"pod":"latest-low","message_time":"2026-10-02 12:00:00","cab":{"20GP":200}},"history":[]},
        ]
        ascending=sort_sales_groups(groups,{"sort":"price_20gp","direction":"asc"})
        self.assertEqual([group["current"]["pod"] for group in ascending],["old-low","latest-low","latest-high"])
        descending=sort_sales_groups(groups,{"sort":"price_20gp","direction":"desc"})
        self.assertEqual([group["current"]["pod"] for group in descending],["latest-high","latest-low","old-low"])

    def test_group_price_sort_uses_active_feedback_suggestion(self):
        connection=sqlite3.connect(":memory:");connection.row_factory=sqlite3.Row
        try:
            manualdb.init_schema(connection);manualdb._GROUPED_CACHE.clear()
            rows=[("frt_a","A",100),("frt_b","B",200),("frt_c","C",300)]
            connection.executemany(
                "INSERT INTO freight_items(entry_id,content_key,record_type,pod,carrier,container_type,price_usd,status,valid_from,valid_to,message_time) "
                "VALUES(?,?,'rates',?,'CMA','40HQ/HC',?,'当前生效','2000-01-01','2099-12-31','2026-10-01 08:00:00')",
                [(entry,entry,pod,price) for entry,pod,price in rows])
            connection.execute(
                "INSERT INTO item_feedback(id,submission_id,entry_id,field,old_value,suggested_value,author_user_id,author_name,note,created_at,status) "
                "VALUES('fbi_c','fb_c','frt_c','price_usd','300','50','usr_sales','销售甲','客户确认','2026-10-02 08:00:00','active')")
            connection.commit()
            master=manualdb.Master(connection)
            ascending=manualdb.query_grouped(connection,master,"rates",
                {"sort":"price_40hq","direction":"asc","limit":"2"})
            self.assertEqual([group["current"]["pod"] for group in ascending["groups"]],["C","A"])
            self.assertEqual(ascending["total"],3)
            descending=manualdb.query_grouped(connection,master,"rates",
                {"sort":"price_40hq","direction":"desc","limit":"20"})
            self.assertEqual([group["current"]["pod"] for group in descending["groups"]],["B","A","C"])
            connection.execute("UPDATE freight_items SET price_usd=310 WHERE entry_id='frt_c'")
            connection.commit();manualdb._GROUPED_CACHE.clear()
            stale=manualdb.query_grouped(connection,master,"rates",
                {"sort":"price_40hq","direction":"asc","limit":"20"})
            self.assertEqual([group["current"]["pod"] for group in stale["groups"]],["A","B","C"])
        finally:connection.close();manualdb._GROUPED_CACHE.clear()

    def test_flat_price_sort_is_primary_with_message_time_as_tiebreaker(self):
        connection=sqlite3.connect(":memory:");connection.row_factory=sqlite3.Row
        try:
            manualdb.init_schema(connection)
            rows=[("new-expensive","New",500,"2026-10-02 12:00:00"),("old-cheap","Old",100,"2026-10-01 12:00:00")]
            connection.executemany(
                "INSERT INTO freight_items(entry_id,content_key,record_type,pol,pod,carrier,container_type,price_usd,status,valid_from,valid_to,message_time) "
                "VALUES(?,?,'space','Tianjin',?,'CMA','40HQ/HC',?,'当前有效','2000-01-01','2099-12-31',?)",
                [(entry,entry,pod,price,stamp) for entry,pod,price,stamp in rows],
            )
            connection.commit()
            result=manualdb.query(connection,manualdb.Master(connection),"space",{"sort":"price","direction":"asc"})
            self.assertEqual([row["pod"] for row in result["rows"]],["Old","New"])
        finally:connection.close()

    def test_message_time_sort_is_supported_for_flat_and_grouped_results(self):
        connection=sqlite3.connect(":memory:");connection.row_factory=sqlite3.Row
        try:
            manualdb.init_schema(connection);manualdb._GROUPED_CACHE.clear()
            rows=[("older","Older","2026-10-01 08:00:00"),("newer","Newer","2026-10-02 08:00:00")]
            for kind in ("rates","space"):
                connection.executemany(
                    "INSERT INTO freight_items(entry_id,content_key,record_type,pod,carrier,container_type,price_usd,status,valid_from,valid_to,message_time) "
                    "VALUES(?,?,? ,?,'CMA','40HQ/HC',100,'当前生效','2000-01-01','2099-12-31',?)",
                    [(kind+entry,kind+entry,kind,pod,stamp) for entry,pod,stamp in rows])
            connection.execute("UPDATE freight_items SET status='当前有效' WHERE record_type='space'")
            connection.commit();master=manualdb.Master(connection)
            flat=manualdb.query(connection,master,"space",{"sort":"message_time","direction":"asc"})
            self.assertEqual([row["pod"] for row in flat["rows"]],["Older","Newer"])
            grouped=manualdb.query_grouped(connection,master,"rates",{"sort":"message_time","direction":"asc"})
            self.assertEqual([group["current"]["pod"] for group in grouped["groups"]],["Older","Newer"])
        finally:connection.close();manualdb._GROUPED_CACHE.clear()

    def test_explicit_group_sort_skips_default_preview_window(self):
        connection=sqlite3.connect(":memory:");connection.row_factory=sqlite3.Row
        try:
            manualdb.init_schema(connection)
            seed_sales_sort(connection)
            result=manualdb.query_grouped(connection,manualdb.Master(connection),"rates",
                                          {"preview":"1","sort":"price_20gp","direction":"asc","limit":"2"})
            self.assertEqual(result["total"],5)
            self.assertNotIn("preview",result)
            self.assertEqual([group["current"]["pod"] for group in result["groups"]],["E","B"])
        finally:connection.close();manualdb._GROUPED_CACHE.clear()

if __name__ == "__main__":unittest.main()
