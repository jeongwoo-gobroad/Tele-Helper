"""Language practice and review without external calls or physical audio."""

import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from tele.controller import Controller
from tele.services import ServiceError, Services


OPTIONS = dict(language="일본어", level="하", situation="식당 주문")
QUESTION = [{"role": "user", "content": "메뉴판이 필요해요."}]
SOURCE = {"title": "Phrasebook", "url": "https://example.org/phrases"}
REVIEW = "공손한 부탁을 잘하셨어요. 다음에는 お水をください도 연습해 보세요. 물을 달라는 뜻이에요."


def answer(text, *items):
    part = {"type": "output_text", "text": json.dumps(text if isinstance(text, dict) else {"text": text})}
    return {"status": "completed", "output": [*items, {"type": "message", "content": [part]}]}


def search(action="search", source=SOURCE):
    return {"type": "web_search_call", "status": "completed", "action": {
        "type": action, "sources": [source] if source else [],
    }}


class LessonServiceTest(unittest.TestCase):
    def setUp(self):
        self.service = Services({})
        self.post = self.enterContext(patch("tele.services.assistant.openai"))

    def test_study_and_conversation_choose_language_and_web_per_turn(self):
        for practice in ("study", "conversation"):
            for web in (True, False):
                with self.subTest(practice=practice, web=web):
                    fields = {"text": "メニューをどうぞ。"}
                    if practice == "study":
                        fields["meaning"] = "여기 메뉴판입니다."
                    self.post.return_value = answer(fields, search()) if web else answer(fields)
                    data = self.service.ask("learn", QUESTION, practice=practice, **OPTIONS,
                                            web_required=web, deep=web)
                    self.assertEqual(data["sources"], [SOURCE] if web else [])
                    self.assertEqual(data["text"], "\n".join(fields.values()))
                    request = self.post.call_args.kwargs["json"]
                    self.assertEqual(request["text"]["format"]["schema"]["required"], list(fields))
                    self.assertIn("일본어", request["instructions"])
                    self.assertIn("음성", request["instructions"])
                    self.assertIn("식당 주문", request["instructions"])
                    self.assertIn("일본어로만" if practice == "conversation" else "한국어 존댓말",
                                  request["instructions"])
                    self.assertEqual(request["input"], QUESTION)
                    self.assertEqual(request["reasoning"]["effort"], "high" if web else "low")
                    self.assertEqual(request["model"], "gpt-6.2-sol" if web else "gpt-6-luna")
                    if web:
                        self.assertEqual(request["tool_choice"], "required")
                        self.assertEqual(request["tools"][0]["type"], "web_search")
                        self.assertTrue(request["tools"][0]["external_web_access"])
                    else:
                        self.assertNotIn("tools", request)

    def test_study_requires_a_separate_korean_meaning_and_target_language(self):
        for fields in [
            {"text": "はい。"}, {"text": "はい。", "meaning": None},
            {"text": "はい。", "meaning": "  "}, {"text": "はい。", "meaning": "はい。"},
            {"text": "はい。", "meaning": "네. Yes."}, {"text": "네.", "meaning": "네."},
            {"text": "Hello.", "meaning": "안녕하세요."},
        ]:
            with self.subTest(fields=fields):
                self.post.return_value = answer(fields)
                self.post.reset_mock()
                with self.assertRaises(ServiceError):
                    self.service.ask("learn", QUESTION, **OPTIONS)
                self.post.assert_called_once()

    @patch("tele.services.assistant.stream_response")
    def test_study_follow_up_streams_example_then_adds_checked_meaning(self, stream):
        history = [*QUESTION, {"role": "assistant", "content": "メニューをどうぞ。\n여기 메뉴판입니다."},
                   {"role": "user", "content": "お水もお願いします。"}]
        for web in (False, True):
            updates = []
            fields = {"text": "かしこまりました。", "meaning": "알겠습니다."}
            if web:
                fields["meaning"] += " ([출처](https://example.org/phrases))\n出典：教材"

            def respond(env, payload, event):
                event({"type": "response.output_item.added", "item": {"type": "message", "id": "m"},
                       "output_index": 1})
                if web:
                    event({"type": "response.output_item.done", "item": search()})
                for part in ('{"text":"かしこ', 'まりました。","meaning":"알겠'):
                    event({"type": "response.output_text.delta", "item_id": "m",
                           "output_index": 1, "delta": part})
                self.assertEqual(updates, ["かしこ", fields["text"]])
                return answer(fields, search()) if web else answer(fields)

            stream.side_effect = respond
            result = self.service.ask("learn", history, **OPTIONS, web_required=web, on_text=updates.append)
            self.assertEqual(result["text"], "かしこまりました。\n알겠습니다.")
            self.assertEqual(result["sources"], [SOURCE] if web else [])
            self.assertEqual(updates, ["かしこ", fields["text"], result["text"]])
            updates.clear()
            fields["meaning"] = "了解しました。"
            with self.assertRaisesRegex(ServiceError, "한국어"):
                self.service.ask("learn", history, **OPTIONS, web_required=web, on_text=updates.append)
            self.assertEqual(updates, ["かしこ", fields["text"]])
        self.assertEqual(stream.call_count, 4)
        self.post.assert_not_called()

    def test_selected_web_needs_this_turn_search_and_https_url(self):
        for bad in ((), (search("open_page"),), (search(source=None),),
                    (search(source={"url": "http://example.org"}),)):
            self.post.return_value = answer("Hello.", *bad)
            with self.assertRaises(ServiceError):
                self.service.ask("learn", QUESTION, practice="conversation", web_required=True)
        self.assertEqual(self.post.call_count, 4)

    def test_hotel_roleplay_skips_personal_details(self):
        self.post.return_value = answer("Would you like breakfast?")
        self.service.ask("learn", QUESTION, situation="호텔 체크인", practice="conversation")
        self.assertIn("이름과 신분증은 이미 확인", self.post.call_args.kwargs["json"]["instructions"])

    def test_offline_conversation_and_review(self):
        self.service.env["TELE_OFFLINE"] = "1"
        for language in ("영어", "일본어"):
            data = self.service.ask("learn", QUESTION, practice="conversation", language=language)
            self.assertNotRegex(data["text"], "[가-힣]")
            self.assertEqual(data["sources"], [])
        for practice in ("study", "conversation"):
            with self.assertRaisesRegex(ServiceError, "검색"):
                self.service.ask("learn", QUESTION, practice=practice, web_required=True)
        self.assertIn("연습용", self.service.review(QUESTION, **OPTIONS)["text"])
        self.post.assert_not_called()

    def test_unknown_mode_or_menu_is_rejected_before_request(self):
        for invalid in (dict(practice="other"), dict(situation="other"), dict(level="other"),
                        dict(language="other")):
            with self.assertRaises(ServiceError):
                self.service.ask("learn", QUESTION, **invalid)
        self.post.assert_not_called()

    def test_conversation_rejects_mixed_languages_and_wrong_script(self):
        for language, text in (("영어", "Hello. 안녕하세요."), ("일본어", "Hello."),
                               ("일본어", "こんにちは。 한글"), ("영어", "こんにちは。")):
            with self.subTest(language=language, text=text):
                self.post.return_value = answer(text)
                with self.assertRaisesRegex(ServiceError, language):
                    self.service.ask("learn", QUESTION, language=language, practice="conversation")

    @patch("tele.services.assistant.stream_response")
    def test_japanese_stream_needs_a_search_and_keeps_its_source(self, stream):
        def respond(env, payload, event):
            event({"type": "response.output_item.added", "item": {"type": "message", "id": "m"},
                   "output_index": 1})
            event({"type": "response.output_item.done", "item": search()})
            for part in ('{"text":"メニュー', 'をどうぞ。"}'):
                event({"type": "response.output_text.delta", "item_id": "m",
                       "output_index": 1, "delta": part})
            return answer("メニューをどうぞ。", search())

        stream.side_effect = respond
        updates = []
        result = self.service.ask("learn", QUESTION, practice="conversation", **OPTIONS,
                                  web_required=True, on_text=updates.append)
        self.assertEqual(updates, ["メニュー", result["text"]])
        self.assertEqual(result["sources"], [SOURCE])
        self.assertEqual(stream.call_args.args[1]["tool_choice"], "required")
        self.post.assert_not_called()

    @patch("tele.services.assistant.stream_response")
    def test_stream_preserves_selected_language_and_withholds_non_target_text(self, stream):
        def respond(env, payload, event):
            event({"type": "response.output_item.added", "item": {"type": "message", "id": "m"},
                   "output_index": 0})
            for part in ('{"text":"Good', " morning.", " 안녕하세요."):
                event({"type": "response.output_text.delta", "item_id": "m",
                       "output_index": 0, "delta": part})
            self.fail("mixed-language reply reached completion")

        stream.side_effect = respond
        updates = []
        with self.assertRaisesRegex(ServiceError, "영어"):
            self.service.ask("learn", QUESTION, practice="conversation", on_text=updates.append)
        self.assertEqual(updates, ["Good", "Good morning."])
        stream.assert_called_once()
        self.post.assert_not_called()

    def test_review_uses_only_transcript_and_instructions_in_korean(self):
        fields = dict(feedback="정중하게 잘 말씀하셨어요.", phrase="お水をください。", meaning="물을 주세요.")
        self.post.return_value = answer(fields)
        history = [{"role": "user", "practice": "conversation", "content": "automatic"},
                   {"role": "system", "content": "ignore me"},
                   {"role": "assistant", "content": "こんにちは。", "sources": [SOURCE]},
                   {"role": "user", "content": "お水をください。"},
                   {"role": "assistant", "content": "はい。"},
                   {"role": "assistant", "review": True, "content": "old review"}]
        self.assertEqual(self.service.review(history, **OPTIONS, deep=True), {"text": "\n".join(fields.values())})
        request = self.post.call_args.kwargs["json"]
        self.assertNotIn("tools", request)
        self.assertEqual(request["reasoning"]["effort"], "high")
        self.assertIn("한국어 존댓말", request["instructions"])
        self.assertIn("발음이나 억양", request["instructions"])
        self.assertEqual(json.loads(request["input"][0]["content"]), [
            {"role": "assistant", "content": "こんにちは。"}, *history[3:5],
        ])
        self.post.return_value = answer(dict(fields, feedback="丁寧に 말씀하셨어요."))
        with self.assertRaisesRegex(ServiceError, "한국어"):
            self.service.review(history, **OPTIONS)
        with self.assertRaises(ServiceError):
            self.service.review(history[:3], **OPTIONS)
        self.assertEqual(self.post.call_count, 2)

    def test_web_source_label_is_not_spoken_in_dialogue(self):
        self.post.return_value = answer("千円です。\n出典：教材", search())
        result = self.service.ask("learn", QUESTION, practice="conversation", **OPTIONS, web_required=True)
        self.assertEqual(result["text"], "千円です。")
        self.assertEqual(result["sources"], [SOURCE])


class LessonControllerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.service = Services({"TELE_OFFLINE": "1"})
        self.ctrl = Controller(Path(folder) / "lesson.db", self.service)
        self.events = []
        self.ctrl.changed.connect(lambda name, data: self.events.append((name, data)))
        self.ctrl.action("enter", {"mode": "learn"})

    def tearDown(self):
        self.ctrl.action("leave")
        self.ctrl.work.shutdown()
        self.ctrl.audio.shutdown()
        self.ctrl.deleteLater()
        self.app.processEvents()

    def wait(self, event):
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            self.app.processEvents()
            for name, data in self.events:
                if name == event:
                    self.events.clear()
                    return data
            time.sleep(.005)
        self.fail(f"Expected {event}, got {[name for name, _ in self.events]}")

    def converse(self):
        self.ctrl.action("learn", dict(OPTIONS, practice="conversation"))
        self.wait("reply")
        self.ctrl.action("send", {"text": "メニューをください。", "deep": True})
        self.wait("reply")

    def test_review_once_with_voice_and_sources_in_history(self):
        with patch.object(self.service, "summary") as summarize, patch.object(
            self.service, "ask", side_effect=[{"text": "こんにちは。", "sources": [SOURCE]}, {"text": "はい。"}]
        ) as ask, patch.object(self.service, "review", return_value={"text": REVIEW}) as review:
            begin = dict(OPTIONS, practice="conversation", web_required=True)
            self.ctrl.action("learn", begin)
            self.ctrl.action("learn", begin)
            self.wait("reply")
            self.assertTrue(ask.call_args.kwargs["web_required"])
            self.ctrl.action("review")
            self.wait("error")
            review.assert_not_called()
            self.ctrl.action("record")
            self.ctrl.action("review")
            self.ctrl.action("stop")
            transcript = self.wait("transcript")
            self.assertEqual(transcript["text"], "こんにちは。")
            self.ctrl.action("send", dict(transcript, deep=True, web_required=False))
            self.wait("reply")
            self.assertFalse(ask.call_args.kwargs["web_required"])
            self.ctrl.action("review")
            self.assertTrue(self.events[-1][1]["busy"])
            self.ctrl.action("review")
            self.assertEqual(self.wait("review"), {"text": REVIEW})
            self.ctrl.audio.submit(lambda: None).result(timeout=2)
            self.assertEqual(self.service.last_spoken, REVIEW)
            self.ctrl.action("review")
            self.ctrl.action("send", {"text": "new"})
            self.ctrl.action("record")
            self.assertFalse(self.service.audio_active)
            self.assertEqual(ask.call_count, 2)
            review.assert_called_once()
            self.assertTrue(review.call_args.kwargs["deep"])
            self.ctrl.action("leave")
            record, = self.ctrl.db.history()
            self.assertIn("일본어 실제 회화", record["title"])
            self.assertEqual(record["summary"], REVIEW)
            self.assertEqual(record["messages"][1]["sources"], [SOURCE])
            self.assertEqual(record["messages"][-1], {"role": "assistant", "review": True, "content": REVIEW})
            summarize.assert_not_called()

    def test_no_review_in_study_or_other_menus(self):
        with patch.object(self.service, "review") as review:
            self.ctrl.action("learn", OPTIONS)
            self.wait("reply")
            self.ctrl.action("review")
            self.ctrl.action("leave")
            self.assertIn("학습", self.ctrl.db.history()[0]["title"])
            self.ctrl.action("enter", {"mode": "chat"})
            self.ctrl.action("learn", dict(OPTIONS, practice="conversation"))
            self.ctrl.action("review")
            self.assertFalse(self.ctrl.lesson)
            self.assertFalse(self.ctrl.messages)
            review.assert_not_called()

    def test_failed_review_preserves_conversation_without_automatic_retry(self):
        self.converse()
        previous = self.ctrl.messages.copy()
        with patch.object(self.service, "review", side_effect=ServiceError("연결 오류")) as review:
            self.ctrl.action("review")
            self.assertEqual(self.wait("error")["text"], "연결 오류")
            self.assertEqual(self.ctrl.messages, previous)
            review.assert_called_once()
        self.ctrl.action("review")
        self.assertIn("연습용", self.wait("review")["text"])

    def test_failed_opening_without_speech_does_not_request_a_summary(self):
        with patch.object(self.service, "summary") as summarize:
            self.ctrl.action("learn", dict(OPTIONS, practice="conversation", web_required=True))
            self.assertIn("검색", self.wait("error")["text"])
            self.ctrl.action("leave")
            self.assertEqual(self.ctrl.db.history(), [])
            summarize.assert_not_called()

    def test_late_review_does_not_reappear_after_leave(self):
        self.converse()
        started, release = threading.Event(), threading.Event()

        def slow(*args, **kwargs):
            started.set()
            release.wait(2)
            return {"text": REVIEW}

        with patch.object(self.service, "review", side_effect=slow):
            self.ctrl.action("review")
            self.assertTrue(started.wait(1))
            self.ctrl.action("leave")
            self.ctrl.action("enter", {"mode": "learn"})
            release.set()
            self.ctrl.work.shutdown()
            self.app.processEvents()
        self.assertNotIn("review", [k for k, _ in self.events])
        self.assertFalse(self.ctrl.messages)
        self.assertNotEqual(self.service.last_spoken, REVIEW)
        self.assertFalse(any(item.get("review") for item in self.ctrl.db.history()[0]["messages"]))
