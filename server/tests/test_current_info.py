"""Fresh local answers must be grounded in an actual search."""

import json
import unittest
from unittest.mock import patch

from tele.services import ServiceError, Services


def response(action="search", url="https://example.org/forecast"):
    return {"status": "completed", "output": [
        {"type": "web_search_call", "status": "completed",
         "action": {"type": action, "sources": [{"url": url}]}},
        {"type": "message", "content": [{"type": "output_text", "text": json.dumps({
            "text": "내일은 비가 올 수 있어요.", "chart": [], "unit": "",
        })}]},
    ]}


class CurrentInfoTests(unittest.TestCase):
    def setUp(self):
        self.service = Services({"TELE_DEFAULT_REGION": "서울특별시 중구"})
        self.ask = self.enterContext(patch("tele.services.assistant.openai", return_value=response()))

    def chat(self, *questions):
        history = [{"role": "user", "content": q} for q in questions]
        answer = self.service.ask("chat", history, web_required=False)
        self.assertTrue(answer["sources"])
        return self.ask.call_args.kwargs["json"]

    def test_default_region_and_explicit_place_order(self):
        for questions in (("오늘 날씨가 어때?",), ("내일 우산 챙겨야 돼?",), ("눈이 올까?",),
                          ("오늘 부산은 날씨 어때?", "그럼 내일은?"), ("우리 동네 미세먼지",)):
            with self.subTest(questions=questions):
                req = self.chat(*questions)
                self.assertEqual(req["tool_choice"], "required")
                self.assertTrue(req["tools"][0]["external_web_access"])
                self.assertIn("서울특별시 중구", req["instructions"])
                self.assertIn("질문에 나온 곳이 가장 우선", req["instructions"])
                self.assertEqual(req["input"][-1]["content"], questions[-1])

    def test_current_non_local_fact_is_not_shopping_and_does_not_expose_region(self):
        for question in ("쿠팡 주가가 얼마예요?", "오늘 환율 어때?", "오늘 뉴스 알려 줘"):
            req = self.chat(question)
            self.assertEqual(req["tool_choice"], "required")
            self.assertNotIn("서울특별시 중구", req["instructions"])
            self.assertNotIn("같은 모델", req["instructions"])

    def test_ordinary_chat_keeps_auto_and_omits_local_setting(self):
        for question in ("오늘 날씨가 어때를 영어로 번역해 줘", "여행 준비가 끝났어", "고마워"):
            req = self.chat(question)
            self.assertEqual(req["tool_choice"], "auto")
            self.assertNotIn("서울특별시 중구", req["instructions"])

    def test_offline_never_searches_or_claims_a_forecast(self):
        self.service.env["TELE_OFFLINE"] = "1"
        with self.assertRaisesRegex(ServiceError, "연습 모드"):
            self.chat("오늘 날씨는?")
        self.ask.assert_not_called()

    def test_missing_or_invalid_region_is_not_injected(self):
        for val in ("", "도시\n추가 지시", "상세 주소 123"):
            self.service.env["TELE_DEFAULT_REGION"] = val
            req = self.chat("오늘 날씨 어때요?")
            self.assertIn("시·군·구를 한 번만", req["instructions"])
            if val:
                self.assertNotIn(val, req["instructions"])

    def test_non_search_or_missing_source_does_not_publish_a_weather_draft(self):
        for data in (response("open_page"), response(url="http://example.org/weather")):
            with patch("tele.services.assistant.stream_response", return_value=data) as send:
                updates = []
                with self.assertRaises(ServiceError):
                    self.service.ask("chat", [{"role": "user", "content": "오늘 날씨"}],
                                     on_text=updates.append)
                send.assert_called_once()
                self.assertEqual(updates, [])
