"""Exercise the conversation scroll bar with touch and mouse events."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QEventPoint, QTouchEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPushButton, QWidget
from tele.ui.widgets import Bubble, Feed, Style, column


class ScrollTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = QWidget()
        self.window.setObjectName("tele")
        self.window.resize(720, 1280)
        self.theme = Style(self.window.size(), 120)
        self.theme.apply(self.window, False)
        self.feed = Feed(self.theme)
        column(self.window, 32).addWidget(self.feed)
        self.bar = self.feed.verticalScrollBar()
        self.window.show()
        self.addCleanup(self.window.close)

    def add_text(self, lines):
        bubble = Bubble(self.theme, "AI", "한 줄\n" * lines)
        self.feed.append(bubble, scroll=False)
        QTest.qWait(30)
        return bubble

    def touch(self, event, state, y):
        local = QPointF(self.bar.width() / 2, y)
        point = QEventPoint(1, state, local, self.bar.mapToGlobal(local))
        self.app.sendEvent(self.bar, QTouchEvent(event, None, Qt.KeyboardModifier.NoModifier, [point]))

    def finger(self, state, position):
        viewport = self.feed.viewport()
        kind = {QEventPoint.State.Pressed: QEvent.Type.TouchBegin,
                QEventPoint.State.Updated: QEvent.Type.TouchUpdate,
                QEventPoint.State.Released: QEvent.Type.TouchEnd}[state]
        pos = QPointF(position)
        point = QEventPoint(3, state, pos, viewport.mapToGlobal(pos))
        self.app.sendEvent(viewport, QTouchEvent(kind, None, Qt.KeyboardModifier.NoModifier, [point]))

    def test_mouse_drag_both_directions_on_message_and_markdown(self):
        for own in (True, False):
            bubble = Bubble(self.theme, "나" if own else "AI", "**본문**\n\n" * 60, own, markdown=not own)
            self.feed.append(bubble, scroll=False)
            QTest.qWait(40)
            label = bubble.message
            for delta, expected in ((-240, 240), (125, 115)):
                start = label.mapFrom(self.feed.viewport(), QPoint(140, 520))
                QTest.mousePress(label, Qt.MouseButton.LeftButton, pos=start)
                QTest.mouseMove(label, start + QPoint(0, delta))
                self.assertEqual(self.bar.value(), expected)
                end = label.mapFrom(self.feed.viewport(), QPoint(140, 520 + delta))
                QTest.mouseRelease(label, Qt.MouseButton.LeftButton, pos=end)
                self.assertEqual(self.bar.value(), expected)
            self.bar.setValue(0)
            self.feed.discard(bubble)

    def test_finger_drag_interrupts_streaming_and_handles_cancel(self):
        self.add_text(100)
        reply = Bubble(self.theme, "AI", "…")
        self.feed.append(reply)
        self.bar.setValue(370)
        self.finger(QEventPoint.State.Pressed, QPoint(40, 400))
        self.finger(QEventPoint.State.Updated, QPoint(40, 560))
        self.assertEqual(self.bar.value(), 210)
        self.assertFalse(self.feed.jump.isActive())
        self.finger(QEventPoint.State.Updated, QPoint(40, 200))
        self.assertEqual(self.bar.value(), 570)
        self.app.sendEvent(self.feed.viewport(), QTouchEvent(QEvent.Type.TouchCancel))
        self.finger(QEventPoint.State.Released, QPoint(40, 80))
        reply.message.setText("새 답변\n" * 40)
        self.feed.follow(reply)
        QTest.qWait(40)
        self.assertEqual(self.bar.value(), 570)

    def test_button_taps_work_but_drags_do_not_click(self):
        button = QPushButton("지도 보기")
        button.setFixedHeight(150)
        clicks = []
        button.clicked.connect(lambda: clicks.append(True))
        self.feed.append(button, scroll=False)
        self.add_text(80)
        center = button.rect().center()
        pos = button.mapTo(self.feed.viewport(), center)
        self.finger(QEventPoint.State.Pressed, pos)
        self.finger(QEventPoint.State.Released, pos + QPoint(0, 2))
        self.assertEqual(len(clicks), 1)
        self.finger(QEventPoint.State.Pressed, pos)
        self.finger(QEventPoint.State.Updated, pos - QPoint(0, 40))
        self.finger(QEventPoint.State.Released, pos - QPoint(0, 40))
        self.assertEqual(self.bar.value(), 40)
        self.assertEqual(len(clicks), 1)
        self.bar.setValue(0)
        QTest.mousePress(button, Qt.MouseButton.LeftButton, pos=center)
        QTest.mouseMove(button, center - QPoint(0, 35))
        QTest.mouseRelease(button, Qt.MouseButton.LeftButton, pos=center)
        self.assertEqual(self.bar.value(), 35)
        self.assertFalse(button.isDown())
        self.assertEqual(len(clicks), 1)
        QTest.mouseClick(button, Qt.MouseButton.LeftButton, pos=center)
        self.assertEqual(len(clicks), 2)

    def test_finger_can_resume_stream_by_returning_to_bottom(self):
        bubble = self.add_text(80)
        bar = self.bar
        bar.setValue(bar.maximum())
        for dy, lines in ((160, 90), (-9000, 110)):
            self.finger(QEventPoint.State.Pressed, QPoint(80, 480))
            end = QPoint(80, 480 + dy)
            self.finger(QEventPoint.State.Updated, end)
            self.finger(QEventPoint.State.Released, end)
            position = bar.value()
            self.feed.follow(bubble)
            bubble.message.setText("답변이 이어져요.\n" * lines)
            QTest.qWait(60)
            self.assertGreater(bar.maximum(), position)
            self.assertEqual(bar.value(), position if dy > 0 else bar.maximum())

    def test_overflow_shows_a_touch_lane_only_as_needed(self):
        self.add_text(2)
        self.assertFalse(self.bar.isVisible())
        width = self.feed.viewport().width()
        large = self.add_text(150)
        self.assertTrue(self.bar.isVisible())
        self.assertGreaterEqual(self.bar.width(), 44)
        self.assertEqual(self.feed.viewport().width() + self.bar.width(), width)
        self.assertFalse(self.feed.horizontalScrollBar().isVisible())
        self.feed.discard(large)
        QTest.qWait(40)
        self.assertFalse(self.bar.isVisible())
        self.assertEqual(self.feed.viewport().width(), width)

    def test_touch_hold_highlights_without_reflow_then_scrubs_entire_range(self):
        bubble = self.add_text(240)
        size = bubble.size()
        bar = self.bar
        self.touch(QEvent.Type.TouchBegin, QEventPoint.State.Pressed, bar.height() // 2)
        self.assertTrue(bar.isSliderDown())
        self.assertFalse(bar.expanded)
        QTest.qWait(bar.hold.interval() + 100)
        self.assertTrue(bar.expanded)
        self.assertAlmostEqual(bar.value() / bar.maximum(), 0.5, delta=0.01)
        for dark in (False, True):
            self.theme.apply(self.window, dark)
            self.app.processEvents()
            image = bar.grab().toImage()
            self.assertEqual(image.pixelColor(10, bar.height() // 2).name(), self.theme.colors["blue"])
            self.assertEqual(bubble.size(), size)
        for y, value in ((bar.height() - 1, bar.maximum()), (0, bar.minimum())):
            self.touch(QEvent.Type.TouchUpdate, QEventPoint.State.Updated, y)
            self.assertEqual(bar.value(), value)
        self.touch(QEvent.Type.TouchEnd, QEventPoint.State.Released, 0)
        self.assertFalse(bar.isSliderDown() or bar.expanded or bar.hold.isActive())

    def test_hold_on_thumb_does_not_move_reader_during_streaming(self):
        self.add_text(160)
        reply = Bubble(self.theme, "AI", "…")
        self.feed.append(reply)
        bar = self.bar
        point = QPoint(bar.width() // 2, 12)
        QTest.mousePress(bar, Qt.MouseButton.LeftButton, pos=point)
        self.assertFalse(self.feed.jump.isActive())
        QTest.qWait(bar.hold.interval() + 100)
        self.assertTrue(bar.expanded)
        self.assertEqual(bar.value(), 0)
        point.setY(bar.height() // 3)
        QTest.mouseMove(bar, point)
        QTest.mouseRelease(bar, Qt.MouseButton.LeftButton, pos=point)
        self.assertFalse(bar.expanded)
        reading = bar.value()
        self.assertGreater(reading, 0)
        self.assertLess(reading, bar.maximum() // 2)
        reply.message.setText("다음 줄\n" * 40)
        self.feed.follow(reply)
        QTest.qWait(50)
        self.assertEqual(bar.value(), reading)

    def test_cancel_and_page_hide_reset_press(self):
        self.add_text(100)
        bar = self.bar
        self.touch(QEvent.Type.TouchBegin, QEventPoint.State.Pressed, 12)
        self.app.sendEvent(bar, QTouchEvent(QEvent.Type.TouchCancel))
        self.assertFalse(bar.hold.isActive() or bar.isSliderDown())
        QTest.mouseClick(bar, Qt.MouseButton.LeftButton, pos=bar.rect().center())
        self.assertAlmostEqual(bar.value() / bar.maximum(), 0.5, delta=0.01)
        QTest.mousePress(bar, Qt.MouseButton.LeftButton, pos=bar.rect().center())
        self.assertTrue(bar.hold.isActive())
        self.window.hide()
        self.assertFalse(bar.hold.isActive() or bar.isSliderDown())
