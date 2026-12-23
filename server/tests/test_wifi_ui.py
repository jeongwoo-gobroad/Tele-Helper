"""Exercise the touch UI and real network worker against a simulated radio."""

import os
import time
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6 import sip
from PyQt6.QtCore import QObject, QSize, Qt, QThreadPool, pyqtSignal
from PyQt6.QtGui import QFontDatabase
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QAbstractButton, QApplication, QLabel
from tele.ui import Window
from tele.ui.wifi import WifiBadge
from tele.wifi import Network, Status, WifiError
from tele.wifi_monitor import WifiMonitor
from tele.wifi_saved import SavedWifi, WifiStore


class Backend(QObject):
    changed = pyqtSignal(str, dict)
    frame = pyqtSignal(object)
    mock = True

    def __init__(self, font):
        super().__init__()
        self.preferences = {"font": font, "theme": "dark" if font == 120 else "light"}
        self.calls = []

    def action(self, name, data):
        self.calls.append((name, data))


class Radio:
    def __init__(self):
        self.rows = [Network("가정용", 87, "wpa2", active=True, saved=True)]
        self.current = Status("connected", "가정용", 87)
        self.joins = []
        self.scanning = Event()
        self.resume = Event()
        self.resume.set()
        self.failure = False

    def status(self):
        return self.current

    def enable(self):
        self.current = Status("disconnected")
        return self.current

    def scan(self):
        self.scanning.set()
        if not self.resume.wait(5):
            raise WifiError("검색 시간 초과")
        return self.rows.copy()

    def connect(self, network, password):
        self.joins.append((network.ssid, bool(password)))
        if self.failure:
            raise WifiError("연결하지 못했어요.")
        self.current = Status("connected", network.ssid, network.strength)
        self.rows = [replace(n, active=n == network, saved=n.saved or n == network) for n in self.rows]
        return self.current


class WifiUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if os.name == "nt":
            for weight in ("Regular", "Bold"):
                path = Path(os.environ["WINDIR"]) / "Fonts" / f"NotoSansKR-{weight}.ttf"
                if path.exists():
                    QFontDatabase.addApplicationFont(str(path))

    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.store = WifiStore(folder / "state", folder / "config")
        self.radio = Radio()

    def test_late_status_after_app_restart(self):
        with patch.object(QThreadPool, "start") as submit:
            monitor = WifiMonitor(SavedWifi(self.radio, self.store))
            worker = submit.call_args.args[0]
        sip.delete(monitor)
        worker()

    def start(self, font=100):
        self.monitor = WifiMonitor(SavedWifi(self.radio, self.store))
        self.monitor.timer.stop()
        self.backend = Backend(font)
        self.window = Window(self.backend, QSize(720, 1280), wifi=self.monitor)
        self.addCleanup(self.stop)
        self.window.show()
        self.app.processEvents()

    def stop(self):
        self.radio.resume.set()
        self.window.close()
        self.monitor.pool.waitForDone(5000)
        self.window.deleteLater()
        self.monitor.deleteLater()
        QTest.qWait(1)

    def idle(self):
        return not self.monitor.busy and not self.monitor.pool.activeThreadCount()

    def wait(self, ready=None):
        ready = ready or self.idle
        deadline = time.monotonic() + 5
        # 작업이 먼저 끝났더라도 새 패널을 배치하는 Qt 이벤트를 처리해요.
        QTest.qWait(5)
        while not ready():
            QTest.qWait(5)
            self.assertLess(time.monotonic(), deadline, self.monitor.busy)
        self.app.processEvents()
        self.assertEqual(self.window.size(), QSize(720, 1280))
        self.assertTrue(self.window.date.isVisible())

    def button(self, name):
        # 이전 화면은 deleteLater를 기다리는 동안에도 검색될 수 있어요.
        return next((b for b in self.window.page.findChildren(QAbstractButton, name) if b.isVisible()), None)

    def tap(self, name):
        button = self.button(name)
        self.assertTrue(button and button.isEnabled(), name)
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.app.processEvents()

    def settings(self):
        self.tap("settings")
        self.tap("wifi")
        self.wait()

    def type_keys(self, text):
        for char in text:
            self.tap(f"wifi-key-{ord(char)}")

    def labels(self):
        return [l.text() for l in self.window.page.findChildren(QLabel) if l.isVisible()]

    def test_protected_connection_validation_and_forget(self):
        target = Network("W" * 32, 24, "wpa2")
        self.radio.rows.append(target)
        self.start(120)
        self.settings()
        self.tap("wifi-network-0")
        self.assertFalse(self.button("wifi-join").isEnabled())
        keyboard = self.window.wifi_pane.keyboard
        position = keyboard.geometry()
        self.type_keys("abc")
        self.tap("wifi-join")
        self.wait()
        self.assertIn("8자", self.window.wifi_pane.error.text())
        self.assertEqual(keyboard.geometry(), position)
        self.tap("wifi-clear")
        self.assertFalse(self.window.wifi_pane.error.text())
        self.assertEqual(keyboard.geometry(), position)
        self.assertFalse(self.radio.joins)
        self.assertIsNone(self.store.load())
        self.type_keys("abcdef12")
        self.tap("wifi-join")
        self.wait()
        self.assertEqual(self.radio.joins, [(target.ssid, True)])
        self.assertTrue(self.store.load().matches(target))
        self.assertFalse(self.monitor.preferred.password)
        self.assertNotIn("abcdef12", repr(self.backend.calls) + repr(self.labels()))
        self.assertIn("약함", self.labels())
        self.tap("wifi-forget")
        self.tap("wifi-cancel")
        self.wait()
        self.assertTrue(self.store.load().matches(target))
        self.tap("wifi-forget")
        self.tap("wifi-remove")
        self.wait()
        self.assertIsNone(self.store.load())
        self.assertEqual(self.monitor.current.ssid, target.ssid)
        self.assertIsNone(self.button("wifi-forget"))
        self.assertIsNotNone(self.button("wifi-remember"))

    def test_saved_profile_retype_reject_and_retry(self):
        self.radio.rows.append(Network("기존", 60, "wpa3", saved=True))
        self.start()
        self.settings()
        self.tap("wifi-remember")
        self.assertIsNone(self.window.wifi_pane.keyboard)
        self.tap("wifi-join")
        self.wait()
        self.assertFalse(self.store.load().password)
        self.radio.failure = True
        self.tap("wifi-network-0")
        self.tap("wifi-retype")
        self.type_keys("abcdef12")
        self.tap("wifi-join")
        self.wait()
        self.assertIn("연결하지 못했어요.", self.labels())
        self.assertEqual(self.store.load().ssid, "가정용")
        self.radio.failure = False
        self.tap("wifi-network-0")
        self.tap("wifi-join")
        self.wait()
        self.assertEqual(self.radio.joins[-2:], [("기존", True), ("기존", False)])
        self.assertEqual(self.store.load().ssid, "기존")
        self.assertFalse(self.store.load().password)

    def test_open_confirmation_does_not_replace_preference(self):
        self.store.save(self.radio.rows[0], "")
        self.radio.rows.extend([Network("공개", 76, "open"), Network("기관", 46, "unsupported")])
        self.start()
        self.settings()
        self.assertFalse(self.button("wifi-network-1").isEnabled())
        self.tap("wifi-network-0")
        self.assertIsNone(self.window.wifi_pane.keyboard)
        self.assertTrue(any("비밀번호가 없는" in text for text in self.labels()))
        self.tap("back")
        self.wait()
        self.assertFalse(self.radio.joins)
        self.tap("wifi-network-0")
        self.tap("wifi-join")
        self.wait()
        self.assertEqual(self.radio.joins, [("공개", False)])
        self.assertEqual(self.store.load().ssid, "가정용")
        self.assertIsNone(self.button("wifi-remember"))

    def test_disabled_enable_back_and_home_clear_input(self):
        self.radio.current = Status("disabled")
        self.radio.rows = [Network("입력 확인", 42, "wpa2")]
        self.start(90)
        self.settings()
        self.assertIn("꺼짐", self.labels())
        self.tap("wifi-on")
        self.wait()
        for action in ("back", "home"):
            self.tap("wifi-network-0")
            self.type_keys("example")
            keyboard = self.window.wifi_pane.keyboard
            self.tap("wifi-reveal")
            self.tap(action)
            self.assertFalse(keyboard.password())
            self.wait()
        self.assertEqual(self.window.mode, "home")
        self.assertFalse(self.radio.joins)
        self.assertIsNone(self.store.load())

    def test_startup_while_opening_settings_and_late_scan_after_home(self):
        target = Network("두 번째", 52, "wpa2")
        self.store.save(target, "abcdef12")
        self.radio.rows.append(target)
        self.radio.resume.clear()
        self.start(120)
        self.wait(self.radio.scanning.is_set)
        self.tap("settings")
        self.tap("wifi")
        self.assertEqual(self.monitor.busy, "startup")
        self.radio.resume.set()
        self.wait()
        self.assertEqual(self.radio.joins, [(target.ssid, True)])
        self.assertIsNotNone(self.button("wifi-forget"))
        self.radio.scanning.clear()
        self.radio.resume.clear()
        self.tap("wifi-refresh")
        self.wait(self.radio.scanning.is_set)
        self.tap("home")
        self.radio.resume.set()
        self.wait()
        self.assertEqual(self.window.mode, "home")
        self.assertIsNone(self.window.wifi_pane)
        self.assertIsNone(self.button("wifi-forget"))
        badge = self.window.page.findChild(WifiBadge)
        self.assertIn("보통", badge.accessibleName())
        self.assertNotIn(target.ssid, self.labels())
