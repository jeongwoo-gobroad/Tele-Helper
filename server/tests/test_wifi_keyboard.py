import os
import string
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QFontDatabase
from PyQt6.QtTest import QSignalSpy, QTest
from PyQt6.QtWidgets import QAbstractButton, QApplication, QLabel, QLineEdit, QWidget
from tele.ui.widgets import Style, column
from tele.ui.wifi_keyboard import WifiKeyboard


class WifiKeyboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if os.name == "nt":
            for weight in ("Regular", "Bold"):
                path = Path(os.environ["WINDIR"]) / "Fonts" / f"NotoSansKR-{weight}.ttf"
                if path.exists():
                    QFontDatabase.addApplicationFont(str(path))

    def keyboard(self, font=100, dark=False):
        self.page = QWidget()
        self.addCleanup(self.page.close)
        self.page.setObjectName("tele")
        theme = Style(QSize(720, 1280), font)
        theme.apply(self.page, dark)
        self.kb = WifiKeyboard(theme)
        column(self.page, pad=32).addWidget(self.kb)
        self.page.resize(720, 600)
        self.page.show()
        self.app.processEvents()

    def tap(self, name):
        button = self.kb.findChild(QAbstractButton, "wifi-" + name)
        self.assertTrue(button and button.isVisible() and button.isEnabled(), name)
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.app.processEvents()

    def enter(self, text):
        for char in text:
            self.tap("space" if char == " " else f"key-{ord(char)}")

    def test_printable_ascii_with_shift_numbers_and_symbols(self):
        self.keyboard()
        plain = string.ascii_lowercase + string.digits + " "
        self.enter(plain)
        self.tap("shift")
        self.enter(string.ascii_uppercase)
        self.assertEqual(self.kb.password(), plain + string.ascii_uppercase)
        self.tap("clear")
        self.tap("symbols")
        self.enter(string.punctuation)
        self.tap("symbols")
        self.enter("a")
        self.assertEqual(self.kb.password(), string.punctuation + "a")

    def test_keep_spaces_and_support_raw_psk_length(self):
        self.keyboard()
        lengths = QSignalSpy(self.kb.changed)
        self.enter(" b ")
        self.assertEqual(self.kb.password(), " b ")
        self.tap("delete")
        self.assertEqual(list(lengths), [[1], [2], [3], [2]])
        self.tap("clear")
        self.enter("abcdef09" * 8 + "1")
        self.assertEqual(self.kb.password(), "abcdef09" * 8)
        self.assertEqual(list(lengths)[4:], [[i] for i in range(65)])

    def test_reveal_timeout_and_navigation_wipe(self):
        self.keyboard()
        self.assertIsNone(self.kb.findChild(QLineEdit))
        self.enter("example")
        self.assertFalse(self.kb.field.visible_text)
        self.tap("reveal")
        self.assertTrue(self.kb.field.visible_text)
        self.assertTrue(self.kb.mask_timer.isActive())
        self.assertEqual(self.kb.mask_timer.interval(), 10_000)
        self.assertFalse(any("example" in label.text() for label in self.page.findChildren(QLabel)))
        self.kb.mask_timer.timeout.emit()
        self.assertFalse(self.kb.field.visible_text)
        self.assertEqual(self.kb.password(), "example")
        self.tap("reveal")
        self.tap("symbols")
        self.page.hide()
        self.assertEqual(self.kb.password(), "")
        self.assertFalse(self.kb.field.visible_text)
        self.assertFalse(self.kb.mask_timer.isActive())
        self.page.show()
        self.app.processEvents()
        self.enter("z")
        self.tap("reveal")
        self.tap("delete")
        self.assertFalse(self.kb.field.visible_text)

    def test_touch_target_sizes_and_labels(self):
        for dark in (True, False):
            for font in (90, 100, 120):
                self.keyboard(font, dark)
                self.enter("aa")
                for control in ("reveal", "shift", "symbols"):
                    self.tap(control)
                    self.assertEqual(self.page.width(), 720)
                    self.assertLessEqual(self.kb.height(), 536)
                    for button in self.kb.findChildren(QAbstractButton):
                        if button.isVisible():
                            width = button.fontMetrics().horizontalAdvance(button.accessibleName())
                            self.assertGreaterEqual(button.width(), max(48, width + 4), button.objectName())
                            self.assertGreaterEqual(button.height(), 64)
