import sqlite3
import unittest

import manualdb
from ops.sync_company_port_mappings import apply_plan, plan_mappings


class CompanyPortMappingSyncTests(unittest.TestCase):
    def test_plan_accepts_matched_same_code_and_one_strong_similar_candidate(self):
        report = {"rows": [
            {"local": {"name": "Shanghai"}, "result": {"status": "matched", "company": {
                "id": 8951, "code": "CNSHA", "name": "SHANGHAI"}}},
            {"local": {"name": "Port Elizabeth(US)"}, "result": {
                "status": "no_match", "candidate_evidence": {"same_code": [
                    {"id": 1017671, "code": "USPEB", "name": "PORT ELIZABETH,NJ"}],
                    "similar_name": []}}},
            {"local": {"name": "Chicago"}, "result": {
                "status": "no_match", "candidate_evidence": {"same_code": [], "similar_name": [
                    {"id": 1976, "code": "USCHI", "name": "CHICAGO,IL"}]}}},
            {"local": {"name": "Belgrade"}, "result": {
                "status": "no_match", "candidate_evidence": {"same_code": [], "similar_name": [
                    {"id": 1, "code": "A", "name": "BELGRADE"},
                    {"id": 2, "code": "B", "name": "BELGRADE,ME"}]}}},
        ]}
        ports = [{"name": name, "active": 1}
                 for name in ("Shanghai", "Port Elizabeth(US)", "Chicago", "Belgrade")]

        plan = plan_mappings(report, ports)

        self.assertEqual(
            ["Chicago", "Port Elizabeth(US)", "Shanghai"],
            [row["local_name"] for row in plan["rows"]],
        )
        self.assertEqual(["Belgrade"], [row["local_name"] for row in plan["skipped"]])

    def test_apply_is_idempotent_for_confirmed_mapping(self):
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        manualdb.init_schema(connection)
        plan = {"rows": [{"local_name": "Shanghai", "company_id": 8951,
                          "company_code": "CNSHA", "company_name": "SHANGHAI",
                          "country": "CN", "match_method": "matched"}]}
        try:
            first = apply_plan(connection, 99, plan)
            second = apply_plan(connection, 99, plan)
            row = connection.execute(
                "SELECT status,revision FROM company_mappings WHERE business_user_id=99 AND local_name='Shanghai'"
            ).fetchone()
            self.assertEqual(["Shanghai"], first["inserted"])
            self.assertEqual(["Shanghai"], second["unchanged"])
            self.assertEqual(("confirmed", 1), (row["status"], row["revision"]))
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
