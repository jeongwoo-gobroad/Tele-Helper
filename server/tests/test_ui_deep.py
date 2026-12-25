"""Touch-only tests for selecting the model without making paid requests."""

import unittest

if __package__:
    from . import test_ui as ui
else:
    import test_ui as ui

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QAbstractButton, QCheckBox


WARNING = "고성능 모델이라 응답 속도가 느릴 수 있습니다"


class DeepOptionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ui.WindowTest.setUpClass()

    def setUp(self):
        screen = ui.WindowTest()
        screen.setUp()
        self.addCleanup(screen.tearDown)
        self.w, self.backend = screen.w, screen.backend
        self.tap, self.record = screen.tap, screen.record
        self.backend.changed.emit("settings", {"font": 120, "theme": "dark"})

    def button(self, name):
        return self.w.page.findChild(QAbstractButton, name)

    def reply(self):
        self.backend.changed.emit("reply", {"text": "한 단계씩 도와드릴게요."})

    def test_all_three_recording_rows_fit_and_new_sessions_start_clear(self):
        for theme in ("light", "dark"):
            self.backend.changed.emit("settings", {"theme": theme})
            for mode in ("chat", "assist", "learn"):
                self.tap(mode)
                if mode == "learn":
                    for choice in ("일본어", "초급", "호텔 체크인"):
                        self.tap(choice)
                    self.reply()
                self.assertFalse(self.w.deep.isChecked())
                self.assertEqual(self.w.size(), QSize(720, 1280))
                options = self.w.page.findChildren(QCheckBox)
                self.assertEqual(len(options), 2 if mode in ("chat", "learn") else 1)
                previous = self.w.record
                for box in sorted(options, key=lambda item: item.x()):
                    self.assertEqual(box.height(), self.w.record.height())
                    self.assertEqual(box.y(), self.w.record.y())
                    self.assertGreater(box.x(), previous.geometry().right())
                    self.assertLess(box.geometry().right(), self.w.page.width())
                    self.assertGreater(box.width(), box.fontMetrics().horizontalAdvance(box.text()) + 44)
                    previous = box
                for _ in range(2):
                    button = self.w.record
                    self.assertGreater(button.width(), button.fontMetrics().horizontalAdvance(button.text()) + 38)
                    self.tap("record")
                self.backend.changed.emit("transcript", {"text": "예시"})
                self.tap("deep")
                self.tap("home")
        self.tap("reserve")
        self.assertIsNone(self.button("deep"))

    def test_chat_and_web_choices_are_independent_and_latched_during_send(self):
        self.tap("chat")
        self.tap("web-reference")
        self.record("오늘 소식")
        self.tap("deep")
        self.tap("send")
        self.assertEqual(self.backend.calls[-1], ("send", {
            "text": "오늘 소식", "web_required": True, "deep": True,
        }))
        self.assertFalse(self.w.deep.isEnabled())
        self.assertFalse(self.w.web_reference.isEnabled())
        wait = self.w.pending.message.text()
        self.assertIn(WARNING, wait)
        self.assertIn("웹에서", wait)
        self.w.wait_timer.timeout.emit()
        self.assertNotEqual(wait, self.w.pending.message.text())
        self.backend.changed.emit("partial", {"text": "첫 답변"})
        self.assertFalse(self.w.wait_timer.isActive())
        self.assertEqual(self.w.pending.message.text(), "첫 답변")
        self.reply()
        self.assertTrue(self.w.deep.isChecked())
        self.tap("web-reference")
        self.record("다음 질문")
        self.tap("send")
        self.assertEqual(self.backend.calls[-1], ("send", {
            "text": "다음 질문", "web_required": False, "deep": True,
        }))
        self.backend.changed.emit("error", {"text": "연결 오류"})
        self.assertTrue(self.w.deep.isEnabled() and self.w.deep.isChecked())
        self.tap("home")
        self.tap("chat")
        self.assertFalse(self.w.deep.isChecked())

    def test_assist_suggestion_never_replays_or_counts_transcripts(self):
        self.tap("assist")
        frame = QImage(200, 400, QImage.Format.Format_RGB32)
        frame.fill(Qt.GlobalColor.white)
        self.backend.frame.emit(frame)
        self.record("잘 안돼요")
        self.tap("send")
        self.assertEqual(self.backend.calls[-1], ("send", {"text": "잘 안돼요", "deep": False}))
        self.reply()
        for selection in ("deep-keep", "deep-enable"):
            self.tap("잘 안돼요")
            self.tap("send")
            self.assertEqual(self.backend.calls[-1], ("send", {
                "text": "잘 안돼요", "deep": False, "retry": True,
            }))
            self.reply()
            self.assertFalse(self.w.deep_prompt.isVisible())
            calls = self.backend.calls.copy()
            self.backend.changed.emit("suggest_deep", {})
            self.assertTrue(self.w.deep_prompt.isVisible())
            self.assertFalse(self.w.record.isEnabled())
            self.assertFalse(self.button("잘 안돼요").isVisible())
            self.assertEqual(self.w.size(), QSize(720, 1280))
            self.tap(selection)
            self.assertEqual(self.backend.calls, calls)
            self.assertEqual(self.w.deep.isChecked(), selection == "deep-enable")
        for label, text in (("했어요", "지시한 걸 했어요"), ("모르겠어요", "모르겠어요")):
            self.tap(label)
            self.tap("send")
            self.assertEqual(self.backend.calls[-1], ("send", {"text": text, "deep": True}))
            self.assertIn(WARNING, self.w.pending.message.text())
            self.reply()
            self.backend.changed.emit("suggest_deep", {})
            self.assertFalse(self.w.deep_prompt.isVisible())

    def test_lesson_can_select_before_first_reply_and_change_later(self):
        for item in ("learn", "영어", "초급", "deep", "web-reference", "식당 주문"):
            self.tap(item)
        self.assertEqual(self.backend.calls[-1], ("learn", {
            "language": "영어", "level": "초급", "situation": "식당 주문", "deep": True,
            "practice": "study", "web_required": True,
        }))
        self.assertIn(WARNING, self.w.pending.message.text())
        self.assertIn("웹에서", self.w.pending.message.text())
        self.reply()
        self.assertTrue(self.w.deep.isChecked())
        self.assertTrue(self.w.web_reference.isChecked())
        self.tap("deep")
        self.record("Coffee, please.")
        self.tap("send")
        self.assertEqual(self.backend.calls[-1], ("send", {
            "text": "Coffee, please.", "deep": False, "web_required": True,
        }))
        self.assertNotIn(WARNING, self.w.pending.message.text())
        self.tap("back")
        self.assertFalse(self.w.deep.isChecked())
        self.assertFalse(self.w.web_reference.isChecked())

    def test_threshold_bounds_and_disabled_suggestions(self):
        self.tap("settings")
        self.assertEqual(self.w.values["deep_after"].text(), "2회")
        for _ in range(8):
            self.tap("deep_after-plus")
        self.assertEqual(self.w.values["deep_after"].text(), "10회")
        self.assertFalse(self.button("deep_after-plus").isEnabled())
        for _ in range(10):
            self.tap("deep_after-minus")
        self.assertEqual(self.backend.calls[-1], ("settings", {"deep_after": 0}))
        self.assertEqual(self.w.values["deep_after"].text(), "끔")
        self.assertFalse(self.button("deep_after-minus").isEnabled())
        self.assertEqual(self.w.size(), QSize(720, 1280))
        self.tap("done")
        self.tap("assist")
        self.reply()
        self.backend.changed.emit("suggest_deep", {})
        self.assertFalse(self.w.deep_prompt.isVisible())
        self.tap("deep")
        self.assertTrue(self.w.deep.isChecked())
