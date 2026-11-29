import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = Path(__file__).with_name("preflight_history_validity.py")
SPEC = importlib.util.spec_from_file_location("history_preflight", MODULE_PATH)
history_preflight = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(history_preflight)


class HistoryPreflightTests(unittest.TestCase):
    def test_compact_month_range_is_filtered_when_expired(self):
        message = {
            "messageId": "m1",
            "createTime": "2026-10-21 09:00:00",
            "content": "VALID 1-7 OCT USD500",
        }
        decision, reason, valid_to = history_preflight.classify_message(message, "2026-10-31")
        self.assertEqual((decision, reason, valid_to), ("skip", "expired:explicit_validity", "2026-10-07"))

    def test_unknown_validity_remains_for_parsing(self):
        message = {
            "messageId": "m2",
            "createTime": "2026-10-21 09:00:00",
            "content": "case by case USD500",
        }
        decision, reason, valid_to = history_preflight.classify_message(message, "2026-10-31")
        self.assertEqual((decision, reason, valid_to), ("include", "validity_unknown", None))

    def test_attachment_is_never_filtered_by_text_validity(self):
        message = {
            "messageId": "m3",
            "createTime": "2026-10-21 09:00:00",
            "content": "VALID 1-7 OCT",
            "resourceRefs": [{"resourceId": "media-1", "resourceIdType": "mediaId"}],
        }
        decision, reason, valid_to = history_preflight.classify_message(message, "2026-10-31")
        self.assertEqual((decision, reason, valid_to), ("include", "attachment_or_quote", None))

    def test_multiple_etd_dates_remain_for_parsing(self):
        message = {
            "messageId": "m4",
            "createTime": "2026-10-21 09:00:00",
            "content": "ETD 10/22; ETD 11/08 USD500",
        }
        decision, reason, valid_to = history_preflight.classify_message(message, "2026-10-31")
        self.assertEqual((decision, reason), ("include", "multiple_date_evidence"))
        self.assertIsNone(valid_to)

    def test_unlabelled_numeric_range_is_not_treated_as_validity(self):
        message = {
            "messageId": "m5",
            "createTime": "2026-10-21 09:00:00",
            "content": "小柜货重超17.7吨小于22吨收USD150；ONE 11.1-11.7 成本更新",
        }
        decision, reason, valid_to = history_preflight.classify_message(message, "2026-10-31")
        self.assertEqual((decision, reason, valid_to), ("include", "unlabelled_validity", None))

    def test_ambiguous_numeric_etd_is_kept(self):
        message = {
            "messageId": "m6",
            "createTime": "2026-10-21 09:00:00",
            "content": "ETD 09/11/2026 USD500",
        }
        decision, reason, valid_to = history_preflight.classify_message(message, "2026-10-31")
        self.assertEqual((decision, reason, valid_to), ("include", "ambiguous_etd", None))

    def test_single_etd_with_other_sailing_dates_is_kept(self):
        message = {
            "messageId": "m7",
            "createTime": "2026-10-21 09:00:00",
            "content": "MSC TURKIYE ETD 10.22晚开10.29; 下一船 11.4 USD3000",
        }
        decision, reason, valid_to = history_preflight.classify_message(message, "2026-10-31")
        self.assertEqual((decision, reason, valid_to), ("include", "multiple_date_evidence", None))


if __name__ == "__main__":
    unittest.main()
