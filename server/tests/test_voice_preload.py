"""Verify local speech startup without loading weights or using audio hardware."""

import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication
from tele.controller import Controller
from tele.services import Services
from tele.store import Store


class VoicePreloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "test.sqlite3"
        self.local = self.enterContext(patch("tele.services.local_tts.LocalSpeech"))
        self.model = self.local.return_value
        self.model.synthesize.return_value = [b"\x01\x00"]
        self.connect = self.enterContext(patch("tele.services.voice._connect"))

    def start(self, *, test_audio=True):
        env = {"TELE_MOCK_AUDIO": "1"}
        if test_audio:
            env["TELE_LOCAL_AUDIO_TEST"] = "1"
        self.api = Services(env)
        self.play = self.enterContext(patch.object(self.api, "_play"))
        self.ctrl = Controller(self.path, self.api)
        self.addCleanup(self.close_controller)

    def close_controller(self):
        self.ctrl.action("leave")
        self.ctrl.audio.shutdown()
        self.ctrl.work.shutdown()
        self.ctrl.deleteLater()
        self.app.processEvents()
        self.connect.assert_not_called()
        self.play.assert_not_called()

    def drain(self):
        self.ctrl.audio.submit(lambda: None).result(timeout=3)

    def test_startup_returns_while_loading_and_first_preview_reuses_model(self):
        started, release, timed_out = threading.Event(), threading.Event(), threading.Event()

        def preload():
            started.set()
            if not release.wait(3):
                timed_out.set()

        self.model.preload.side_effect = preload
        try:
            self.start()
            self.assertTrue(started.wait(2))
            self.assertFalse(self.api.audio_active)
            self.ctrl.action("enter", {"mode": "settings"})
            self.ctrl.action("voice_sample", {"language": "en"})
            self.assertFalse(timed_out.is_set())
            self.model.synthesize.assert_not_called()
            self.assertEqual(self.api.last_pcm, b"")
        finally:
            release.set()
        self.drain()
        self.local.assert_called_once()
        self.model.preload.assert_called_once()
        self.model.synthesize.assert_called_once()
        self.assertEqual(self.api.last_pcm, b"\x01\x00")

    def test_saved_openai_defers_loading_until_local_selected(self):
        Store(self.path).update({"tts_engine": "openai"})
        self.start()
        self.drain()
        self.local.assert_not_called()
        self.ctrl.action("enter", {"mode": "settings"})
        self.ctrl.action("settings", {"tts_engine": "local"})
        self.drain()
        self.local.assert_called_once()
        self.model.preload.assert_called_once()
        self.model.synthesize.assert_not_called()
        self.assertEqual(self.api.last_pcm, b"")

    def test_mock_audio_skips_weights(self):
        self.start(test_audio=False)
        self.drain()
        self.local.assert_not_called()

    def test_first_preview_retries_failed_initialization_locally(self):
        self.local.side_effect = [FileNotFoundError(), self.model]
        with self.assertLogs("tele.services.voice", level="WARNING"):
            self.start()
            self.drain()
        self.local.assert_called_once()
        self.ctrl.action("enter", {"mode": "settings"})
        self.ctrl.action("voice_sample")
        self.drain()
        self.assertEqual(self.local.call_count, 2)
        self.model.synthesize.assert_called_once()
        self.assertEqual(self.api.last_pcm, b"\x01\x00")
