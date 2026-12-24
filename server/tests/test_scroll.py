"""Exercise the conversation scroll bar with touch and mouse events."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QEventPoint, QTouchEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QWidget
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
