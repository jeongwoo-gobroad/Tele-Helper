"""Check generated voice preferences with in-memory audio, no live connections."""

import base64
import json
import os
import struct
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from tele.controller import Controller
from tele.services import ServiceError, Services


class VoiceWireTests(unittest.TestCase):
    def setUp(self):
        self.connection = Mock()
        self.module = SimpleNamespace(
            create_connection=Mock(return_value=self.connection), WebSocketException=OSError
        )
        websocket = patch.dict(sys.modules, websocket=self.module)
        websocket.start()
        self.addCleanup(websocket.stop)
        audio = patch("tele.services.voice.subprocess.Popen")
        self.player = audio.start()
        self.addCleanup(audio.stop)
        self.player.return_value.returncode = 0
        self.api = Services({"OPENAI_API_KEY": "offline-test", "TELE_VOICE": "marin"})

    def test_speed_ack_precedes_voice_request_and_volume_only_scales_playback(self):
        pcm = struct.pack("<hhhh", -32768, -600, 600, 32000)
        self.connection.recv.side_effect = [
            json.dumps({"type": "session.created"}),
            json.dumps({"type": "session.updated", "session": {"audio": {"output": {"speed": 0.8}}}}),
            json.dumps({"type": "response.output_audio.delta", "delta": base64.b64encode(pcm).decode()}),
            json.dumps({"type": "response.done", "response": {"status": "completed"}}),
        ]
        self.api.speak("안녕하세요.", tts_engine="openai", ai_voice="ash", ai_speed=80, ai_volume=50)
        setup, request = [json.loads(call.args[0]) for call in self.connection.send.call_args_list]
        self.assertEqual(setup["type"], "session.update")
        self.assertEqual(setup["session"]["audio"]["output"]["speed"], 0.8)
        self.assertEqual(request["type"], "response.create")
        self.assertEqual(request["response"]["audio"]["output"]["voice"], "ash")
        instructions = request["response"]["instructions"]
        self.assertIn("낭독 전용", instructions)
        self.assertIn("입력문 그대로", instructions)
        self.assertIn("한국어, 영어, 일본어", instructions)
        played = self.player.return_value.communicate.call_args.args[0]
        self.assertEqual(struct.unpack("<hhhh", played), (-16384, -300, 300, 16000))
        self.player.assert_called_once()
        self.connection.close.assert_called_once()

    def test_speed_failure_stops_before_synthesis(self):
        self.connection.recv.return_value = json.dumps(
            {"type": "session.updated", "session": {"audio": {"output": {"speed": 1}}}}
        )
        with self.assertRaisesRegex(ServiceError, "빠르기"):
            self.api.speak("시험", tts_engine="openai", ai_speed=130)
        self.connection.send.assert_called_once()
        self.connection.close.assert_called_once()
        self.player.assert_not_called()

    def test_muted_and_mock_voice_do_not_connect(self):
        self.api.speak("시험", ai_volume=0)
        mock = Services({"TELE_MOCK_AUDIO": "1"})
        mock.speak("시험", ai_speed=70, ai_volume=10)
        quiet = mock.last_pcm
        mock.speak("시험", ai_speed=130)
        self.assertGreater(len(quiet), len(mock.last_pcm))
        self.assertLessEqual(max(v for v, in struct.iter_unpack("<h", quiet)), 90)
        self.module.create_connection.assert_not_called()
        self.player.assert_not_called()


class VoiceControllerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.api = Services({"TELE_OFFLINE": "1", "TELE_VOICE": "cedar"})
        self.ctrl = Controller(Path(temp.name) / "test.sqlite3", self.api)
        self.events = []
        self.ctrl.changed.connect(lambda name, data: self.events.append((name, data)))

    def tearDown(self):
        self.ctrl.action("leave")
        self.ctrl.audio.shutdown()
        self.ctrl.work.shutdown()
        self.ctrl.deleteLater()
        self.app.processEvents()

    def wait(self, condition):
        deadline = time.monotonic() + 3
        while not condition() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.005)
        self.assertTrue(condition())

    def test_preview_and_replies_share_settings_and_leave_no_sample_history(self):
        self.assertEqual(self.ctrl.preferences["ai_voice"], "seoyeon")
        choices = {"tts_engine": "openai", "ai_speed": 90, "ai_volume": 40, "ai_voice": "sage"}
        with patch.object(self.api, "speak", wraps=self.api.speak) as speak:
            self.ctrl.action("voice_sample")
            speak.assert_not_called()
            self.ctrl.action("enter", {"mode": "settings"})
            self.ctrl.action("settings", {"tts_engine": "openai"})
            self.assertEqual(self.ctrl.preferences["ai_voice"], "cedar")
            speak.assert_not_called()
            self.ctrl.action("settings", choices)
            self.ctrl.action("voice_sample")
            self.wait(lambda: any(data.get("busy") is False for _, data in self.events))
            self.assertEqual(speak.call_args.kwargs, choices)
            self.assertIn("안녕하세요", self.api.last_spoken)
            self.ctrl.action("leave")
            self.assertEqual(self.ctrl.db.history(), [])
            self.ctrl.action("enter", {"mode": "chat"})
            self.ctrl.action("send", {"text": "과일 비교"})
            self.wait(lambda: speak.call_count == 2)
            self.assertEqual(speak.call_args.kwargs, choices)

    def test_stale_preview_status_does_not_reach_new_settings_page(self):
        release = threading.Event()
        started = threading.Event()

        def play(*args, **kwargs):
            started.set()
            release.wait(timeout=3)

        with patch.object(self.api, "speak", side_effect=play) as speak:
            self.ctrl.action("enter", {"mode": "settings"})
            self.ctrl.action("voice_sample")
            self.wait(started.is_set)
            self.ctrl.action("voice_sample")
            self.ctrl.action("leave")
            self.ctrl.action("enter", {"mode": "settings"})
            self.events.clear()
            self.ctrl.action("voice_sample")
            release.set()
            self.wait(lambda: len(self.events) == 2)
            self.assertEqual(speak.call_count, 2)
            self.assertEqual([data["busy"] for _, data in self.events], [True, False])
