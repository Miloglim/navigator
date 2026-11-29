"""Account-scoped sales port habit ranking on isolated SQLite databases."""
import hashlib
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from datetime import date
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import manualdb
import manual_server
from core.sales_port_habit_contracts import SALES_PORT_HABITS_ROUTE
from ops import sales_port_habits
from services.sales_port_habits import summarize_port_habits
from transport.access_rules import authorize


def seed_ports(connection):
    connection.executemany(
        "INSERT INTO ports(name,kind,active) VALUES(?,?,1)",
        [("Shanghai", "both"), ("Ningbo", "both"), ("Santos", "pod")],
    )
    connection.execute(
        "INSERT INTO port_groups(name,label,aliases,members,specials,kind,active) "
        "VALUES('East Coast','East Coast','',?,'','pod',1)",
        ("Santos",),
    )
    connection.executemany(
        "INSERT INTO carriers(code,name_en,aliases,active) VALUES(?,?,?,1)",
        [("MSK", "MAERSK", ""), ("CMA", "CMA CGM", "达飞")],
    )
    connection.commit()


def add_event(connection, user_id, event_date, created_at, pol="", pod="", carrier="", client_id=""):
    connection.execute(
        "INSERT INTO user_activity_events(event_id,user_id,role,event_type,event_date,"
        "properties_json,client_event_id,created_at) VALUES(?,?,?,?,?,?,?,?)",
        ("act_" + client_id, user_id, "sales", "sales_search", event_date,
         json.dumps({"pol": pol, "pod": pod, "carrier": carrier}, ensure_ascii=False),
         client_id, created_at),
    )


class SalesPortHabitServiceTests(unittest.TestCase):
    def setUp(self):
        manualdb.invalidate_master()
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        manualdb.init_schema(self.connection)
        seed_ports(self.connection)

    def tearDown(self):
        self.connection.close()
        manualdb.invalidate_master()

    def test_counts_sides_once_per_search_and_uses_ninety_day_window(self):
        add_event(self.connection, "usr_one", "2026-10-29", "2026-10-29T14:00:00+08:00",
                  pol="Shanghai,Shanghai,Ningbo", pod="Santos", carrier="MSK", client_id="one")
        add_event(self.connection, "usr_one", "2026-10-28", "2026-10-28T14:00:00+08:00",
                  pol="Shanghai", pod="East Coast", carrier="CMA,MSK", client_id="two")
        add_event(self.connection, "usr_one", "2026-07-30", "2026-07-30T14:00:00+08:00",
                  pol="Ningbo", pod="Santos", carrier="MSK", client_id="old")
        add_event(self.connection, "usr_two", "2026-10-29", "2026-10-29T15:00:00+08:00",
                  pol="Ningbo", pod="Santos", carrier="CMA", client_id="other")
        self.connection.commit()

        result = sales_port_habits.read(
            self.connection, "usr_one", "8", "2026-10-29T18:00:00+08:00")
        self.assertEqual(result["window_days"], 30)
        self.assertEqual(result["half_life_days"], 7)
        self.assertEqual([(row["name"], row["count"]) for row in result["pol"]],
                         [("Shanghai", 2), ("Ningbo", 1)])
        self.assertEqual([(row["name"], row["kind"]) for row in result["pod"]],
                         [("Santos", "port"), ("East Coast", "port_group")])
        self.assertEqual([(row["name"], row["count"]) for row in result["carrier"]],
                         [("MSK", 2), ("CMA", 1)])

    def test_recent_usage_outranks_older_raw_count(self):
        for index in range(5):
            add_event(self.connection, "usr_one", "2026-10-01",
                      "2026-10-01T10:00:%02d+08:00" % index,
                      carrier="CMA", client_id="old_cma_%d" % index)
        for index in range(3):
            add_event(self.connection, "usr_one", "2026-10-29",
                      "2026-10-29T10:00:%02d+08:00" % index,
                      carrier="MSK", client_id="new_msk_%d" % index)
        self.connection.commit()
        result = sales_port_habits.read(
            self.connection, "usr_one", "8", "2026-10-29T18:00:00+08:00")
        self.assertEqual([(row["name"], row["count"]) for row in result["carrier"]],
                         [("MSK", 3), ("CMA", 5)])
        self.assertEqual([row["score"] for row in result["carrier"]], [3.0, 0.312])

    def test_recent_burst_outranks_legacy_volume_but_one_off_does_not(self):
        def event(day, pod=''):
            return {'properties': {'pol': '', 'pod': pod, 'carrier': ''}, 'event_date': day,
                    'created_at': day + 'T12:00:00+08:00'}
        def resolve(_side, token):
            return {'Chittagong': ('Chittagong', 'port'), 'Santos': ('Santos', 'port')}.get(token)
        recent_empty = [event('2026-10-31') for _ in range(17)]
        legacy = [event('2026-10-28', 'Santos') for _ in range(60)]
        burst = summarize_port_habits(
            [event('2026-10-31', 'Chittagong') for _ in range(3)] + recent_empty + legacy,
            resolve, limit=8, as_of=date(2026, 10, 31))
        self.assertEqual(burst['pod'][0]['name'], 'Chittagong')
        self.assertEqual(burst['pod'][0]['recent_count'], 3)
        self.assertEqual(burst['recent_days'], 1)
        self.assertEqual(burst['recent_burst_min'], 3)
        one_off = summarize_port_habits(
            [event('2026-10-31', 'Chittagong')] + recent_empty + legacy,
            resolve, limit=8, as_of=date(2026, 10, 31))
        self.assertEqual(one_off['pod'][0]['name'], 'Santos')
        self.assertEqual(one_off['pod'][1]['recent_count'], 1)

    def test_limit_and_malformed_legacy_rows_are_handled(self):
        add_event(self.connection, "usr_one", "2026-10-29", "2026-10-29T14:00:00+08:00",
                  pol="Shanghai,Ningbo", pod="Santos", client_id="valid")
        self.connection.execute(
            "INSERT INTO user_activity_events(event_id,user_id,role,event_type,event_date,"
            "properties_json,client_event_id,created_at) VALUES(?,?,?,?,?,?,?,?)",
            ("act_bad", "usr_one", "sales", "sales_search", "2026-10-29", "{broken",
             "bad", "2026-10-29T15:00:00+08:00"),
        )
        self.connection.commit()
        result = sales_port_habits.read(
            self.connection, "usr_one", "1", "2026-10-29T18:00:00+08:00")
        self.assertEqual(len(result["pol"]), 1)
        self.assertEqual(result["pol"][0]["name"], "Ningbo")

    def test_route_is_human_only(self):
        self.assertTrue(authorize("GET", SALES_PORT_HABITS_ROUTE, "sales")["ok"])
        self.assertTrue(authorize("GET", SALES_PORT_HABITS_ROUTE, "operator")["ok"])
        self.assertFalse(authorize("GET", SALES_PORT_HABITS_ROUTE)["ok"])
        self.assertFalse(authorize("GET", SALES_PORT_HABITS_ROUTE, agent=True)["ok"])


