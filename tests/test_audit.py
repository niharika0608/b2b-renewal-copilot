import json
import tempfile
import unittest
from pathlib import Path

from src.audit import append_event, edit_ratio, levenshtein, read_events, text_sha256


class EditRatioTests(unittest.TestCase):
    def test_levenshtein_basic(self):
        self.assertEqual(levenshtein("kitten", "sitting"), 3)
        self.assertEqual(levenshtein("", "abc"), 3)
        self.assertEqual(levenshtein("same", "same"), 0)

    def test_unchanged_draft_has_zero_edit_ratio(self):
        self.assertEqual(edit_ratio("Hello there", "Hello there"), 0.0)

    def test_ratio_is_relative_to_draft_length(self):
        self.assertAlmostEqual(edit_ratio("abcd", "abce"), 0.25)

    def test_empty_draft_does_not_divide_by_zero(self):
        self.assertEqual(edit_ratio("", "new text"), len("new text"))


class AuditLogTests(unittest.TestCase):
    def test_events_are_appended_and_read_back_in_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "logs" / "audit.jsonl"
            append_event({"event": "first"}, path=path)
            append_event({"event": "second"}, path=path)
            events = read_events(path)
        self.assertEqual([e["event"] for e in events], ["first", "second"])
        self.assertIn("timestamp_utc", events[0])

    def test_missing_log_reads_as_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(read_events(Path(tmp) / "none.jsonl"), [])

    def test_each_line_is_valid_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            append_event({"event": "x", "text": "₹25,000"}, path=path)
            line = path.read_text(encoding="utf-8").strip()
        self.assertEqual(json.loads(line)["text"], "₹25,000")

    def test_draft_text_is_stored_as_hash_only(self):
        self.assertEqual(len(text_sha256("Dear merchant")), 64)
        self.assertNotIn("Dear merchant", text_sha256("Dear merchant"))


if __name__ == "__main__":
    unittest.main()
