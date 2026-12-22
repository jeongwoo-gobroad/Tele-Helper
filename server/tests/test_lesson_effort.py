import os
import unittest
from unittest.mock import patch

from checks import lesson_effort


class EffortTests(unittest.TestCase):
    def test_unique_examples_cover_both_languages(self):
        mixed = list(lesson_effort.cases())
        starts = list(lesson_effort.openings())
        self.assertEqual(len(mixed), 60)
        self.assertEqual(len(starts), 54)
        self.assertEqual(len({case[0] for case in mixed + starts}), 114)
        self.assertEqual(len({tuple(options.values()) for _, options, _ in starts}), 54)
        for _, options, history in starts:
            self.assertEqual(len(history), 1)
            self.assertEqual(bool(options["situation"]), history[0]["practice"] == "study")

    @patch.dict(os.environ, {"OPENAI_API_KEY": "mock"})
    @patch("checks.lesson_effort.common.stream_response")
    def test_rejected_preview_still_counts_usage_once(self, send):
        def respond(env, body, receive):
            self.assertNotIn("tools", body)
            self.assertEqual(body["reasoning"]["effort"], "low")
            receive({"type": "response.output_item.added", "output_index": 0,
                     "item": {"type": "message", "id": "example"}})
            receive({"type": "response.output_text.delta", "output_index": 0,
                     "item_id": "example", "delta": '{"text":"언어가 달라요."}'})
            return {"model": "gpt-6-luna", "usage": {"input_tokens": 25, "output_tokens": 7,
                    "input_tokens_details": {}, "output_tokens_details": {"reasoning_tokens": 1}}}

        send.side_effect = respond
        result = lesson_effort.measure((next(lesson_effort.openings()), "low"))
        send.assert_called_once()
        self.assertIn("error", result)
        self.assertEqual(result["default"], "none")
        self.assertEqual((result["input"], result["output"], result["reasoning"]), (25, 7, 1))
