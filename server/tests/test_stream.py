"""Exercise the Responses event stream without opening a connection."""

import json
import unittest
from unittest.mock import Mock, patch

import requests

from tele.services import ServiceError, Services
from tele.services.assistant import CONFIDENCE_FLOOR


QUESTION = [{"role": "user", "content": "도와주세요."}]


def sse(kind, **fields):
    body = json.dumps({"type": kind, **fields}, ensure_ascii=False)
    return f"event: {kind}\r\ndata: {body}\r\n\r\n".encode()


def message(index=0, phase="final_answer"):
    item = {"type": "message", "role": "assistant", "id": f"m{index}", "phase": phase}
    return sse("response.output_item.added", output_index=index, item=item)


def delta(text, index=0):
    return sse(
        "response.output_text.delta", output_index=index,
        item_id=f"m{index}", content_index=0, delta=text,
    )


def completed(result, *, before=(), annotations=(), status="completed"):
    part = {"type": "output_text", "text": json.dumps(result), "annotations": annotations}
    final = {"type": "message", "phase": "final_answer", "content": [part]}
    return sse("response.completed", response={"status": status, "output": [*before, final]})


class StreamTest(unittest.TestCase):
    def setUp(self):
        patcher = patch("requests.sessions.Session.send")
        self.send = patcher.start()
        self.addCleanup(patcher.stop)
        self.service = Services({"OPENAI_API_KEY": "test-only"})
        self.updates = []

    def serve(self, *chunks, status=200):
        response = requests.Response()
        response.headers["Content-Type"] = "text/event-stream"
        response.status_code = status
        response.raw = Mock()
        response.raw.stream.return_value = iter(chunks)
        self.send.return_value = response
        return response

    def ask(self, mode="learn", **options):
        return self.service.ask(mode, QUESTION, on_text=self.updates.append, **options)

    def test_direct_answer_streams_at_or_above_the_confidence_threshold(self):
        result = dict(confidence=CONFIDENCE_FLOOR, text="사진을 눌러 주세요.", mode="cell",
                      cell="B1", vertex="", color="green", opacity=45)
        raw = json.dumps(result, ensure_ascii=False)
        self.serve(message(), *(delta(c) for c in raw), completed(result))
        answer = self.ask("assist", image=b"one", overlay=b"two")
        self.assertEqual(answer["confidence"], CONFIDENCE_FLOOR)
        self.assertEqual(answer["sources"], [])
        self.assertEqual(self.updates[0], "사")
        self.assertEqual(self.updates[-1], result["text"])
        self.send.assert_called_once()
        payload = json.loads(self.send.call_args.args[0].body)
        self.assertNotIn("tools", payload)
        self.assertIn("이 답변이 맞을 확률", payload["instructions"])

    def test_uncertain_answer_is_not_shown_and_new_search_uses_the_same_frame(self):
        first = dict(confidence=0.33, text="오답입니다.", mode="cell", cell="A1",
                     vertex="", color="blue", opacity=60)
        final = dict(text="표시된 그림을 보세요.", mode="point", cell="C2",
                     vertex="br", color="cyan", opacity=30)
        item = {"type": "web_search_call", "status": "completed",
                "action": {"type": "search", "sources": [{"url": "https://example.org/help"}]}}
        self.send.side_effect = [
            self.serve(message(), delta(json.dumps(first)), completed(first)),
            self.serve(sse("response.output_item.done", item=item), message(1),
                       delta(json.dumps(final), 1), completed(final, before=[item])),
        ]
        result = self.ask("assist", image=b"one", overlay=b"two")
        self.assertEqual(result["text"], final["text"])
        self.assertEqual(result["cell"], "C2")
        self.assertEqual(result["confidence"], .33)
        self.assertEqual(self.updates, ["웹에서 다시 확인하고 있어요…", final["text"]])
        initial, retry = [json.loads(c.args[0].body) for c in self.send.call_args_list]
        self.assertNotIn("tools", initial)
        self.assertEqual(initial["input"], retry["input"])
        self.assertEqual(retry["tool_choice"], "required")
        self.assertEqual(initial["model"], "gpt-6-luna")
        self.assertEqual(retry["model"], initial["model"])

    def test_invalid_score_and_network_errors_do_not_trigger_an_automatic_retry(self):
        for score in (None, True, "0.95", -1, 1.1):
            self.send.reset_mock()
            result = dict(confidence=score, text="안내", mode="none", cell="",
                          vertex="", color="red", opacity=45)
            self.serve(message(), delta(json.dumps(result)), completed(result))
            with self.assertRaises(ServiceError):
                self.ask("assist", image=b"one", overlay=b"two")
            self.assertEqual(self.updates, [])
            self.send.assert_called_once()
        self.send.reset_mock()
        self.send.side_effect = requests.Timeout()
        with self.assertRaises(ServiceError):
            self.ask("assist", image=b"one", overlay=b"two")
        self.send.assert_called_once()

    def test_utf8_and_json_escapes_split_at_each_byte(self):
        expected = '사진 "열기"\n다음\\문장 𝄞 끝'
        raw = (r'{"text":"사\uc9c4 \"열기\"\n다음\\문장 \ud834\udd1e \u0000끝",'
               r'"mode":"point","cell":"D3","vertex":"tl","color":"green","opacity":75}')
        result = {"text": expected, "mode": "point", "cell": "D3",
                  "vertex": "tl", "color": "green", "opacity": 75}
        item = {"type": "web_search_call", "status": "completed",
                "action": {"type": "search", "sources": [{"url": "https://example.org/help"}]}}
        body = b": keepalive\r\n\r\n" + sse("response.output_item.done", item=item) + message(1, phase=None)
        body += b"".join(delta(c, 1) for c in raw) + completed(result, before=[item])
        self.serve(*(body[i:i + 1] for i in range(len(body))))
        answer = self.ask("assist", web_required=True, image=b"example", overlay=b"grid")
        self.assertEqual({key: answer[key] for key in result}, result)
        self.assertEqual(self.updates[0], "사")
        self.assertEqual(self.updates[-1], expected)
        self.assertGreater(len(self.updates), 5)
        self.assertTrue(all(expected.startswith(t) for t in self.updates))
        self.assertEqual(self.updates, sorted(set(self.updates), key=len))
        self.send.assert_called_once()
        request = self.send.call_args.args[0]
        self.assertTrue(self.send.call_args.kwargs["stream"])
        self.assertFalse(self.send.call_args.kwargs["allow_redirects"])
        payload = json.loads(request.body)
        self.assertTrue(payload["stream"])
        self.assertFalse(payload["store"])
        self.assertTrue(payload["text"]["format"]["strict"])
        self.assertEqual(payload["tool_choice"], "required")

    def test_no_guidance_preview_or_mark_for_failed_or_non_search_action(self):
        result = {"text": "안내", "mode": "cell", "cell": "A1",
                  "vertex": "", "color": "red", "opacity": 60}
        for status, action in [("failed", "search"), ("completed", "open_page")]:
            item = {"type": "web_search_call", "status": status, "action": {
                "type": action, "sources": [{"url": "https://example.org/help"}],
            }}
            self.serve(sse("response.output_item.done", item=item), message(1),
                       delta('{"text":"안내"', 1), completed(result, before=[item]))
            with self.assertRaises(ServiceError):
                self.ask("assist", web_required=True, image=b"example", overlay=b"grid")
            self.assertEqual(self.updates, [])

    def test_complete_text_does_not_make_an_invalid_point_valid(self):
        item = {"type": "web_search_call", "status": "completed",
                "action": {"type": "search", "sources": [{"url": "https://example.org/help"}]}}
        result = {"text": "버튼을 눌러 보세요.", "mode": "point", "cell": "B3",
                  "vertex": "", "color": "blue", "opacity": 45}
        self.serve(sse("response.output_item.done", item=item), message(1),
                   delta(json.dumps(result), 1), completed(result, before=[item]))
        with self.assertRaises(ServiceError):
            self.ask("assist", web_required=True, image=b"example", overlay=b"grid")
        self.assertTrue(all(result["text"].startswith(t) for t in self.updates))
        self.send.assert_called_once()

    def test_preview_before_completion_ignores_unrelated_items(self):
        def chunks():
            yield message(0, "commentary")
            yield delta('{"text":"private"}')
            yield sse("response.reasoning_text.delta", delta="private")
            yield message(1)
            yield delta('{"text":"private"}', 0)
            yield delta('{"text":"Hello', 1)
            self.assertEqual(self.updates, ["Hello"])
            yield delta('!","meaning":"안녕하세요."}', 1)
            self.assertEqual(self.updates, ["Hello", "Hello!"])
            yield completed({"text": "Hello!", "meaning": "안녕하세요."})

        self.serve().raw.stream.return_value = chunks()
        self.assertEqual(self.ask()["text"], self.updates[-1])
        self.assertEqual(self.updates, ["Hello", "Hello!", "Hello!\n안녕하세요."])

    def test_web_search_only_shows_text_after_source_arrives(self):
        source = {"url": "https://example.org/a", "title": "날씨"}
        points = [{"label": "오늘", "value": 1}, {"label": "내일", "value": 2}]
        answer = {"text": "내일이 따뜻해요.", "chart": points, "unit": "도"}
        for delayed in (True, False):
            with self.subTest(delayed=delayed):
                self.updates.clear()
                item = {"type": "web_search_call", "status": "completed",
                        "action": {"sources": [] if delayed else [source]}}

                def chunks():
                    yield sse("response.output_item.added", item={"type": "web_search_call"})
                    yield sse("response.output_item.done", item=item)
                    yield message(1)
                    yield delta('{"text":"내일', 1)
                    self.assertEqual(self.updates, [] if delayed else ["내일"])
                    yield delta('이 따뜻해요.","chart":[],"unit":"도"}', 1)
                    annotations = [dict(source, type="url_citation")] if delayed else []
                    yield completed(answer, before=[item], annotations=annotations)

                self.serve().raw.stream.return_value = chunks()
                result = self.ask("chat")
                self.assertEqual(self.updates[-1], answer["text"])
                self.assertEqual(result["chart"], points)
                self.assertEqual(result["sources"], [source])
                request = json.loads(self.send.call_args.args[0].body)
                self.assertEqual(request["include"], ["web_search_call.action.sources"])

    def test_inline_citation_stays_out_of_speech_and_preview(self):
        source = {"url": "https://science.nasa.gov/moons/", "title": "NASA"}
        item = {"type": "web_search_call", "status": "completed", "action": {"sources": [source]}}
        result = {"text": "지구는 한 개예요. ([NASA](https://science.nasa.gov/moons/))",
                  "unit": "", "chart": []}
        raw = json.dumps(result, ensure_ascii=False)
        self.serve(sse("response.output_item.done", item=item), message(1),
                   *(delta(c, 1) for c in raw), completed(result, before=[item]))
        answer = self.ask("chat", web_required=True)
        self.assertEqual(answer["sources"], [source])
        self.assertEqual(answer["text"], "지구는 한 개예요.")
        self.assertTrue(all("https" not in t and "[NASA" not in t for t in self.updates))

    def test_web_search_without_https_sources_suppresses_partial_answer(self):
        item = {"type": "web_search_call", "status": "completed",
                "action": {"sources": [{"url": "file:///private"}]}}
        self.serve(
            sse("response.output_item.done", item=item),
            message(1), delta('{"text":"private"', 1),
            completed({"text": "private", "chart": [], "unit": ""}, before=[item]),
        )
        with self.assertRaisesRegex(ServiceError, "출처"):
            self.ask("chat")
        self.assertEqual(self.updates, [])

    def test_search_signal_without_final_tool_item_still_requires_sources(self):
        self.serve(
            sse("response.web_search_call.in_progress"), message(1),
            delta('{"text":"private"}', 1),
            completed({"text": "private", "unit": "", "chart": []}),
        )
        with self.assertRaisesRegex(ServiceError, "출처"):
            self.ask("chat")
        self.assertEqual(self.updates, [])

    def test_forced_web_search_requires_completed_tool_and_safe_source(self):
        answer = {"text": "검색 결과예요.", "unit": "", "chart": []}
        good = {"url": "https://example.org/news", "title": "소식", "type": "url_citation"}
        done = {"type": "web_search_call", "status": "completed"}
        for tools, annotations in [
            ([], [good]),
            ([dict(done, status="failed")], [good]),
            ([done], []),
            ([done], [dict(good, url="http://example.org")]),
            ([done], [dict(good, url="https://example.org:invalid")]),
        ]:
            with self.subTest(tools=tools, annotations=annotations):
                self.send.reset_mock()
                self.serve(message(), delta('{"text":"private"}'),
                           completed(answer, before=tools, annotations=annotations))
                with self.assertRaisesRegex(ServiceError, "웹 검색|출처"):
                    self.ask("chat", web_required=True)
                self.assertEqual(self.updates, [])
                self.send.assert_called_once()
        self.serve(message(), delta('{"text":"검색 '),
                   completed(answer, before=[done], annotations=[good]))
        result = self.ask("chat", web_required=True)
        self.assertEqual(self.updates, [answer["text"]])
        self.assertEqual(result["sources"][0]["url"], good["url"])
        payload = json.loads(self.send.call_args.args[0].body)
        self.assertEqual(payload["tool_choice"], "required")
        self.assertEqual(payload["tools"], [{"type": "web_search"}])

    def test_web_search_auto_or_offline(self):
        answer = {"text": "반가워요.", "unit": "", "chart": []}
        self.serve(message(), delta('{"text":"반가'), completed(answer))
        self.assertEqual(self.ask("chat")["sources"], [])
        self.assertEqual(self.updates, ["반가", answer["text"]])
        payload = json.loads(self.send.call_args.args[0].body)
        self.assertEqual(payload["tool_choice"], "auto")
        self.service.env["TELE_OFFLINE"] = "1"
        with self.assertRaisesRegex(ServiceError, "연습 모드"):
            self.ask("chat", web_required=True)
        self.send.assert_called_once()

    def test_error_disconnect_and_timeout_after_partial_never_retry(self):
        for end in (
            b"", b"data: [DONE]\n\n", b"data: private\n\n",
            sse("error", message="private"), sse("response.failed"),
            sse("response.incomplete"), requests.Timeout("private"),
            requests.exceptions.ChunkedEncodingError("private"),
        ):
            with self.subTest(end=type(end).__name__):
                def chunks():
                    yield message()
                    yield delta('{"text":"Hello')
                    if isinstance(end, Exception):
                        raise end
                    yield end

                self.send.reset_mock()
                self.updates.clear()
                response = self.serve()
                response.raw.stream.return_value = chunks()
                with self.assertRaises(ServiceError) as failure:
                    self.ask()
                self.assertEqual(self.updates, ["Hello"])
                self.assertNotIn("private", str(failure.exception))
                self.send.assert_called_once()
                response.raw.release_conn.assert_called_once()

    def test_only_completed_valid_answers_become_final(self):
        refusal = {"type": "message", "content": [{"type": "refusal", "refusal": "private"}]}
        for end in [
            completed({"text": "Hello", "meaning": "안녕하세요."}, status="incomplete"),
            completed({"text": "Hi", "meaning": "안녕하세요."}), completed({"text": 1, "meaning": "안녕하세요."}),
            completed({"text": "Hello", "meaning": "안녕하세요.", "extra": "private"}),
            sse("response.completed", response={"status": "completed", "output": [refusal]}),
        ]:
            with self.subTest(end=end):
                self.serve(message(), delta('{"text":"Hello'), end)
                with self.assertRaises(ServiceError):
                    self.ask()
        self.serve(completed({"text": "답", "unit": "개"}))
        with self.assertRaises(ServiceError):
            self.ask("chat")

    def test_http_failure_does_not_leak_remote_message_or_retry(self):
        self.serve(b"private", status=429)
        with self.assertRaises(ServiceError) as failure:
            self.ask()
        self.assertNotIn("private", str(failure.exception))
        self.assertEqual(self.updates, [])
        self.send.assert_called_once()

    def test_callback_can_cancel_a_departed_session(self):
        def cancel(_):
            raise ServiceError("대화가 끝났어요.")

        response = self.serve(message(), delta('{"text":"Hello'), completed({"text": "Hello", "meaning": "안녕하세요."}))
        with self.assertRaisesRegex(ServiceError, "끝났어요"):
            self.service.ask("learn", QUESTION, on_text=cancel)
        self.send.assert_called_once()
        response.raw.release_conn.assert_called_once()