class SalesPortHabitHttpTests(unittest.TestCase):
    def setUp(self):
        manualdb.invalidate_master()
        self.temp = tempfile.TemporaryDirectory()
        db = Path(self.temp.name) / "habits.db"
        connection = manualdb.connect(db)
        try:
            seed_ports(connection)
            connection.executemany(
                "INSERT INTO operators(user_id,name,role,active,password_hash) VALUES(?,?,?,1,?)",
                [("usr_one", "sales-one", "sales", "fixture-hash"),
                 ("usr_two", "sales-two", "sales", "fixture-hash")],
            )
            for name in ("sales-one", "sales-two"):
                token = "fixture-" + name
                connection.execute(
                    "INSERT INTO auth_sessions(token_hash,operator_name,client_ip,expires_at,created_at) "
                    "VALUES(?,?,?,?,?)",
                    (hashlib.sha256(token.encode()).hexdigest(), name, "127.0.0.1",
                     int(time.time()) + 3600, manualdb.now_cn()),
                )
            add_event(connection, "usr_one", "2026-10-29", "2026-10-29T14:00:00+08:00",
                      pol="Shanghai,Ningbo", pod="Santos", carrier="MSK", client_id="one")
            add_event(connection, "usr_two", "2026-10-29", "2026-10-29T15:00:00+08:00",
                      pol="Ningbo", pod="Santos", carrier="CMA", client_id="two")
            connection.commit()
        finally:
            connection.close()
        self.config = dict(manual_server.CFG)
        manual_server.CFG.update(db=str(db), backend="sqlite", token="fixture-agent")
        self.server = manual_server.FreightHTTPServer(("127.0.0.1", 0), manual_server.Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:" + str(self.server.server_port)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        manual_server.CFG.update(self.config)
        self.temp.cleanup()
        manualdb.invalidate_master()

    def request(self, path, token=None, agent=False):
        headers = {"Origin": self.base}
        if token:
            headers["Cookie"] = "freight_session=fixture-" + token
        if agent:
            headers["x-push-token"] = "fixture-agent"
        request = Request(self.base + path, headers=headers, method="GET")
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            return error.code, json.load(error)

    def test_http_binds_identity_and_does_not_expose_other_accounts(self):
        status, one = self.request(SALES_PORT_HABITS_ROUTE, "sales-one")
        self.assertEqual(status, 200)
        self.assertEqual([row["name"] for row in one["data"]["pol"]], ["Ningbo", "Shanghai"])
        status, two = self.request(SALES_PORT_HABITS_ROUTE + "?limit=1", "sales-two")
        self.assertEqual(status, 200)
        self.assertEqual([row["name"] for row in two["data"]["pol"]], ["Ningbo"])
        self.assertEqual([(row["name"], row["count"]) for row in one["data"]["carrier"]],
                         [("MSK", 1)])
        self.assertEqual([(row["name"], row["count"]) for row in two["data"]["carrier"]],
                         [("CMA", 1)])
        self.assertEqual(self.request(SALES_PORT_HABITS_ROUTE)[0], 401)
        self.assertEqual(self.request(SALES_PORT_HABITS_ROUTE, agent=True)[0], 403)


if __name__ == "__main__":
    unittest.main()
