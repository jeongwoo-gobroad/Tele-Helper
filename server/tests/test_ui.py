"""Drive the parent's touch paths using a local QObject. Never send mail or power off."""

import os
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QObject, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFontDatabase, QImage
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QAbstractButton, QApplication, QLabel, QLineEdit

from tele.ui import Window
from tele.ui.widgets import ArticleButton, Bar, MENU
from tele.ui.window import LESSONS


class Backend(QObject):
    changed = pyqtSignal(str, dict)
    frame = pyqtSignal(object)
    mock = True

    def __init__(self):
        super().__init__()
        self.preferences = {"font": 100, "volume": 70, "gain": 100}
        self.calls = []

    def action(self, name, data):
        self.calls.append((name, data))
        if name == "settings":
            self.changed.emit(name, data)


class WindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        # Windows의 offscreen 플러그인은 시스템 글꼴을 자동으로 읽지 않는다.
        if os.name == "nt":
            for weight in ("Regular", "Bold"):
                path = Path(os.environ["WINDIR"]) / "Fonts" / f"NotoSansKR-{weight}.ttf"
                if path.exists():
                    QFontDatabase.addApplicationFont(str(path))

    def setUp(self):
        self.backend = Backend()
        self.w = Window(self.backend, QSize(720, 1280))
        self.w.show()
        self.app.processEvents()

    def tearDown(self):
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()

    def tap(self, name):
        button = self.w.page.findChild(QAbstractButton, name)
        self.assertIsNotNone(button, name)
        self.assertTrue(button.isVisible() and button.isEnabled(), name)
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.app.processEvents()

    def labels(self):
        self.app.processEvents()
        return [label.text() for label in self.w.page.findChildren(QLabel) if label.isVisible()]

    def record(self, text):
        self.tap("record")
        self.assertTrue(self.w.recording)
        self.tap("record")
        self.assertFalse(self.w.recording)
        self.backend.changed.emit("transcript", {"text": text})
        self.app.processEvents()

    def test_menu_navigation_and_portrait_fit(self):
        for font in (90, 100, 120):
            self.backend.changed.emit("settings", {**self.backend.preferences, "font": font})
            self.tap("home")
            for name in MENU:
                self.tap(name)
                self.assertEqual(self.w.mode, name)
                self.assertEqual(self.w.size(), QSize(720, 1280))
                self.assertIsNone(self.w.page.findChild(QLineEdit))
                self.assertTrue(self.w.date.isVisible())
                self.assertTrue(self.w.page.findChild(QAbstractButton, "back").isVisible())
                self.tap("home")
        self.assertNotIn(("shutdown", {}), self.backend.calls)
        self.assertNotIn(("enter", {"mode": "remote"}), self.backend.calls)

    def test_explicit_screen_sharing_consent_and_disconnect(self):
        self.tap("remote")
        self.tap("cancel")
        self.assertFalse(self.backend.calls)
        self.tap("remote")
        self.tap("confirm")
        self.assertEqual(self.backend.calls, [("enter", {"mode": "remote"})])
        frame = QImage(200, 400, QImage.Format.Format_RGB32)
        frame.fill(Qt.GlobalColor.white)
        self.backend.frame.emit(frame)
        image = self.w.preview.pixmap()
        self.assertLessEqual(image.height(), self.w.preview.height())
        self.assertAlmostEqual(image.height() / image.width(), 2, places=2)
        self.backend.changed.emit("note", {"text": "아래에 있는 전화 그림을 누르세요."})
        self.assertIn("아래에 있는 전화 그림을 누르세요.", self.labels())
        self.tap("disconnect")
        self.backend.frame.emit(frame)
        self.assertIsNone(self.w.preview)
        self.assertEqual(self.backend.calls[-1], ("leave", {}))

    def test_assist_transcription_retry_feedback_and_error(self):
        self.tap("assist")
        self.assertTrue(all(not button.isVisible() for button in self.w.controls))
        self.record("처음 말한 내용")
        self.record("사진을 보고 싶어요")
        self.assertNotIn("처음 말한 내용", self.labels())
        self.tap("send")
        self.assertEqual(self.w.transcript, "사진을 보고 싶어요")
        self.backend.frame.emit(QImage(200,400,QImage.Format.Format_RGB32))
        self.assertNotIn("send", [op for op, _ in self.backend.calls])
        self.tap("send")
        self.assertEqual(self.backend.calls[-1], ("send", {"text": "사진을 보고 싶어요"}))
        self.assertFalse(self.w.record.isEnabled())
        self.backend.changed.emit("reply", {"text": "왼쪽을 누르세요.", "cell": "B3"})
        self.assertIn("AI  ·  B3 칸", self.labels())
        for name, text in [("했어요", "지시한 걸 했어요"), ("잘 안돼요", "잘 안돼요"),
                           ("모르겠어요", "모르겠어요")]:
            self.tap(name)
            self.assertEqual(self.backend.calls[-1], ("send", {"text": text}))
            self.backend.changed.emit("error", {"text": "다시 시도해 주세요."})
            self.assertTrue(self.w.record.isEnabled())
        self.tap("record")
        self.tap("home")
        self.backend.changed.emit("transcript", {"text": "늦게 도착한 내용"})
        self.assertNotIn("늦게 도착한 내용", self.labels())

    def test_auto_stop_and_cancel(self):
        self.tap("chat")
        self.assertEqual(self.w.mic_timeout.interval(), 90_000)
        self.w.mic_timeout.setInterval(40)
        self.tap("record")
        self.backend.changed.emit("notice", {"text":"카메라 확인"})
        self.assertTrue(self.w.recording)
        QTest.qWait(120)
        self.assertEqual(self.backend.calls[-1], ("stop", {}))
        self.backend.changed.emit("error", {"text": "다시 말해 주세요."})
        self.tap("record")
        self.tap("home")
        self.assertFalse(self.w.mic_timeout.isActive())

    @patch("tele.ui.window.korean_time")
    def test_reservation_future_only_midnight_and_single_submission(self, now):
        now.return_value = datetime(2026, 12, 31, 23, 45)
        self.tap("reserve")
        self.assertFalse(self.w.booking.isEnabled())
        self.tap("time-minus")
        self.assertEqual(self.w.slot, datetime(2027, 1, 1, 0, 0))
        self.tap("day-plus")
        self.tap("time-plus")
        self.record("사진을 보내고 싶어요")
        self.tap("book")
        self.assertEqual(self.backend.calls[-1], ("reserve", {
            "topic": "사진을 보내고 싶어요", "slot": "2027-01-02T00:30",
        }))
        self.assertFalse(self.w.booking.isEnabled())
        self.backend.changed.emit("error", {"text": "연결 오류"})
        now.return_value += timedelta(days=3)
        self.tap("book")
        self.assertEqual([op for op, _ in self.backend.calls].count("reserve"), 1)
        self.backend.changed.emit("reserved", {"text": "요청을 보냈어요."})
        self.assertIn("요청을 보냈어요.", self.labels())

    def test_chart_and_safe_sources(self):
        self.tap("chat")
        self.backend.changed.emit("reply", {
            "text": "차트입니다.", "unit": "개",
            "chart": [{"label": "사과", "value": 2}, {"label": "배", "value": 3}],
            "sources": [
                {"title": "출처", "url": "https://example.org/item"},
                {"title": "외부 파일", "url": "file:///tmp/test"},
            ],
        })
        self.assertEqual(len(self.w.page.findChildren(Bar)), 2)
        self.assertIn("출처", self.labels())
        self.assertNotIn("외부 파일", self.labels())

    def test_language_lesson_and_back(self):
        self.assertGreaterEqual(len(LESSONS["situation"][1]), 6)
        for language, level in [("영어", "초급"), ("일본어", "하"), ("영어", "중")]:
            self.tap("learn")
            self.tap(language)
            self.tap(level)
            self.tap("식당 주문")
            self.assertEqual(self.backend.calls[-1], ("learn", {
                "language": language, "level": level, "situation": "식당 주문",
            }))
            self.tap("back")
            self.assertEqual(self.w.step, "situation")
            self.tap("back")
            self.assertEqual(self.w.step, "level")
            self.tap("home")

    def test_history_details_and_scroll(self):
        self.tap("history")
        self.backend.changed.emit("history", {"items": [{
            "title": "사진을 보내는 법", "summary": "사진을 먼저 골라요.",
            "mode": "assist", "date": "2026-12-21",
            "messages": [{"role": "user", "content": "어디를 눌러요?"}],
        }] * 20})
        QTest.qWait(50)
        button = self.w.page.findChild(ArticleButton)
        self.assertGreater(button.height(), 80)
        self.assertGreater(self.w.feed.verticalScrollBar().maximum(), 0)
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.assertIn("사진을 먼저 골라요.", self.labels())
        self.assertIn("어디를 눌러요?", self.labels())
        self.tap("back")
        self.assertEqual(self.w.step, "list")

    def test_settings_and_power_confirmation(self):
        self.tap("settings")
        for name in ("gain-plus", "volume-minus", "font-plus"):
            self.tap(name)
        self.assertEqual(self.w.prefs, {"font": 110, "volume": 60, "gain": 110})
        self.tap("done")
        self.tap("shutdown")
        self.tap("back")
        self.assertNotIn(("shutdown", {}), self.backend.calls)
        self.tap("shutdown")
        self.tap("confirm")
        self.assertEqual(self.backend.calls[-1], ("shutdown", {}))
