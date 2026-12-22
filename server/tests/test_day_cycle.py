import csv
import io
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

from checks.day_cost import MODEL, SEARCH, TRANSCRIBE, compare, expected, units
from checks.day_cycle import Meter
from checks.day_samples import CHAT, PRACTICE
from tele.services import lesson


class DayCycleTests(unittest.TestCase):
    def test_workload(self):
        lines = []
        for _, language, practice, level, situation, phrases in PRACTICE:
            lesson.validate(language, level, situation, practice)
            self.assertEqual(len(phrases), 15)
            lines.extend(phrases)
        self.assertEqual(len(set(lines)), 60)
        self.assertEqual([web for _, web in CHAT], [False, False, True])

    def test_offline_and_lesson_web_blocked_before_send(self):
        send = Mock()
        meter = Meter(io.StringIO(), False)
        with self.assertRaises(RuntimeError):
            meter.request("answer", {"model": MODEL}, send)
        meter.live, meter.session = True, "ja-talk"
        with self.assertRaises(RuntimeError):
            meter.request("answer", {"model": MODEL, "tools": [{"type": "web_search"}]}, send)
        send.assert_not_called()

    def test_no_automatic_replay_or_logging_content(self):
        log = io.StringIO()
        meter = Meter(log, True)
        send = Mock(side_effect=TimeoutError("redacted"))
        with self.assertRaises(TimeoutError):
            meter.request("answer", {"model": MODEL, "input": "redacted"}, send)
        with self.assertRaises(RuntimeError):
            meter.request("answer", {"model": MODEL}, send)
        send.assert_called_once()
        self.assertNotIn("redacted", log.getvalue())
        self.assertEqual(json.loads(log.getvalue())["event"], "send")

    def test_separate_cache_write_read_and_reasoning(self):
        receipt = {
            "kind": "answer", "model": MODEL, "actions": ["search", "open_page"],
            "usage": {
                "input_tokens": 1500, "output_tokens": 90,
                "input_tokens_details": {"cached_tokens": 200, "cache_write_tokens": 300,
                                         "cache_write_tokens_details": {"ttl_12h_tokens": 100}},
                "output_tokens_details": {"reasoning_tokens": 12},
            },
        }
        self.assertEqual(units(receipt), {
            f"{MODEL}, input": 1000, f"{MODEL}, cached input": 200, f"{MODEL}, output": 90,
            f"{MODEL}, cache writes": 200, f"{MODEL}, cache writes - 12hr": 100, SEARCH: 1,
        })

    def setUp(self):
        key = {"session": "chat1", "step": "open", "kind": "stt", "model": TRANSCRIBE,
               "utc": "2026-12-22T12:00:08+00:00"}
        self.rows = [
            {"event": "ready", "live": True}, dict(key, event="send"),
            dict(key, event="receipt", usage={"type": "duration", "seconds": 4}),
            {"event": "done", "calls": 1},
        ]
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def bill(self, filename, quantity, amount, project="test"):
        path = self.folder / filename
        with path.open("w", newline="", encoding="utf-8-sig") as output:
            writer = csv.writer(output)
            writer.writerow(["start_time_iso", "amount_value", "amount_currency", "quantity",
                             "line_item", "organization_id", "project_id"])
            writer.writerow(["2026-12-21", "", "", "", "", "", ""])
            writer.writerow(["2026-12-22", amount, "usd", quantity, TRANSCRIBE, "org", project])
        return path

    def test_before_after_same_project_exact_usd(self):
        before = self.bill("before.csv", 9, "0.000675")
        after = self.bill("after.csv", 13, "0.000975")
        self.assertEqual(compare(self.rows, before, after), {TRANSCRIBE: (4, Decimal("0.000300"))})

    def test_unrelated_charges_and_missing_receipts_fail(self):
        before = self.bill("before.csv", 9, "0.000675")
        for qty, account in [(13, "other"), (14, "test"), (8, "test")]:
            with self.subTest(qty=qty), self.assertRaises(ValueError):
                compare(self.rows, before, self.bill("after.csv", qty, "0.000975", account))
        for rows in (self.rows[:-1], self.rows[:2] + self.rows[-1:], self.rows[:2] + self.rows[1:]):
            with self.assertRaises(ValueError):
                expected(rows)

    def test_earlier_segment_requires_unique_sessions_and_complete_receipts(self):
        before = self.bill("before.csv", 9, "0.000675")
        after = self.bill("after.csv", 17, "0.001275")
        previous = [dict(row, session="chat2") for row in self.rows[:-1]]
        result = compare(self.rows, before, after, [previous])
        self.assertEqual(result[TRANSCRIBE], (8, Decimal("0.0006")))
        for part in (previous[:-1], self.rows[:-1]):
            with self.assertRaises(ValueError):
                compare(self.rows, before, after, [part])
