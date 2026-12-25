"""Exercise both reasoning settings through a simulated HTTP transport."""

import json
import unittest
from unittest.mock import Mock, patch

import requests

from tele.services import ServiceError, Services


QUESTION = [{"role": "user", "content": "한 번 더 설명해 주세요."}]
PRODUCT = "https://www.coupang.com/vp/products/123"


class DeepModelTest(unittest.TestCase):
    def setUp(self):
        self.service = Services({"OPENAI_API_KEY": "offline-test"})
        transport = patch("requests.sessions.Session.send")
        self.send = transport.start()
        self.addCleanup(transport.stop)
        self.updates = []

    def serve(self, answer, *, stream=False, source=None, status="completed", split=False):
        output = []
        if source:
            output.append({"type": "web_search_call", "status": "completed",
                           "action": {"type": "search", "sources": [{"type": "url", "url": source}]}})
        part = {"type": "output_text", "text": json.dumps(answer)}
        output.append({"type": "message", "phase": "final_answer", "content": [part]})
        data = {"status": status, "output": output}
        response = requests.Response()
        response.status_code = 200
        if stream:
            index = len(output) - 1
            chunks = part["text"] if split else ['{"text":"' + answer["text"][:2]]
            events = [
                {"type": "response.reasoning_text.delta", "delta": "hidden"},
                {"type": "response.output_item.added", "output_index": index,
                 "item": {"type": "message", "id": "m"}},
            ]
            if source and (split or "cell" in answer):
                events.insert(0, {"type": "response.output_item.done", "item": output[0]})
            events.extend({"type": "response.output_text.delta", "output_index": index, "item_id": "m",
                           "delta": chunk} for chunk in chunks)
            events.append({"type": "response.completed", "response": data})
            response.raw = Mock()
            body = "".join("data: " + json.dumps(event) + "\n\n" for event in events)
            response.raw.stream.return_value = iter([body.encode()])
        else:
            response._content = json.dumps(data).encode()
        self.send.return_value = response

    def check_model(self, deep, model=None):
        payload = json.loads(self.send.call_args.args[0].body)
        self.assertEqual(payload["model"], model or ("gpt-6.2-sol" if deep else "gpt-6-luna"))
        self.assertEqual(payload["reasoning"], {"effort": "high" if deep else "low"})
        self.assertEqual(payload["max_output_tokens"], 8192 if deep else 2400)
        self.assertEqual(self.send.call_args.kwargs["timeout"], (6, 120 if deep else 55))
        self.assertFalse(payload["store"])
        self.assertTrue(payload["text"]["format"]["strict"])
        return payload

    def test_assist_stream_preserves_phone_and_grid(self):
        mark = {"text": "사진을 눌러 주세요.", "mode": "point", "cell": "H13",
                "vertex": "bl", "color": "cyan", "opacity": 60}
        self.serve(mark, stream=True, source="https://example.org/help")
        result = self.service.ask("assist", QUESTION, web_required=True, image=b"test", overlay=b"grid", grid=(8, 18),
                                  deep=True, on_text=self.updates.append)
        self.assertEqual({key: result[key] for key in mark}, mark)
        self.assertEqual(self.updates, ["사진", result["text"]])
        payload = self.check_model(True)
        self.assertTrue(payload["stream"])
        self.assertEqual(payload["tool_choice"], "required")
        self.assertEqual(payload["max_tool_calls"], 2)
        self.assertEqual(result["sources"][0]["url"], "https://example.org/help")
        self.assertEqual(payload["input"][0]["content"][1], {
            "type": "input_image", "image_url": "data:image/jpeg;base64,dGVzdA==", "detail": "high",
        })
        schema = payload["text"]["format"]["schema"]
        self.assertCountEqual(schema["required"], mark)
        self.assertFalse(schema["additionalProperties"])
        fields = schema["properties"]
        self.assertCountEqual(fields["mode"]["enum"], ["cell", "point", "none"])
        self.assertCountEqual(fields["vertex"]["enum"], ["", "tl", "tr", "bl", "br"])
        self.assertCountEqual(fields["color"]["enum"], ["red", "orange", "cyan", "blue", "green", "magenta"])
        self.assertEqual(fields["opacity"]["type"], "integer")
        self.assertCountEqual(fields["opacity"]["enum"], [30, 45, 60, 75])
        cells = fields["cell"]["enum"]
        self.assertIn("", cells)
        self.assertIn("H18", cells)
        self.assertNotIn("H19", cells)

    def test_done_progress_keeps_original_goal_and_allows_empty_cell(self):
        history = [
            {"role": "user", "content": "사진을 보고 싶어요."},
            {"role": "assistant", "content": "사진 아이콘을 눌러 보세요."},
            {"role": "user", "content": "지시한 걸 했어요"},
        ]
        done = {"text": "앨범이 열렸어요.", "mode": "none", "cell": "",
                "vertex": "", "color": "orange", "opacity": 30}
        self.serve(done, source="https://example.org/help")
        result = self.service.ask("assist", history, deep=True, web_required=True, image=b"album", overlay=b"grid", grid=(2, 4))
        self.assertEqual({key: result[key] for key in done}, done)
        payload = self.check_model(True)
        self.assertEqual(payload["input"][0], history[0])
        self.assertEqual(payload["tool_choice"], "required")
        parts = payload["input"][-1]["content"]
        self.assertEqual([part["type"] for part in parts], ["input_text", "input_image", "input_image"])
        for image in parts[1:]:
            self.assertTrue(image["image_url"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(payload["input"][:-1], history[:-1])
        instructions = " ".join(payload["instructions"].split())
        self.assertIn("추가 동작을 권하지 마세요", instructions)
        self.assertIn("사진 목록이 보이면 완료", instructions)

    def test_chat_stream_preserves_web_choice_and_shopping_sources(self):
        for text, required, shopping in [
            ("오늘 날씨 알려주세요.", True, False),
            ("쿠팡 생수 가격 비교해 주세요.", False, True),
            ("반가워요.", False, False),
        ]:
            with self.subTest(text=text):
                self.updates.clear()
                search = required or shopping
                source = PRODUCT if shopping else "https://example.org/weather" if required else None
                self.serve({"text": "확인했어요.", "chart": [], "unit": ""}, stream=True, source=source)
                result = self.service.ask("chat", [{"role": "user", "content": text}], deep=True,
                                          web_required=required, on_text=self.updates.append)
                payload = self.check_model(True)
                self.assertEqual(payload["tool_choice"], "required" if search else "auto")
                self.assertEqual(payload["tools"][0].get("external_web_access", False), search)
                self.assertEqual([s["url"] for s in result["sources"]], [source] if source else [])
                self.assertEqual(self.updates, [result["text"]] if search else ["확인", result["text"]])

    def test_single_and_grouped_citations_never_break_preview_prefix(self):
        nasa = "https://science.nasa.gov/moons/"
        for citation in [
            f"([NASA]({nasa}))",
            "([NASA](https://example.com), [NASA](https://example.com/mars))",
            "( [NASA](https://example.com) · [NASA](https://example.com/mars) )",
            "(https://help.example.org)",
        ]:
            with self.subTest(citation=citation):
                self.updates.clear()
                text = f"지구는 한 개예요. {citation} 화성은 두 개예요."
                self.serve({"text": text, "chart": [], "unit": ""}, stream=True, source=nasa, split=True)
                result = self.service.ask("chat", QUESTION, deep=True, web_required=True,
                                          on_text=self.updates.append)
                self.assertEqual(result["text"], "지구는 한 개예요. 화성은 두 개예요.")
                self.assertEqual(self.updates[-1], result["text"])
                self.assertGreater(len(self.updates), 3)
                for previous, current in zip(self.updates, self.updates[1:]):
                    self.assertTrue(current.startswith(previous), (previous, current))

    def test_lessons_and_summary_keep_independent_model_settings(self):
        self.service.env.update(TELE_DEEP_MODEL="custom-high", TELE_AI_MODEL="custom-low")
        self.serve({"text": "いくらですか。", "meaning": "얼마예요?"})
        self.service.ask("learn", QUESTION, deep=True, language="일본어", level="중", situation="물건 사기")
        payload = self.check_model(True, "custom-high")
        for word in ("일본어", "물건 사기", "난이도는 중"):
            self.assertIn(word, payload["instructions"])
        self.assertNotIn("tools", payload)
        self.serve({"text": "Hello.", "meaning": "안녕하세요."})
        self.service.ask("learn", QUESTION)
        self.assertIn("영어", self.check_model(False, "custom-low")["instructions"])
        self.serve({"title": "물건 사기", "summary": "가격을 묻는 연습을 했어요."})
        self.service.summary("learn", QUESTION)
        self.assertNotIn("tools", self.check_model(False, "custom-low"))

    def test_default_requires_explicit_boolean_and_blank_variables_fall_back(self):
        self.service.env.update(TELE_DEEP_MODEL="", TELE_AI_MODEL="")
        self.serve({"text": "Hello.", "meaning": "안녕하세요."})
        for option in (True, False, "false", "1", 1, None):
            with self.subTest(option=option):
                self.service.ask("learn", QUESTION, deep=option)
                self.check_model(option is True)

    def test_failure_never_falls_back_to_another_paid_call(self):
        self.serve({"text": "답변 중이에요."}, status="incomplete")
        with self.assertRaises(ServiceError):
            self.service.ask("learn", QUESTION, deep=True)
        self.send.assert_called_once()
        self.check_model(True)
        self.send.reset_mock()
        self.send.side_effect = requests.Timeout("private")
        with self.assertRaises(ServiceError) as failure:
            self.service.ask("learn", QUESTION, deep=True, on_text=self.updates.append)
        self.assertNotIn("private", str(failure.exception))
        self.send.assert_called_once()
        self.check_model(True)

    @patch("tele.services.common.time")
    def test_stream_limit_is_longer_only_with_high_effort(self, clock):
        for deep, elapsed in [(False, 91), (True, 120), (True, 181)]:
            with self.subTest(deep=deep, elapsed=elapsed):
                clock.monotonic.side_effect = [0, elapsed]
                self.serve({"text": "Hello.", "meaning": "안녕하세요."}, stream=True)
                if deep and elapsed < 180:
                    self.service.ask("learn", QUESTION, deep=deep, on_text=self.updates.append)
                else:
                    with self.assertRaises(ServiceError):
                        self.service.ask("learn", QUESTION, deep=deep, on_text=self.updates.append)

    def test_offline_does_not_connect(self):
        self.service.env["TELE_OFFLINE"] = "1"
        for mode in ("assist", "chat", "learn"):
            self.service.ask(mode, QUESTION, deep=True, image=b"test", on_text=self.updates.append)
        with self.assertRaisesRegex(ServiceError, "연습 모드"):
            self.service.ask("chat", QUESTION, deep=True, web_required=True)
        self.assertEqual(self.updates, [])
        self.send.assert_not_called()
