"""Drive the lesson capture runner against a simulated Responses transport."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import requests

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtGui import QFontDatabase, QImage
from PyQt6.QtWidgets import QApplication

from checks import lesson_walk as walk


def response(method, url, **options):
    payload = options["json"]
    items = []
    if "tools" in payload:
        items.append({"type": "web_search_call", "status": "completed", "action": {
            "type": "search", "sources": [{"url": "https://example.org/phrases", "title": "Phrases"}],
        }})
    if options.get("stream"):
        text = "今日は晴れです。" if "일본어" in payload["instructions"] else "Good morning."
        fields = {"text": text}
        if "meaning" in payload["text"]["format"]["schema"]["required"]:
            fields["meaning"] = "오늘은 맑아요." if text == "今日は晴れです。" else "좋은 아침이에요."
    else:
        phrase = "お元気ですか。" if "일본어" in payload["instructions"] else "Good morning."
        fields = dict(feedback="정중하게 인사하셨어요.", phrase=phrase, meaning="안녕하세요.")
    raw = json.dumps(fields, ensure_ascii=False)
    result = {"status": "completed", "output": [*items, {
        "type": "message", "content": [{"type": "output_text", "text": raw}],
    }], "usage": {"input_tokens": 100, "output_tokens": 25}}
    reply = requests.Response()
    reply.status_code = 200
    if not options.get("stream"):
        reply._content = json.dumps(result).encode()
        return reply
    events = [{"type": "response.output_item.done", "item": item} for item in items]
    events.extend([
        {"type": "response.output_item.added", "output_index": len(items),
         "item": {"type": "message", "id": "m"}},
        {"type": "response.output_text.delta", "output_index": len(items), "item_id": "m", "delta": raw},
        {"type": "response.completed", "response": result},
    ])
    reply.raw = Mock()
    reply.raw.stream.return_value = iter([("data: " + json.dumps(e) + "\n\n").encode() for e in events])
    return reply


class LessonWalkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if os.name == "nt":
            for weight in ("Regular", "Bold"):
                path = Path(os.environ["WINDIR"]) / "Fonts" / f"NotoSansKR-{weight}.ttf"
                if path.exists():
                    QFontDatabase.addApplicationFont(str(path))

    def setUp(self):
        self.output = Path(self.enterContext(tempfile.TemporaryDirectory())) / "walk"
        self.log = self.enterContext(redirect_stdout(io.StringIO()))
        self.post = self.enterContext(patch("requests.request", side_effect=response))
        self.enterContext(patch.object(walk, "REPLY_MS", 0))
        self.enterContext(patch.object(walk, "REVIEW_MS", 0))

    def test_default_only_reports_the_plan(self):
        with patch.object(walk, "dotenv_values") as key:
            walk.main([str(self.output), "--only", "ja-conversation"])
            key.assert_not_called()
        self.post.assert_not_called()
        self.assertFalse(self.output.exists())
        self.assertEqual(json.loads(self.log.getvalue()), {
            "sessions": ["ja-conversation"], "requests": 3, "live": False, "test_web": False,
        })

    def test_no_search_by_default_even_after_followup(self):
        self.assertTrue(walk.run(self.output, list(walk.SESSIONS), "mock-key", False), self.log.getvalue())
        payloads = [call.kwargs["json"] for call in self.post.call_args_list]
        self.assertEqual(len(payloads), 10)
        self.assertTrue(all("tools" not in p and "tool_choice" not in p for p in payloads))
        self.assertEqual([p["reasoning"]["effort"] for p in payloads],
                         ["none", "low"] * 2 + ["none", "low", "low"] * 2)
        self.assertFalse(list(self.output.glob("*-qr.png")))

    def test_all_four_sessions_use_ten_mocked_requests(self):
        self.assertTrue(walk.run(self.output, list(walk.SESSIONS), "mock-key", False, test_web=True),
                        self.log.getvalue())
        self.assertEqual(self.post.call_count, 10)
        requests_sent = [call.kwargs["json"] for call in self.post.call_args_list]
        self.assertEqual(sum("tools" in body for body in requests_sent), 4)
        self.assertEqual(sum(bool(body.get("stream")) for body in requests_sent), 8)
        for language, body in zip(("영어", "일본어"), requests_sent[4::3]):
            self.assertIn("프리토킹", body["instructions"])
            self.assertIn(language + " 실제 회화 · 프리토킹", body["input"][0]["content"])
            self.assertNotRegex(body["instructions"], "호텔 체크인|물건 사기")
        files = list(self.output.glob("*.png"))
        self.assertEqual(len(files), 14)
        self.assertEqual(len(list(self.output.glob("*-qr.png"))), 4)
        self.assertEqual(len(list(self.output.glob("*-review.png"))), 2)
        for path in files:
            self.assertEqual(QImage(str(path)).size(), walk.SIZE)
        records = [json.loads(row) for row in self.log.getvalue().splitlines()]
        self.assertEqual(sum(record.get("history", False) for record in records), 4)
        self.assertEqual(sum("first_ms" in record for record in records), 8)
        self.assertEqual(sum("reply_ms" in record for record in records), 10)
        self.assertEqual(records[-1]["totals"]["web_calls"], 4)
        for private in ("Good morning", "정중하게", "mock-key", "example.org", "駅はどこ", "rosemary", "公園"):
            self.assertNotIn(private, self.log.getvalue())

    def test_failed_request_stops_all_further_sessions(self):
        self.post.side_effect = requests.Timeout("sensitive")
        self.assertFalse(walk.run(self.output, list(walk.SESSIONS), "mock-key", False))
        self.post.assert_called_once()
        self.assertNotIn("sensitive", self.log.getvalue())
        self.assertFalse(any(self.output.iterdir()))
