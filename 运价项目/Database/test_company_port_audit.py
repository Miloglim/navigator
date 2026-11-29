import unittest

from ops.audit_company_ports import candidate_evidence, classify, duplicate_company_ids, normalized


class CompanyPortAuditTests(unittest.TestCase):
    def test_name_comparison_ignores_accents_and_punctuation(self):
        self.assertEqual(normalized("Ancón"), "ancon")
        self.assertEqual(normalized("Agios Nikólaos, Kríti"), "agiosnikolaoskriti")
        comparison = classify(
            {"name": "Ancón", "name_en": "Ancón", "name_cn": "", "aliases": "PEANC", "locode_ref": "PEANC"},
            {"code": "PEANC", "enName": "ANCON", "cnName": None, "type": 11},
        )
        self.assertEqual(comparison, {"name_status": "canonical", "code_status": "same"})

    def test_candidate_evidence_separates_code_and_similar_name(self):
        port = {"name": "Afognak", "locode_ref": "USAFK"}
        candidates = [{"id": 1, "code": "USAFK", "enName": "AFOGNAK,AK", "type": 11}]
        self.assertEqual(candidate_evidence(port, candidates)["same_code"][0]["id"], 1)

        candidates = [{"id": 2, "code": "BEBGA", "enName": "BELGRADE", "type": 11}]
        self.assertEqual(candidate_evidence({"name": "Belgrade", "locode_ref": ""}, candidates)
                         ["similar_name"][0]["id"], 2)

    def test_duplicate_company_port_ids_are_reported(self):
        rows = [
            {"local": {"name": "Caldera(CR)"}, "result": {"company": {"id": 20456}}},
            {"local": {"name": "Puerto Caldera"}, "result": {"company": {"id": 20456}}},
        ]
        self.assertEqual(duplicate_company_ids(rows), {"20456": ["Caldera(CR)", "Puerto Caldera"]})


if __name__ == "__main__":
    unittest.main()
