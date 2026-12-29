"""Drive the parent's touch paths using a local QObject. Never send mail or power off."""

import os
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QObject, QPoint, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFontDatabase, QFontMetrics, QImage
from PyQt6.QtTest import QSignalSpy, QTest
from PyQt6.QtWidgets import QAbstractButton, QApplication, QCheckBox, QFrame, QLabel, QLineEdit

from tele.ui import Window
from tele.store import DEFAULTS, VOICES
from tele.ui.ruby import RubyLabel
from tele.ui.widgets import ArticleButton, Bar, MENU, SourceCard
from tele.ui.window import LESSONS


class Backend(QObject):
    changed = pyqtSignal(str, dict)
    frame = pyqtSignal(object)
    mock = True
    assist_search = False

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

    def test_full_frame_notice_is_local_and_leaves_room_for_the_preview(self):
        frame = QImage(480, 960, QImage.Format.Format_RGB32)
        frame.fill(Qt.GlobalColor.white)
        for mode, font in (("assist", 100), ("assist", 120), ("remote", 120)):
            self.backend.changed.emit("settings", {"font": font})
            self.tap("home")
            self.tap(mode)
            if mode == "remote":
                self.tap("confirm")
            self.backend.camera_full_frame = True
            for _ in range(2):
                self.backend.frame.emit(frame)
                self.app.processEvents()
                self.backend.frame.emit(frame)
                hint = self.w.position_hint
                self.assertTrue(hint.isVisible())
                self.assertIn("전체 화면", hint.text())
                self.assertGreater(hint.y(), self.w.preview.geometry().bottom())
                self.assertLessEqual(self.w.preview.pixmap().height(), self.w.preview.height())
                self.assertEqual(self.w.size(), QSize(720, 1280))
            self.backend.frame.emit(None)
            self.assertTrue(self.w.position_hint.isHidden())
            self.backend.frame.emit(frame)
            self.assertTrue(self.w.position_hint.isVisible())
            self.tap("home")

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

    @patch.dict(os.environ, {"TELE_HELPER_NAME": "하늘"})
    def test_public_tour_and_missing_helper_use_family(self):
        from checks.tour import Demo

        self.assertEqual(Demo().helper_name, "가족")
        self.assertEqual(self.w.page.findChild(QAbstractButton, "remote").text(), "가족한테 지원받기")
        self.tap("remote")
        self.assertIn("가족과 연결할까요?", self.labels())
        self.tap("cancel")
        self.assertEqual(self.w.page.findChild(QAbstractButton, "reserve").text(), "가족한테 지원예약")
        self.tap("reserve")
        self.assertEqual(self.w.booking.accessibleName(), "가족에게 예약 요청 보내기")

    def test_helper_name_and_particles_fit_large_text(self):
        for name, partner, subject, theme in (("하늘", "하늘과", "하늘이", "light"),
                                              ("우리집도우미", "우리집도우미와", "우리집도우미가", "dark")):
            backend = Backend()
            backend.helper_name = name
            backend.preferences.update(font=120, theme=theme)
            with self.subTest(name=name), patch.object(self, "w", Window(backend, QSize(720, 1280))):
                self.w.show()
                self.app.processEvents()
                try:
                    self.check_helper_pages(backend, name, partner, subject)
                finally:
                    self.w.close()
                    self.w.deleteLater()

    def check_helper_pages(self, backend, name, partner, subject):
        def check_title(title):
            self.assertEqual(self.w.size(), QSize(720, 1280))
            heading = next(label for label in self.w.page.findChildren(QLabel) if label.text() == title)
            self.assertLessEqual(heading.fontMetrics().horizontalAdvance(title), heading.width())
            self.assertEqual(heading.visibleRegion().boundingRect(), heading.rect())

        remote, reserve = f"{name}한테 지원받기", f"{name}한테 지원예약"
        for mode, title in (("remote", remote), ("reserve", reserve)):
            tile = self.w.page.findChild(QAbstractButton, mode)
            self.assertEqual(tile.accessibleName(), title)
            space = tile.width() - 2 * self.w.p(28)
            font = self.w.theme.font(27, True, tile.caption, space)
            self.assertLessEqual(QFontMetrics(font).horizontalAdvance(tile.caption), space)
        self.tap("remote")
        check_title(remote)
        check_title(f"{partner} 연결할까요?")
        self.assertIn(f"{name}에게 전달돼요", " ".join(self.labels()))
        self.tap("confirm")
        check_title(remote)
        self.assertIn(f"{name}의 메모", self.labels())
        self.assertIn(f"{subject} 남긴 메모가 여기에 보여요.", self.labels())
        self.tap("disconnect")
        self.tap("reserve")
        check_title(reserve)
        book = self.w.booking
        self.assertEqual(book.accessibleName(), f"{name}에게 예약 요청 보내기")
        self.assertLess(book.fontMetrics().horizontalAdvance(book.text()) + book.iconSize().width(), book.width())
        backend.changed.emit("reserved", {"text": "요청을 보냈어요."})
        self.app.processEvents()
        check_title(reserve)
        self.tap("home")
        self.tap("history")
        backend.changed.emit("history", {"items": [{
            "mode": "remote", "title": "사진 보내기", "summary": "사진을 골라요.",
            "date": "2026.12.23 18:25", "messages": [{"role": "assistant", "content": "보냈어요."}],
        }]})
        self.assertIn(f"2026.12.23 18:25  ·  {remote}", self.labels())
        QTest.mouseClick(self.w.page.findChild(ArticleButton), Qt.MouseButton.LeftButton)
        self.assertIn(name, self.labels())

    def test_assist_transcription_retry_feedback_and_error(self):
        self.tap("assist")
        self.assertIn("인터넷 검색 없이 연습해요.", " ".join(self.labels()))
        self.assertIn("비밀번호와 인증번호는 가려 주세요.", " ".join(self.labels()))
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
        self.assertNotIn("웹에서", self.w.pending.message.text())
        self.assertFalse(self.w.record.isEnabled())
        self.backend.changed.emit("reply", {"text": "왼쪽을 누르세요.", "cell": "B3"})
        self.assertIn("AI  ·  B3 칸", self.labels())
        for name, text in [("했어요", "지시한 걸 했어요"), ("잘 안돼요", "잘 안돼요"),
                           ("모르겠어요", "모르겠어요")]:
            count = len(self.backend.calls)
            self.tap(name)
            self.assertEqual(len(self.backend.calls), count)
            self.tap("send")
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

    def drag_button(self, button):
        self.w.feed.ensureWidgetVisible(button, 0, 0)
        bar = self.w.feed.verticalScrollBar()
        before = bar.value()
        delta = 28 if before > 28 else -28
        pos = button.rect().center()
        QTest.mousePress(button, Qt.MouseButton.LeftButton, pos=pos)
        QTest.mouseMove(button, pos + QPoint(0, delta))
        QTest.mouseRelease(button, Qt.MouseButton.LeftButton, pos=pos)
        self.assertEqual(bar.value(), before - delta)
        bar.setValue(before)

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
        self.drag_button(first.toggle)
        self.assertFalse(first.started or first.toggle.isChecked())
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

    def test_assist_optional_web_sources_and_large_qr(self):
        self.backend.assist_search = True
        self.backend.changed.emit("settings", {"font": 120, "theme": "dark"})
        self.tap("assist")
        self.assertIn("필요하면 인터넷 자료도 확인해요.", " ".join(self.labels()))
        self.assertIn("비밀번호와 인증번호는 가려 주세요.", " ".join(self.labels()))
        self.assertIsNone(self.w.web_reference)
        frame = QImage(200, 400, QImage.Format.Format_RGB32)
        frame.fill(Qt.GlobalColor.white)
        self.backend.frame.emit(frame)
        self.record("화면이 어두워요.")
        self.tap("send")
        self.assertNotIn("웹에서", self.w.pending.message.text())
        self.backend.changed.emit("partial", {"text": "웹에서 다시 확인하고 있어요…"})
        self.assertIn("웹에서", self.w.pending.message.text())
        for step, cell in enumerate(("B3", "A2"), start=1):
            if step == 2:
                self.tap("deep")
                self.tap("했어요")
                self.tap("send")
                self.assertNotIn("웹에서", self.w.pending.message.text())
                self.assertIn("고성능 모델", self.w.pending.message.text())
                self.assertFalse(card.toggle.isEnabled())
            bubble = self.w.pending
            self.backend.changed.emit("reply", {
                "text": "화면의 네모 안을 눌러 보세요.", "cell": cell,
                "sources": [{"title": f"화면 밝기 {step}", "url": f"https://example.org/{step}"}],
            })
            QTest.qWait(70)
            self.assertEqual(bubble.author.text(), f"AI  ·  {cell} 칸  ·  웹 참고")
            feed = self.w.feed
            bar = feed.verticalScrollBar()
            self.assertLessEqual(bar.value(), bubble.y())
            self.assertLess(bubble.y(), bar.value() + feed.viewport().height())
            cards = feed.findChildren(SourceCard)
            self.assertEqual(len(cards), step)
            card = cards[-1]
            self.assertEqual(card.code.payload, f"https://example.org/{step}".encode())
            self.assertFalse(card.detail.isVisible())
            feed.ensureWidgetVisible(card.toggle, 0, 0)
            position = bar.value()
            calls = self.backend.calls.copy()
            self.expand_source(card)
            self.assertFalse(self.w.preview.isVisible())
            self.assertIn(f"화면 밝기 {step}", self.labels())
            self.assertGreater(card.image.width(), 460)
            top = card.image.mapTo(self.w, QPoint()).y()
            self.assertGreaterEqual(top, 0)
            self.assertLessEqual(top + card.image.height(), self.w.date.mapTo(self.w, QPoint()).y())
            self.assertEqual(self.w.size(), QSize(720, 1280))
            self.tap("back" if step == 1 else "close-source")
            self.assertEqual(self.w.mode, "assist")
            self.assertEqual(self.backend.calls, calls)
            self.assertEqual(bar.value(), position)
            self.assertTrue(self.w.preview.isVisible())
            self.assertFalse(card.detail.isVisible())
            self.assertIsNone(self.w.source_card)
        self.tap("record")
        self.assertFalse(card.toggle.isEnabled())
        self.tap("record")
        self.backend.changed.emit("error", {"text": "다시 말씀해 주세요."})
        self.assertTrue(card.toggle.isEnabled())
        self.tap("source-qr")
        self.assertIs(self.w.source_card, cards[0])
        self.tap("home")
        self.assertIsNone(self.w.source_card)
        self.assertFalse(self.w.assist_search)
        self.assertEqual(self.backend.calls[-1], ("leave", {}))
        self.tap("chat")
        self.record("다음 질문")
        self.tap("send")
        self.assertNotIn("웹에서", self.w.pending.message.text())
        self.assertFalse(self.w.feed.findChildren(SourceCard))
        self.tap("home")
        for name in ("learn", "일본어", "초급", "호텔 체크인"):
            self.tap(name)
        self.assertNotIn("웹에서", self.w.pending.message.text())
        self.assertFalse(self.w.feed.findChildren(SourceCard))

    def test_assist_history_shows_steps_with_sources(self):
        self.tap("history")
        self.w._detail({
            "mode": "assist", "title": "밝기 조절", "summary": "화면을 밝게 바꿨어요.",
            "messages": [
                {"role": "assistant", "content": "설정을 누르세요.", "cell": "A3",
                 "sources": [{"title": "설정", "url": "https://example.org/settings"}]},
                {"role": "user", "content": "했어요."},
                {"role": "assistant", "content": "화면을 누르세요.", "cell": "C1",
                 "sources": [{"title": "화면", "url": "https://example.org/screen"}]},
            ],
        })
        self.assertIn("AI  ·  A3 칸  ·  웹 참고", self.labels())
        self.assertIn("AI  ·  C1 칸  ·  웹 참고", self.labels())
        first, second = self.w.page.findChildren(SourceCard)
        self.assertFalse(first.started)
        self.expand_source(second)
        self.assertTrue(self.w.feed.isVisible())
        self.assertEqual(second.code.payload, b"https://example.org/screen")
        self.assertIsNone(self.w.source_card)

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
        for name in ("reserve", "assist"):
            self.tap(name)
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

    def test_short_guidance_remains_readable_when_lines_wrap(self):
        self.tap("assist")
        frame = QImage(200, 400, QImage.Format.Format_RGB32)
        frame.fill(Qt.GlobalColor.white)
        self.backend.frame.emit(frame)
        self.record("아까 그거 보려면 어느 거예요?")
        self.tap("send")
        bubble = self.w.pending
        QTest.qWait(80)
        reply = "사진을 고치는 기능은 포토 어시스트입니다. 그 글자를 눌러 보세요."
        self.backend.changed.emit("partial", {"text": reply})
        QTest.qWait(80)
        self.backend.changed.emit("reply", {"text": reply, "cell": "C6"})
        QTest.qWait(80)
        top = bubble.y() - self.w.feed.verticalScrollBar().value()
        self.assertGreaterEqual(top, 0)
        self.assertLessEqual(top + bubble.height(), self.w.feed.viewport().height())

    def test_stream_follows_bottom_pauses_while_reading_and_resumes(self):
        self.tap("chat")
        self.record("긴 답변을 들려주세요.")
        self.tap("send")
        feed = self.w.feed
        bar = feed.verticalScrollBar()

        def stream(lines):
            self.backend.changed.emit("partial", {"text": "긴 문장입니다.\n\n" * lines})
            QTest.qWait(75)

        for n in (26, 42):
            stream(n)
            self.assertGreater(bar.maximum(), 0)
            self.assertEqual(bar.value(), bar.maximum())
        bar.setValue(bar.maximum() - 230)
        reading = bar.value()
        stream(52)
        self.assertEqual(bar.value(), reading)
        bar.setValue(bar.maximum())
        stream(61)
        self.assertEqual(bar.value(), bar.maximum())
        self.backend.changed.emit("partial", {"text": "긴 문장입니다.\n\n" * 70})
        bar.setValue(reading)
        QTest.qWait(70)
        self.assertEqual(bar.value(), reading)
        self.backend.changed.emit("reply", {"text": "긴 문장입니다.\n\n" * 78})
        QTest.qWait(70)
        self.assertEqual(bar.value(), reading)

    def test_stream_preserves_manual_scroll_and_clears_incomplete_reply(self):
        self.tap("assist")
        frame = QImage(200, 400, QImage.Format.Format_RGB32)
        frame.fill(Qt.GlobalColor.white)
        self.backend.frame.emit(frame)
        self.record("사진을 볼래요.")
        self.tap("send")
        self.backend.changed.emit("partial", {"text": "사진을 보는 방법입니다. " * 24})
        bar = self.w.feed.verticalScrollBar()
        # 첫 답변이 실제로 스크롤된 다음 손으로 위로 올리는 동작을 재현해요.
        for _ in range(75):
            if bar.value() > 0 and not self.w.feed.jump.isActive():
                break
            QTest.qWait(20)
        self.assertGreater(bar.value(), 0)
        self.assertEqual(bar.value(), bar.maximum())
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
        self.assertFalse(self.w.wait_timer.isActive())
        self.tap("send")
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
                "practice": "study", "web_required": False,
            }))
            self.assertTrue(self.w.web_reference.isVisible())
            self.assertIsNone(self.w.page.findChild(QAbstractButton, "review"))
            self.tap("back")
            self.assertEqual(self.w.step, "situation")
            self.tap("back")
            self.assertEqual(self.w.step, "level")
            self.tap("home")

    def test_free_talk_skips_situations_even_after_switching_from_study(self):
        for name in ("learn", "일본어", "중", "식당 주문", "back", "back", "back", "conversation", "영어"):
            self.tap(name)
        for level in LESSONS["level"][1]:
            self.assertEqual(self.w.step, "level")
            self.assertFalse(self.w.deep.isChecked())
            self.assertIsNone(self.w.page.findChild(QAbstractButton, "식당 주문"))
            self.tap("deep")
            self.tap(level)
            self.assertEqual(self.w.step, "lesson")
            self.assertIn("프리토킹", self.labels())
            self.assertTrue(self.w.deep.isChecked())
            self.assertEqual(self.backend.calls[-1], ("learn", {
                "language": "영어", "level": level, "practice": "conversation",
                "situation": "", "deep": True, "web_required": False,
            }))
            self.tap("back")
        self.tap("home")

    def test_conversation_review_after_a_spoken_turn_and_retry(self):
        def button(name):
            return self.w.page.findChild(QAbstractButton, name)

        self.backend.changed.emit("settings", {"font": 120})
        for language, theme in (("일본어", "dark"), ("영어", "light")):
            with self.subTest(language=language):
                self.backend.changed.emit("settings", {"theme": theme})
                self.tap("learn")
                self.assertTrue(button("study").isChecked())
                self.tap("conversation")
                self.assertTrue(button("conversation").isChecked())
                self.assertFalse(button("study").isChecked())
                self.tap(language)
                self.tap("back")
                self.assertTrue(button("conversation").isChecked())
                for name in (language, "web-reference", "초급"):
                    self.tap(name)
                self.assertEqual(self.backend.calls[-1], ("learn", {
                    "language": language, "level": "초급", "situation": "",
                    "practice": "conversation", "deep": False, "web_required": True,
                }))
                self.assertIn("프리토킹", self.labels())
                self.assertNotIn("어떤 상황을 연습할까요?", self.labels())
                self.assertIn("웹에서", self.w.pending.message.text())
                self.assertFalse(button("review").isEnabled())
                self.backend.changed.emit("reply", {
                    "text": "Hello!", "sources": [{"url": "https://example.org", "title": "참고 자료"}],
                })
                self.assertIn("AI  ·  웹 참고", self.labels())
                self.assertFalse(button("review").isEnabled())
                self.assertTrue(button("web-reference").isChecked())
                self.tap("source-qr")
                self.assertTrue(self.w.feed.findChild(SourceCard).detail.isVisible())
                self.tap("source-qr")
                self.record("Hello.")
                self.assertFalse(button("review").isVisible())
                self.tap("web-reference")
                self.tap("send")
                self.assertEqual(self.backend.calls[-1], ("send", {
                    "text": "Hello.", "web_required": False, "deep": False,
                }))
                self.assertFalse(button("review").isEnabled())
                self.backend.changed.emit("reply", {"text": "Welcome!"})
                self.tap("review")
                self.assertEqual(self.backend.calls[-1], ("review", {}))
                self.assertIn("한국어 리뷰", self.w.pending.message.text())
                self.assertFalse(button("record").isEnabled())
                self.assertFalse(button("review").isEnabled())
                self.backend.changed.emit("error", {"text": "다시 시도해 주세요."})
                self.assertIn("Welcome!", self.labels())
                self.assertTrue(button("record").isEnabled())
                self.assertIsNone(self.w.pending)
                self.tap("review")
                self.backend.changed.emit("review", {"text": "인사를 잘하셨어요."})
                self.assertIn("한국어 리뷰", self.labels())
                self.assertIn("인사를 잘하셨어요.", self.labels())
                self.assertFalse(self.w.wait_timer.isActive())
                self.assertFalse(self.w.busy)
                for name in ("record", "web-reference", "deep", "send", "review"):
                    self.assertFalse(button(name).isVisible())
                self.assertEqual(self.w.size(), QSize(720, 1280))
                self.assertEqual(button("another-lesson").accessibleName(), "난이도 다시 고르기")
                self.tap("another-lesson")
                self.assertEqual(self.w.step, "level")
                self.assertFalse(button("web-reference").isChecked())
                self.assertEqual(self.backend.calls[-2:], [("leave", {}), ("enter", {"mode": "learn"})])
                self.tap("home")

    def test_conversation_history_keeps_one_review_and_search_sources(self):
        self.tap("history")
        review = "인사를 잘하셨어요."
        self.w._detail({
            "mode": "learn", "title": "호텔에서 인사하기", "summary": review,
            "messages": [
                {"role": "assistant", "content": "Hello!", "sources": [{"url": "https://example.org"}]},
                {"role": "user", "content": "Hello."},
                {"role": "assistant", "review": True, "content": review},
            ],
        })
        labels = self.labels()
        self.assertIn("호텔에서 인사하기", labels)
        self.assertIn("AI  ·  웹 참고", labels)
        self.assertIsNotNone(self.w.feed.findChild(SourceCard))
        self.assertIn("한국어 리뷰", labels)
        self.assertEqual(labels.count(review), 1)

    def test_japanese_readings_follow_the_text_without_changing_speech_or_history(self):
        def readings():
            return [label.text() for label in self.w.feed.findChildren(RubyLabel)]

        self.tap("learn")
        self.assertEqual(self.w.page.findChild(RubyLabel).text(), "日本語")
        for name in ("conversation", "일본어", "하"):
            self.tap(name)
        self.backend.changed.emit("partial", {"text": "何を"})
        self.assertIsInstance(self.w.pending.message, RubyLabel)
        self.assertEqual(self.w.pending.message.text(), "何を")
        self.backend.changed.emit("reply", {"text": "何を話しましょうか。"})
        speech = "公園を散歩しました。"
        self.record(speech)
        self.assertIsInstance(self.w.draft.message, RubyLabel)
        self.tap("send")
        self.assertEqual(self.backend.calls[-1][1]["text"], speech)
        self.backend.changed.emit("reply", {"text": "いいですね。"})
        self.tap("review")
        review = "아침을 덧붙여 보세요.\n今朝、公園を散歩しました。"
        self.backend.changed.emit("review", {"text": review})
        self.assertIn(review, readings())
        self.tap("home")
        self.tap("history")
        for language in ("일본어", None, "영어"):
            message = {"role": "user", "content": speech}
            if language:
                message["language"] = language
            self.w._detail({
                "mode": "learn", "title": "산책 이야기", "summary": review,
                "messages": [message, {"role": "assistant", "review": True, "content": review}],
            })
            self.app.processEvents()
            self.assertEqual(readings(), [] if language == "영어" else [speech, review])
            self.tap("back")
        self.tap("home")
        self.tap("chat")
        self.assertFalse(readings())

    def test_back_during_review_cancels_wait_and_ignores_late_feedback(self):
        for name in ("learn", "conversation", "영어", "하"):
            self.tap(name)
        self.backend.changed.emit("reply", {"text": "What would you like?"})
        self.record("Water, please.")
        self.tap("send")
        self.backend.changed.emit("reply", {"text": "Here you are."})
        self.tap("review")
        self.assertTrue(self.w.wait_timer.isActive())
        self.tap("back")
        self.assertFalse(self.w.wait_timer.isActive())
        self.assertEqual(self.w.step, "level")
        self.backend.changed.emit("review", {"text": "지난 회화의 리뷰"})
        self.assertNotIn("지난 회화의 리뷰", self.labels())
        self.tap("back")
        self.tap("study")
        for name in ("영어", "하", "길 묻기"):
            self.tap(name)
        self.assertEqual(self.backend.calls[-1][1]["practice"], "study")
        self.assertIsNone(self.w.review_button)

    def test_lesson_header_flags_and_stream(self):
        self.backend.changed.emit("settings", {"font": 120, "theme": "dark"})
        for language, badge in (("영어", "🇺🇸"), ("일본어", "🇯🇵")):
            self.tap("learn")
            self.assertIn("English", self.labels())
            self.assertIn("日本語", self.labels())
            self.tap(language)
            self.tap("초급")
            self.tap("호텔 체크인")
            self.assertEqual(isinstance(self.w.pending.message, RubyLabel), language == "일본어")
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
        self.drag_button(button)
        self.assertEqual(self.w.step, "list")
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
        for theme, font in (("light", 100), ("dark", 120)):
            self.backend.changed.emit("settings", {"theme": theme, "font": font})
            self.tap("home")
            self.tap("shutdown")
            for choice, title, action in (("poweroff", "완전히 꺼짐", "shutdown"), ("reboot", "재부팅", "reboot")):
                button = self.w.page.findChild(QAbstractButton, choice)
                self.assertEqual(button.accessibleName(), title)
                bounds = button.geometry()
                self.assertIsNone(self.w.page.findChild(QAbstractButton, "confirm"))
                self.tap(choice)
                confirm = self.w.page.findChild(QAbstractButton, "confirm")
                self.assertFalse(bounds.intersects(confirm.geometry()))
                self.assertEqual(self.w.size(), QSize(720, 1280))
                self.assertTrue(self.w.date.isVisible())
                self.tap("back")
                self.tap(choice)
                self.tap("confirm")
                self.assertEqual(self.backend.calls[-1], (action, {}))
                self.tap("back")
            self.tap("cancel")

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
        self.tap("tts-openai")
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
        self.tap("tts-openai")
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
