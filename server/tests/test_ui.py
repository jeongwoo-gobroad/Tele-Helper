"""Drive the parent's touch paths using a local QObject. Never send mail or power off."""

import os
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QObject, QPoint, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFontDatabase, QImage
from PyQt6.QtTest import QSignalSpy, QTest
from PyQt6.QtWidgets import QAbstractButton, QApplication, QCheckBox, QFrame, QLabel, QLineEdit

from tele.ui import Window
from tele.store import DEFAULTS, VOICES
from tele.ui.widgets import ArticleButton, Bar, MENU, SourceCard
from tele.ui.window import LESSONS


class Backend(QObject):
    changed = pyqtSignal(str, dict)
    frame = pyqtSignal(object)
    mock = True

    def __init__(self):
        super().__init__()
        self.preferences = DEFAULTS.copy()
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
        for theme in ("light", "dark"):
            for font in (90, 100, 120):
                self.backend.changed.emit("settings", {"theme": theme, "font": font})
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
        self.assertEqual(self.backend.calls[-1], ("send", {"text": "사진을 보고 싶어요", "deep": False}))
        self.assertFalse(self.w.record.isEnabled())
        self.backend.changed.emit("reply", {"text": "왼쪽을 누르세요.", "cell": "B3"})
        self.assertIn("AI  ·  B3 칸", self.labels())
        for name, text in [("했어요", "지시한 걸 했어요"), ("잘 안돼요", "잘 안돼요"),
                           ("모르겠어요", "모르겠어요")]:
            self.tap(name)
            expected = {"text": text, "deep": False}
            if name == "잘 안돼요":
                expected["retry"] = True
            self.assertEqual(self.backend.calls[-1], ("send", expected))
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
                {"title": "인증 주소", "url": "https://name@example.org/"},
                {"title": "바르지 않은 주소", "url": "https://@example.org/"},
                {"title": "일반 주소", "url": "http://example.org/"},
                {"title": "주소 없음"},
                None,
            ],
        })
        self.assertEqual(len(self.w.page.findChildren(Bar)), 2)
        self.assertIn("출처", self.labels())
        self.assertNotIn("외부 파일", self.labels())
        self.assertEqual(len(self.w.page.findChildren(SourceCard)), 1)

    def expand_source(self, card):
        ready = QSignalSpy(card.code.ready)
        self.w.feed.ensureWidgetVisible(card.toggle, 0, 0)
        QTest.mouseClick(card.toggle, Qt.MouseButton.LeftButton)
        self.assertTrue(ready or ready.wait(3000))
        QTest.qWait(80)
        self.assertTrue(card.detail.isVisible())
        self.assertEqual(card.toggle.accessibleName(), "QR코드 접기")

    def test_web_sources_stay_folded_until_tapped(self):
        self.backend.changed.emit("settings", {"theme": "dark", "font": 120})
        self.tap("chat")
        raw = "https://example.org/item?key=a%2Fb%41+z&value=7#part-2"
        self.backend.changed.emit("reply", {"text": "답변입니다. " * 70, "sources": [
            {"title": "참고 자료 하나", "url": raw},
            {"title": "참고 자료 둘", "url": "https://example.net/"},
        ]})
        QTest.qWait(60)
        first, second = self.w.page.findChildren(SourceCard)
        self.assertEqual(first.toggle.accessibleName(), "QR코드 표시하기")
        self.assertIn("example.org", self.labels())
        self.assertFalse(first.detail.isVisible())
        self.assertFalse(first.started)
        self.assertLess(self.w.feed.verticalScrollBar().value(), first.y())
        self.expand_source(first)
        self.assertFalse(second.detail.isVisible())
        self.assertFalse(second.started)
        self.assertEqual(first.code.payload, raw.encode("ascii"))
        self.assertEqual(self.w.size(), QSize(720, 1280))
        viewport = self.w.feed.viewport()
        top = first.image.mapTo(viewport, QPoint()).y()
        self.assertGreaterEqual(top, 0)
        self.assertLessEqual(top + first.image.height(), viewport.height())
        image = first.image.pixmap().toImage()
        self.assertEqual(image.width(), image.height())
        self.assertGreater(image.width(), 460)
        white = Qt.GlobalColor.white
        start = next(x for x in range(image.width()) if image.pixelColor(x, x) != white)
        self.assertEqual(start % 4, 0)
        unit = start // 4
        self.assertGreaterEqual(unit, 3)
        self.assertEqual(image.width() % unit, 0)
        for x in range(image.width()):
            self.assertEqual(image.pixelColor(x, start - 1), white)
            self.assertEqual(image.pixelColor(x, image.height() - start), white)
            self.assertEqual(image.pixelColor(start - 1, x), white)
            self.assertEqual(image.pixelColor(image.width() - start, x), white)
        self.tap("source-qr")
        self.assertFalse(first.detail.isVisible())
        self.assertEqual(first.toggle.accessibleName(), "QR코드 표시하기")

    def test_too_long_source_does_not_render_partial_address(self):
        self.tap("chat")
        self.backend.changed.emit("reply", {"text": "자료입니다.", "sources": [
            {"title": "긴 주소", "url": "https://example.org/" + "x" * 4000},
            {"title": "한글 페이지", "url": "https://example.org/서울"},
        ]})
        self.app.processEvents()
        long, normal = self.w.page.findChildren(SourceCard)
        self.expand_source(long)
        self.assertIn("주소가 너무 길어", long.hint.text())
        self.assertFalse(long.image.isVisible())
        self.expand_source(normal)
        self.assertEqual(normal.code.payload, b"https://example.org/%EC%84%9C%EC%9A%B8")
        self.assertTrue(normal.image.isVisible())
        self.assertTrue(long.detail.isVisible())

    def test_chat_web_checkbox_during_review_and_stream(self):
        self.backend.changed.emit("settings", {"theme": "dark", "font": 120})
        self.tap("chat")
        box = self.w.page.findChild(QCheckBox, "web-reference")
        self.assertEqual(box.text(), "웹 참고")
        self.assertFalse(box.isChecked())
        self.assertEqual(box.height(), self.w.record.height())
        self.assertEqual(box.y(), self.w.record.y())
        self.assertGreater(box.x(), self.w.record.geometry().right())
        self.assertEqual(self.w.size(), QSize(720, 1280))
        self.record("처음 질문")
        QTest.mouseClick(box, Qt.MouseButton.LeftButton, pos=QPoint(box.width() - 14, 40))
        self.assertTrue(box.isChecked())
        self.record("웹에서 찾아 주세요.")
        self.assertTrue(box.isChecked())
        self.assertTrue(self.w.submit.isVisible())
        self.tap("send")
        self.assertEqual(self.backend.calls[-1], ("send", {"text": "웹에서 찾아 주세요.", "web_required": True, "deep": False}))
        self.assertIn("웹에서 찾아보고 있어요…", self.labels())
        self.assertFalse(box.isEnabled())
        self.backend.changed.emit("partial", {"text": "검색한 결과"})
        self.assertFalse(box.isEnabled())
        self.backend.changed.emit("reply", {
            "text": "검색한 결과예요.", "sources": [{"title": "출처", "url": "https://example.org"}],
        })
        self.assertIn("AI  ·  웹 참고", self.labels())
        self.assertTrue(box.isChecked())
        self.tap("web-reference")
        self.record("다음 질문")
        self.tap("send")
        self.assertEqual(self.backend.calls[-1], ("send", {"text": "다음 질문", "web_required": False, "deep": False}))
        self.backend.changed.emit("error", {"text": "웹 검색을 마치지 못했어요."})
        self.tap("web-reference")
        self.tap("home")
        self.tap("chat")
        self.assertFalse(self.w.web_reference.isChecked())
        self.tap("home")
        for name in ("reserve", "assist", "learn"):
            self.tap(name)
            if name == "learn":
                self.tap("영어")
                self.tap("초급")
                self.tap("식당 주문")
            self.assertIsNone(self.w.page.findChild(QCheckBox, "web-reference"))
            self.tap("home")

    def test_stream_reuses_wait_bubble_and_finalizes_chart(self):
        self.tap("chat")
        self.record("두 과일을 비교해 주세요.")
        self.tap("send")
        bubble = self.w.pending
        count = self.w.feed.items.count()
        self.assertIn("답변을 준비하고 있어요…", self.labels())
        self.backend.changed.emit("status", {"text": "답변을 준비하고 있어요…", "busy": True})
        self.assertFalse(self.w.status.isVisible())
        self.assertTrue(self.w.wait_timer.isActive())
        self.w.wait_timer.timeout.emit()
        self.assertNotIn("답변을 준비하고 있어요…", self.labels())
        for partial in ("사과", "사과는 2개", "사과는 2개이고 배는"):
            self.backend.changed.emit("partial", {"text": partial})
            self.assertIs(self.w.pending, bubble)
            self.assertFalse(self.w.wait_timer.isActive())
            self.assertEqual(bubble.message.text(), partial)
            self.assertEqual(self.w.feed.items.count(), count)
            self.assertFalse(self.w.record.isEnabled())
        self.backend.changed.emit("reply", {
            "text": "사과 2개, 배 3개입니다.", "unit": "개",
            "chart": [{"label": "사과", "value": 2}, {"label": "배", "value": 3}],
            "sources": [{"url": "https://example.org", "title": "수치 출처"}],
        })
        self.assertIsNone(self.w.pending)
        self.assertEqual(self.labels().count("사과 2개, 배 3개입니다."), 1)
        self.assertEqual(len(bubble.findChildren(Bar)), 2)
        self.assertEqual(self.w.feed.items.count(), count + 1)
        self.assertIn("수치 출처", self.labels())
        self.assertTrue(self.w.record.isEnabled())
        self.backend.changed.emit("partial", {"text": "늦은 조각"})
        self.assertNotIn("늦은 조각", self.labels())

    def test_stream_preserves_manual_scroll_and_clears_incomplete_reply(self):
        self.tap("assist")
        frame = QImage(200, 400, QImage.Format.Format_RGB32)
        frame.fill(Qt.GlobalColor.white)
        self.backend.frame.emit(frame)
        self.record("사진을 볼래요.")
        self.tap("send")
        self.backend.changed.emit("partial", {"text": "사진을 보는 방법입니다. " * 24})
        QTest.qWait(80)
        bar = self.w.feed.verticalScrollBar()
        self.assertGreater(bar.maximum(), 0)
        self.assertLessEqual(bar.value(), self.w.pending.y())
        bar.setValue(0)
        self.backend.changed.emit("partial", {"text": "사진을 보는 방법입니다. " * 25})
        QTest.qWait(60)
        self.assertEqual(bar.value(), 0)
        self.backend.changed.emit("error", {"text": "연결이 끊겼어요."})
        self.assertIsNone(self.w.pending)
        self.assertIn("연결이 끊겼어요.", self.labels())
        self.assertFalse(any("보는 방법" in label for label in self.labels()))
        self.assertTrue(self.w.record.isEnabled())
        self.record("사진을 볼래요.")
        self.tap("send")
        self.backend.changed.emit("partial", {"text": "오른쪽에 있는"})
        self.backend.changed.emit("reply", {"text": "오른쪽에 있는 사진을 눌러요.", "cell": "B3"})
        self.assertIn("AI  ·  B3 칸", self.labels())
        self.tap("했어요")
        self.assertTrue(self.w.wait_timer.isActive())
        self.tap("home")
        self.assertFalse(self.w.wait_timer.isActive())
        self.assertIsNone(self.w.pending)

    def test_language_lesson_and_back(self):
        self.assertGreaterEqual(len(LESSONS["situation"][1]), 6)
        for language, level in [("영어", "초급"), ("일본어", "하"), ("영어", "중")]:
            self.tap("learn")
            self.tap(language)
            self.tap(level)
            self.tap("식당 주문")
            self.assertEqual(self.backend.calls[-1], ("learn", {
                "language": language, "level": level, "situation": "식당 주문", "deep": False,
            }))
            self.tap("back")
            self.assertEqual(self.w.step, "situation")
            self.tap("back")
            self.assertEqual(self.w.step, "level")
            self.tap("home")

    def test_lesson_header_flags_and_stream(self):
        self.backend.changed.emit("settings", {"font": 120, "theme": "dark"})
        for language, badge in (("영어", "🇺🇸"), ("일본어", "🇯🇵")):
            self.tap("learn")
            self.assertIn("English", self.labels())
            self.assertIn("日本語", self.labels())
            self.tap(language)
            self.tap("초급")
            self.tap("호텔 체크인")
            header = next(f for f in self.w.page.findChildren(QFrame, "panel")
                          if f.accessibleName() == f"{badge} | {language} | 호텔 체크인")
            self.assertEqual(len(header.findChildren(QFrame, "divider")), 2)
            flag_label = next(q for q in header.findChildren(QLabel) if q.accessibleName() == badge)
            self.assertFalse(flag_label.pixmap().isNull())
            self.assertIn("초급", self.labels())
            self.assertEqual(self.w.size(), QSize(720, 1280))
            self.assertTrue(self.w.wait_timer.isActive())
            self.backend.changed.emit("partial", {"text": "호텔에서"})
            self.assertIn("호텔에서", self.labels())
            self.tap("back")
            self.backend.changed.emit("partial", {"text": "호텔에서 연습해요."})
            self.assertNotIn("호텔에서 연습해요.", self.labels())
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

    def test_history_preserves_web_chart_and_source(self):
        self.tap("history")
        self.w._detail({"mode": "chat", "title": "위성", "summary": "개수를 비교했어요.",
                        "messages": [{"role": "assistant", "content": "화성이 한 개 더 많아요.",
                                      "chart": [{"label": "지구", "value": 1}, {"label": "화성", "value": 2}],
                                      "sources": [{"title": "NASA", "url": "https://science.nasa.gov/"}]}]})
        self.assertEqual(len(self.w.page.findChildren(Bar)), 2)
        self.assertIsNotNone(self.w.page.findChild(ArticleButton))
        self.assertIn("AI  ·  웹 참고", self.labels())
        card = self.w.page.findChild(SourceCard)
        self.assertFalse(card.detail.isVisible())
        self.expand_source(card)
        self.assertTrue(card.image.isVisible())
        self.tap("source-qr")
        self.assertFalse(card.detail.isVisible())

    def test_settings_and_power_confirmation(self):
        self.tap("settings")
        for name in ("gain-plus", "volume-minus", "font-plus"):
            self.tap(name)
        self.assertEqual(self.w.prefs, {**DEFAULTS, "font": 110, "volume": 60, "gain": 110})
        self.tap("done")
        self.tap("shutdown")
        self.tap("back")
        self.assertNotIn(("shutdown", {}), self.backend.calls)
        self.tap("shutdown")
        self.tap("confirm")
        self.assertEqual(self.backend.calls[-1], ("shutdown", {}))

    def test_display_preferences_and_bounds(self):
        self.tap("settings")
        self.tap("theme-dark")
        self.assertTrue(self.w.theme.dark)
        self.assertEqual(self.backend.calls[-1][1]["theme"], "dark")
        self.assertTrue(self.w.page.findChild(QAbstractButton, "theme-dark").isChecked())
        self.tap("font-plus")
        self.tap("font-plus")
        for _ in range(5):
            self.tap("idle_minutes-minus")
        self.assertIn("0분  ·  사용 안 함", self.labels())
        self.assertFalse(self.w.page.findChild(QAbstractButton, "idle_minutes-minus").isEnabled())
        self.tap("idle_minutes-plus")
        self.assertEqual(self.backend.calls[-1][1]["idle_minutes"], 1)
        self.backend.changed.emit("settings", {"idle_minutes": 120})
        self.assertIn("120분 뒤", self.labels())
        self.assertFalse(self.w.page.findChild(QAbstractButton, "idle_minutes-plus").isEnabled())
        self.backend.changed.emit("error", {"text": "소리 장치를 연결하면 저장한 설정이 적용돼요."})
        self.app.processEvents()
        self.assertEqual(self.w.size(), QSize(720, 1280))
        self.tap("theme-light")
        self.assertFalse(self.w.theme.dark)

    def test_ai_voice_settings_fit_and_keep_system_sound(self):
        self.tap("settings")
        self.tap("ai-voice")
        self.w._tick()
        for voice in VOICES:
            self.tap("voice-" + voice)
            self.assertEqual(self.backend.calls[-1], ("settings", {"ai_voice": voice}))
            self.assertTrue(self.w.page.findChild(QAbstractButton, "voice-" + voice).isChecked())
            self.assertEqual(self.w.prefs["ai_voice"], voice)
        self.assertNotIn(("voice_sample", {}), self.backend.calls)
        self.tap("ai_volume-minus")
        self.assertEqual(self.backend.calls[-1], ("settings", {"ai_volume": 90}))
        self.assertEqual(self.w.prefs["volume"], DEFAULTS["volume"])
        for _ in range(3):
            self.tap("ai_speed-minus")
        self.assertIn("70%", self.labels())
        self.assertFalse(self.w.page.findChild(QAbstractButton, "ai_speed-minus").isEnabled())
        for _ in range(6):
            self.tap("ai_speed-plus")
        self.assertIn("130%", self.labels())
        self.assertFalse(self.w.page.findChild(QAbstractButton, "ai_speed-plus").isEnabled())
        self.tap("voice-done")
        self.w._tick()
        self.tap("theme-dark")
        self.tap("font-plus")
        self.tap("font-plus")
        self.tap("ai-voice")
        self.assertIn("130%", self.labels())
        self.assertIn("90%", self.labels())
        self.backend.changed.emit("error", {"text": "현재 음성을 재생할 수 없어요. 소리 장치를 다시 연결해 주세요."})
        self.app.processEvents()
        self.assertEqual(self.w.size(), QSize(720, 1280))
        self.assertTrue(self.w.page.findChild(QAbstractButton, "voice-" + VOICES[-1]).isChecked())
        self.tap("back")
        self.assertEqual(self.w.mode, "settings")
        self.tap("done")

    def test_voice_sample_busy_muted_and_navigation(self):
        self.tap("settings")
        self.tap("ai-voice")
        self.backend.changed.emit("settings", {"ai_volume": 0})
        self.assertFalse(self.w.sample.isEnabled())
        self.tap("ai_volume-plus")
        self.assertTrue(self.w.sample.isEnabled())
        self.backend.changed.emit("settings", {"volume": 0})
        self.assertFalse(self.w.sample.isEnabled())
        self.backend.changed.emit("settings", {"volume": 40})
        self.tap("voice-sample")
        self.assertEqual(self.backend.calls[-1], ("voice_sample", {}))
        self.backend.changed.emit("status", {"text": "미리 듣는 중", "busy": True})
        self.assertFalse(self.w.sample.isEnabled())
        self.assertFalse(self.w.page.findChild(QAbstractButton, "voice-cedar").isEnabled())
        self.assertFalse(self.w.page.findChild(QAbstractButton, "ai_speed-plus").isEnabled())
        self.backend.changed.emit("error", {"text": "듣지 못했어요."})
        self.assertTrue(self.w.sample.isEnabled())
        self.tap("voice-sample")
        self.backend.changed.emit("status", {"text": "미리 듣기 완료", "busy": False})
        self.assertIn("미리 듣기 완료", self.labels())
        self.tap("voice-sample")
        self.tap("back")
        self.assertEqual(self.backend.calls[-2:], [("leave", {}), ("enter", {"mode": "settings"})])
        self.assertNotIn("미리 듣는 중", self.labels())

    @patch("tele.ui.window.korean_time")
    def test_auto_theme_preserves_call_and_switches_at_boundaries(self, now):
        now.return_value = datetime(2026, 6, 21, 12)
        self.tap("settings")
        self.tap("theme-auto")
        self.assertFalse(self.w.theme.dark)
        self.assertIn("일출", self.w.sun_times.text())
        self.tap("done")
        self.tap("remote")
        self.tap("confirm")
        self.backend.changed.emit("note", {"text": "오른쪽을 봐 주세요."})
        page = self.w.page
        calls = self.backend.calls.copy()
        light = self.w.date.palette().windowText().color()
        now.return_value = datetime.combine(now.return_value.date(), self.w.sunset)
        self.w._tick()
        self.assertTrue(self.w.theme.dark)
        self.assertNotEqual(self.w.date.palette().windowText().color(), light)
        now.return_value = datetime(2026, 6, 22)
        self.w._tick()
        self.assertTrue(self.w.theme.dark)
        now.return_value = datetime.combine(now.return_value.date(), self.w.sunrise)
        self.w._tick()
        self.assertFalse(self.w.theme.dark)
        self.assertEqual(self.w.date.palette().windowText().color(), light)
        self.assertIs(self.w.page, page)
        self.assertIn("오른쪽을 봐 주세요.", self.labels())
        self.assertEqual(self.backend.calls, calls)

    @patch("tele.ui.window.korean_time")
    def test_midnight_schedule_and_fixed_overrides(self, now):
        now.return_value = datetime(2026, 6, 21, 23, 59)
        self.tap("settings")
        self.w._tick()
        self.assertFalse(self.w.theme.dark)
        summer = self.w.sun_times.text()
        now.return_value = datetime(2026, 12, 21, 12)
        self.tap("theme-dark")
        self.w._tick()
        self.assertTrue(self.w.theme.dark)
        self.assertNotEqual(self.w.sun_times.text(), summer)
        self.tap("theme-auto")
        self.assertFalse(self.w.theme.dark)
