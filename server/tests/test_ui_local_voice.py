"""Touch-only voice selection and previews. Never play audio in the test suite."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

if __package__:
    from . import test_ui as ui
else:
    import test_ui as ui

from PyQt6.QtCore import QSize
from PyQt6.QtWidgets import QAbstractButton, QLabel


class LocalVoiceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ui.WindowTest.setUpClass()

    def setUp(self):
        screen = ui.WindowTest()
        self.backend = screen.backend = ui.Backend()
        self.backend.services = SimpleNamespace(env={"TELE_TTS": "openai"})
        self.backend.preferences.pop("tts_engine", None)
        self.backend.preferences["ai_voice"] = "marin"
        self.w = screen.w = ui.Window(self.backend, QSize(720, 1280))
        self.addCleanup(screen.tearDown)
        self.w.show()
        screen.app.processEvents()
        self.tap, self.labels = screen.tap, screen.labels
        self.tap("settings")
        self.tap("ai-voice")

    def test_presets_and_preview_languages_fit(self):
        self.assertIsNone(self.w.page.findChild(QAbstractButton, "voice-marin"))
        self.assertTrue(self.w.page.findChild(QAbstractButton, "voice-seoyeon").isChecked())
        for font, theme in ((100, "light"), (120, "dark"), (120, "light")):
            self.backend.changed.emit("settings", {"font": font, "theme": theme})
            self.assertIn("미국 영어", self.labels())
            for voice, names in (("seoyeon", ("서연", "유키", "그레이스")),
                                 ("minjun", ("민준", "하루토", "대니")),
                                 ("jihoon", ("지훈", "하루토", "맥스"))):
                self.tap("voice-" + voice)
                self.assertEqual(self.backend.calls[-1], ("settings", {"ai_voice": voice}))
                selected = [b for b in self.w.choices if b.isChecked()]
                self.assertEqual(len(selected), 1)
                for name in names:
                    self.assertIn(name, selected[0].accessibleName())
                for label in selected[0].findChildren(QLabel):
                    self.assertGreaterEqual(label.width(), label.fontMetrics().horizontalAdvance(label.text()))
            for code in ("ko", "ja", "en"):
                self.tap("voice-sample-" + code)
                self.assertEqual(self.backend.calls[-1], ("voice_sample", {"language": code}))
                self.assertFalse(any(b.isEnabled() for b in self.w.samples + self.w.choices))
                self.assertFalse(any(b.isEnabled() for b in self.w.engines.values()))
                self.backend.changed.emit("error", {"text": "지금 음성을 들려드릴 수 없어요. 화면의 글을 읽어 주세요."})
                self.assertTrue(any("화면의 글" in label for label in self.labels()))
                self.assertEqual(self.w.size(), QSize(720, 1280))
                self.assertTrue(self.w.date.isVisible())

    def test_reading_method_waits_for_saved_choice_and_restores_its_voice(self):
        self.assertTrue(self.w.engines["local"].isChecked())
        self.assertTrue(any("OpenAI" in s and "전송" in s and "요금" in s for s in self.labels()))
        self.tap("voice-minjun")
        with patch.object(self.backend, "action") as action:
            self.tap("tts-openai")
            action.assert_called_once_with("settings", {"tts_engine": "openai"})
            self.backend.changed.emit("error", {"text": "설정을 저장할 수 없어요."})
            self.assertTrue(self.w.engines["local"].isChecked())
            self.assertFalse(self.w.engines["openai"].isChecked())
        for theme in ("light", "dark"):
            self.backend.changed.emit("settings", {"font": 120, "theme": theme})
            self.assertIn("미국 영어", self.labels())
            for engine, voice in (("openai", "sage"), ("local", "minjun")):
                with patch.object(self.backend, "action") as action:
                    self.tap("tts-" + engine)
                    action.assert_called_once_with("settings", {"tts_engine": engine})
                self.backend.changed.emit("settings", {"tts_engine": engine, "ai_voice": voice})
                self.backend.changed.emit("error", {"text": "지금 음성을 들려드릴 수 없어요. 화면의 글을 읽어 주세요."})
                self.assertTrue(any("화면의 글" in label for label in self.labels()))
                self.assertTrue(self.w.engines[engine].isChecked())
                self.assertTrue(self.w.page.findChild(QAbstractButton, "voice-" + voice).isChecked())
                self.assertEqual(self.w.size(), QSize(720, 1280))
                self.assertTrue(self.w.date.isVisible())
        self.assertFalse(any(name == "voice_sample" for name, _ in self.backend.calls))

    def test_mute_controls_and_stop_on_navigation(self):
        self.backend.changed.emit("settings", {"ai_volume": 0})
        self.assertFalse(any(b.isEnabled() for b in self.w.samples))
        self.tap("ai_volume-plus")
        self.tap("ai_speed-minus")
        self.assertEqual(self.w.prefs["ai_speed"], 90)
        self.backend.changed.emit("settings", {"volume": 0})
        self.assertFalse(any(b.isEnabled() for b in self.w.samples))
        self.backend.changed.emit("settings", {"volume": 40})
        self.tap("voice-sample-ko")
        self.backend.changed.emit("status", {"text": "미리 듣기를 마쳤어요.", "busy": False})
        self.assertTrue(all(b.isEnabled() for b in self.w.samples))
        self.tap("voice-sample-ja")
        self.tap("back")
        self.assertEqual(self.backend.calls[-2:], [("leave", {}), ("enter", {"mode": "settings"})])
        self.tap("ai-voice")
        self.tap("voice-sample-en")
        self.tap("home")
        self.assertEqual(self.backend.calls[-1], ("leave", {}))
