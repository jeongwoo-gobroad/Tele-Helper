"""Inspect the instructions going to each service, without making API calls."""

import unittest
from unittest.mock import patch

from tele.services import Services


class PromptTests(unittest.TestCase):
    @patch("tele.services.assistant._response")
    def test_korean_instructions_cover_all_text_modes(self, respond):
        service = Services({})
        turns = [{"role": "user", "content": "도와주세요."}]
        payloads = []

        def collect(env, instructions, messages, schema, **options):
            payloads.append(instructions)
            if "feedback" in schema["properties"]:
                return dict(feedback="잘하셨어요.", phrase="Good morning.", meaning="좋은 아침이에요."), []
            if "meaning" in schema["properties"]:
                return dict(text="Good morning.", meaning="좋은 아침이에요."), []
            if "title" in schema["properties"]:
                return {"title": "도움", "summary": "도움을 요청했어요."}, []
            if options.get("guidance"):
                return dict(text="어떤 일이세요?", mode="none", cell="", vertex="",
                            confidence=.5, color="red", opacity=45), []
            return dict(text="Hello!" if "실제 회화입니다" in instructions else "도와드릴게요.", unit="", chart=[]), []

        respond.side_effect = collect
        service.ask("assist", turns, image=b"photo", overlay=b"grid")
        service.ask("chat", turns)
        service.ask("chat", [{"role": "user", "content": "쿠팡에서 생수 가격 비교"}], web_required=True)
        for practice in ("study", "conversation"):
            service.ask("learn", turns, practice=practice, web_required=True)
        service.review(turns, language="영어", level="중", situation="인사하기")
        service.summary("assist", turns)
        self.assertEqual(len(payloads), 8)
        for instructions in payloads:
            self.assertRegex(instructions, r"[가-힣]{3,}")
            self.assertNotRegex(instructions, r"[A-Za-z]+(?: [A-Za-z]+){5}")
        self.assertIn("이 답변이 맞을 확률", payloads[0])
        for guidance in payloads[:2]:
            self.assertIn("최근 사용자 발화", guidance)
            self.assertIn("정정하신 말이 우선", guidance)
            self.assertIn("원하는 결과", guidance)
            self.assertIn("되물을 때는 mode를 none", guidance)
        self.assertIn("검색어", payloads[1])
        self.assertIn("쿠팡", payloads[3])
        self.assertIn("한국어", payloads[-2])
