"""Headset discovery at startup and the parent-facing volume control."""

import os
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QPoint, QSize, Qt
from PyQt6.QtGui import QFontDatabase
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QAbstractButton, QApplication, QLabel, QSlider
from tele.controller import Controller
from tele.services import Services
from tele.services.usb_audio import Headset, UsbAudio
from tele.store import Store
from tele.ui import Window


class VolumeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if os.name == "nt":
            for weight in ("Regular", "Bold"):
                path = Path(os.environ["WINDIR"]) / "Fonts" / f"NotoSansKR-{weight}.ttf"
                if path.exists():
                    QFontDatabase.addApplicationFont(str(path))

    def setUp(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "volume.db"
        self.store = Store(path)
        self.store.update({"debugging": False, "font": 120, "volume": 30, "gain": 75, "ai_volume": 80})
        self.enterContext(patch.object(Services, "preload_local"))
        self.refresh = self.enterContext(patch.object(UsbAudio, "refresh", autospec=True))
        self.ctrl = Controller(path, Services({"TELE_AUDIO_DEVICE": "usb"}))
        self.ctrl.usb_timer.stop()
        self.ctrl.usb_job.result(timeout=3)
        self.addCleanup(self.ctrl.work.shutdown)
        self.addCleanup(self.ctrl.audio.shutdown)
        self.addCleanup(self.ctrl.usb_timer.stop)

    def show(self):
        self.window = Window(self.ctrl, QSize(720, 1280))
        self.addCleanup(self.window.deleteLater)
        self.addCleanup(self.window.close)
        self.window.show()
        self.app.processEvents()

    def tap(self, name):
        button = self.window.page.findChild(QAbstractButton, name)
        self.assertTrue(button and button.isVisible() and button.isEnabled(), name)
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.app.processEvents()

    def open_slider(self):
        self.tap("audio-volume")
        panel = self.window.volume_panel
        self.assertTrue(panel.isVisible())
        self.assertTrue(self.window.content.rect().contains(panel.geometry()))
        self.assertEqual(self.window.size(), QSize(720, 1280))
        slider = panel.findChild(QSlider, "volume-slider")
        self.assertTrue(slider.isVisible() and slider.isEnabled())
        self.assertEqual(slider.orientation(), Qt.Orientation.Horizontal)
        self.assertEqual((slider.minimum(), slider.maximum()), (0, 100))
        return slider

    def test_usb_discovery_finishes_while_home_is_being_drawn(self):
        first_page = Window._home
        release = Event()

        def discover(usb, _prefs):
            self.assertTrue(release.wait(3))
            usb.current = Headset(11, 12)
            usb.status = usb.current.status

        def draw(window):
            first_page(window)
            badge = window.page.findChild(QLabel, "audio-status")
            self.assertEqual(badge.property("art"), "headset-off")
            # 첫 그림과 창 초기화 완료 사이에 USB 검색 신호가 도착하게 해요.
            release.set()
            self.ctrl.usb_job.result(timeout=3)

        self.refresh.side_effect = discover
        self.ctrl._poll_usb()
        with patch.object(Window, "_home", draw):
            self.show()
        button = self.window.page.findChild(QAbstractButton, "audio-volume")
        self.assertTrue(button.isVisible())
        self.assertEqual(button.findChild(QLabel, "audio-status").property("art"), "headset")
        self.assertEqual(self.open_slider().value(), 30)

    def test_tap_drag_and_close_save_only_master_volume(self):
        self.ctrl.usb.current = Headset(11, 12)
        self.show()
        slider = self.open_slider()
        middle = slider.rect().center()
        with patch.object(self.ctrl, "action", wraps=self.ctrl.action) as action:
            QTest.mouseClick(slider, Qt.MouseButton.LeftButton, pos=middle)
            self.assertAlmostEqual(slider.value(), 50, delta=1)
            self.assertEqual(self.store.preferences()["volume"], slider.value())
            QTest.mousePress(slider, Qt.MouseButton.LeftButton, pos=middle)
            end = QPoint(3 * slider.width() // 4, middle.y())
            QTest.mouseMove(slider, end)
            QTest.mouseRelease(slider, Qt.MouseButton.LeftButton, pos=end)
            level = slider.value()
            self.assertAlmostEqual(level, 75, delta=5)
            self.tap("volume-done")
            action.assert_called_with("settings", {"volume": level})
        self.assertIsNone(self.window.volume_panel)
        prefs = self.store.preferences()
        self.assertEqual((prefs["volume"], prefs["ai_volume"], prefs["gain"]), (level, 80, 75))
        self.assertEqual(self.open_slider().value(), level)

    def test_unplug_keeps_slider_usable_and_updates_connection_note(self):
        self.show()
        slider = self.open_slider()
        panel = self.window.volume_panel
        missing = panel.note.text()
        for ports, level in ((Headset(11, 12), 0), (Headset(11), 100), (Headset(), 0)):
            self.ctrl.usb.current = ports
            self.ctrl.usb.status = ports.status
            self.ctrl.changed.emit("usb", {})
            self.app.processEvents()
            self.assertEqual(panel.note.text() != missing, ports.connected)
            self.assertLessEqual(panel.note.heightForWidth(panel.note.width()), panel.note.height())
            self.assertIs(self.window.volume_panel, panel)
            self.assertTrue(slider.isEnabled())
            pos = QPoint(slider.width() - 1 if level else 1, slider.height() // 2)
            QTest.mouseClick(slider, Qt.MouseButton.LeftButton, pos=pos)
            self.assertEqual(panel.percent.text(), f"{level}%")
            self.assertEqual(self.store.preferences()["volume"], level)

    def test_back_keeps_chat_home_rebuilds_and_debugging_hides_control(self):
        self.show()
        self.assertFalse(self.ctrl.audio_connected)
        self.tap("chat")
        page = self.window.page
        self.open_slider()
        self.tap("back")
        self.assertIsNone(self.window.volume_panel)
        self.assertIs(self.window.page, page)
        self.assertEqual(self.ctrl.mode, "chat")
        self.open_slider()
        self.tap("home")
        self.assertIsNone(self.window.volume_panel)
        self.assertIsNot(self.window.page, page)
        self.assertEqual(self.window.mode, "home")
        self.open_slider()
        self.tap("volume-done")
        self.tap("settings")
        self.tap("debugging")
        self.assertTrue(self.ctrl.mock)
        self.assertIsNone(self.window.page.findChild(QAbstractButton, "audio-volume"))
        self.tap("home")
        self.assertIsNone(self.window.page.findChild(QAbstractButton, "audio-volume"))

    def test_in_flight_usb_check_applies_latest_volume_without_waiting_for_timer(self):
        release = Event()
        self.addCleanup(release.set)
        updated = Event()
        levels = []

        def refresh(_usb, prefs):
            levels.append(prefs["volume"])
            if len(levels) == 1:
                self.assertTrue(release.wait(3))
            else:
                updated.set()

        self.refresh.side_effect = refresh
        self.ctrl._poll_usb()
        self.ctrl.action("settings", {"volume": 47})
        self.ctrl.action("settings", {"volume": 62})
        release.set()
        for _ in range(100):
            if updated.is_set():
                break
            QTest.qWait(10)
        self.ctrl.usb_job.result(timeout=3)
        self.assertEqual(levels, [30, 62])
