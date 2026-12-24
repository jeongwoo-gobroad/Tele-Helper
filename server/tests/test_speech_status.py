"""Exercise the speech indicator without a network, a model or a real player."""

import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from tele.controller import Controller
from tele.services import ServiceError, Services


class SpeechStatusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "test.sqlite3"
        self.api = Services({"TELE_OFFLINE": "1", "TELE_LOCAL_AUDIO_TEST": "1"})
        self.api._local = Mock()
        self.api._local.synthesize.return_value = [b"\0\0", b"\0\0"]
        self.player = self.enterContext(patch("tele.services.voice.subprocess.Popen")).return_value
        self.player.returncode = 0
        self.connect = self.enterContext(patch("tele.services.voice._connect"))
        self.ctrl = Controller(path, self.api)
        self.ctrl._store = Mock()
        self.events = []
        self.ctrl.changed.connect(lambda name, data: self.events.append((name, data, threading.get_ident())))
        self.release = threading.Event()

    def tearDown(self):
        self.release.set()
        self.ctrl.action("leave")
        self.ctrl.audio.shutdown()
        self.ctrl.work.shutdown()
        self.ctrl.deleteLater()
        self.app.processEvents()

    def drain(self):
        self.ctrl.audio.submit(lambda: None).result(timeout=3)
        self.app.processEvents()

    def reply(self, event="reply"):
        data = {"text": "첫 문장. 다음 문장."}
        self.ctrl._result(self.ctrl.generation, event, data)
        self.assertNotIn("_speech_id", data)
        self.assertNotIn("_speech_id", self.ctrl.messages[-1])
        self.assertEqual(self.events[-1][0], event)
        return self.events[-1][1].get("_speech_id")

    def ready_ids(self):
        return [data["_speech_id"] for name, data, _ in self.events if name == "speech_ready"]

    def check_playback(self, engine):
        started = threading.Event()

        def playing(*args, **kwargs):
            started.set()
            self.release.wait(3)

        self.player.communicate.side_effect = playing
        self.api.mock = False
        self.ctrl.preferences["tts_engine"] = engine
        self.ctrl.action("enter", {"mode": "chat"})
        speech_id = self.reply()
        self.assertGreater(speech_id, 0)
        self.assertTrue(started.wait(2))
        self.app.processEvents()
        self.assertEqual(self.ready_ids(), [speech_id])
        self.assertEqual(self.events[-1][2], threading.get_ident())
        self.release.set()
        self.drain()
        self.assertEqual(self.ready_ids(), [speech_id])

    def test_local_first_playback_clears_once_before_last_sentence(self):
        self.check_playback("local")
        self.assertEqual(self.player.communicate.call_count, 2)
        self.connect.assert_not_called()

    def test_openai_clears_at_playback(self):
        with patch("tele.services.voice.api_key"), patch("tele.services.voice._read_aloud", return_value=b"\0\0"):
            self.check_playback("openai")
        self.connect.assert_called_once()
        self.assertEqual(self.player.communicate.call_count, 1)

    def test_lesson_reply_and_review_get_distinct_ids_for_identical_text(self):
        self.ctrl.action("enter", {"mode": "learn"})
        first = self.reply()
        self.ctrl.lesson_state = "reviewing"
        second = self.reply("review")
        self.assertNotEqual(first, second)
        self.drain()
        self.assertEqual(self.ready_ids(), [first, second])
        self.player.communicate.assert_not_called()

    def test_failure_and_no_playback_clear_the_specific_reply(self):
        self.ctrl.action("enter", {"mode": "chat"})
        self.api._local.synthesize.side_effect = ServiceError("음성 준비 실패")
        first = self.reply()
        self.drain()
        self.assertEqual(self.ready_ids(), [first])
        self.assertEqual(self.events[-1][0], "notice")
        self.api.start_recording()
        second = self.reply()
        self.drain()
        self.assertEqual(self.ready_ids(), [first, second])
        self.api._local.synthesize.assert_called_once()

    def test_record_cancels_current_and_queued_speech_without_waiting(self):
        started = threading.Event()

        def synthesize(*args):
            started.set()
            self.release.wait(3)
            return [b"\0\0"]

        self.api._local.synthesize.side_effect = synthesize
        self.ctrl.action("enter", {"mode": "chat"})
        first = self.reply()
        self.assertTrue(started.wait(2))
        second = self.reply()
        self.ctrl.action("record")
        self.assertCountEqual(self.ready_ids(), [first, second])
        self.release.set()
        self.drain()
        self.assertCountEqual(self.ready_ids(), [first, second])
        self.api._local.synthesize.assert_called_once()

    def test_old_generation_does_not_clear_new_reply(self):
        self.ctrl.action("enter", {"mode": "chat"})
        old = self.reply()
        self.ctrl.audio.submit(lambda: None).result(timeout=3)
        self.ctrl.action("leave")
        self.ctrl.action("enter", {"mode": "chat"})
        new = self.reply()
        self.assertNotEqual(old, new)
        self.drain()
        self.assertEqual(self.ready_ids(), [new])

    def test_muted_or_plain_mock_turn_has_no_indicator(self):
        self.ctrl.action("enter", {"mode": "chat"})
        self.ctrl.preferences["ai_volume"] = 0
        self.assertIsNone(self.reply())
        self.ctrl.preferences["ai_volume"] = 100
        self.api.env.pop("TELE_LOCAL_AUDIO_TEST")
        self.assertIsNone(self.reply())
        self.drain()
        self.assertEqual(self.ready_ids(), [])
        self.api._local.synthesize.assert_not_called()
