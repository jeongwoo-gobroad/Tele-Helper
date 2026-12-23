"""Touch input, mode persistence and USB status without opening physical devices."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
from tele.controller import Controller
from tele.services import ServiceError, Services
from tele.services.usb_audio import Headset, UsbAudio
from tele.store import Store
from tele.ui import Window


class DeviceModeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.folder = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(self.folder) / "mode.db"
        self.env = {"TELE_MOCK_CAMERA": "1", "TELE_MOCK_AUDIO": "1"}
        self.enterContext(patch.object(Services, "preload_local"))
        self.enterContext(patch.object(UsbAudio, "refresh"))

    def start(self):
        controller = Controller(self.path, Services(self.env))
        window = Window(controller, QSize(720, 1280))
        window.show()
        window._enter("settings")
        self.app.processEvents()

        def close():
            window.close()
            controller.usb_timer.stop()
            controller.work.shutdown()
            controller.audio.shutdown()
            window.deleteLater()
            controller.deleteLater()
            self.app.processEvents()

        self.addCleanup(close)
        return controller, window

    def tap(self, window):
        button = window.debug_box
        self.assertTrue(button.isVisible() and button.isEnabled())
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.app.processEvents()

    def test_hot_switch_and_restart_leave_ssh_configuration_untouched(self):
        self.env["TELE_SITE"] = "https://example.org"
        self.env["TELE_DEVICE_TOKEN"] = "fixture"
        ctrl, window = self.start()
        self.assertTrue(window.debug_box.isChecked())
        self.tap(window)
        self.assertFalse(ctrl.mock_camera or ctrl.services.mock or window.debug_box.isChecked())
        self.assertIsInstance(ctrl.usb, UsbAudio)
        self.assertTrue(ctrl.usb_timer.isActive())
        with self.assertRaises(ServiceError):
            ctrl.services.start_recording()
        self.assertIn("실제 입출력", window.status.text())
        self.assertEqual(self.env["TELE_MOCK_AUDIO"], "1")
        ctrl.action("settings", {"font": 120})
        self.assertIs(Store(self.path).preferences()["debugging"], False)
        restarted, other = self.start()
        self.assertFalse(restarted.mock or other.debug_box.isChecked())
        self.tap(other)
        self.assertTrue(restarted.mock_camera and restarted.services.mock)
        self.assertIsNone(restarted.usb)
        self.assertFalse(restarted.usb_timer.isActive())
        self.assertEqual(restarted.services.env["TELE_DEVICE_TOKEN"], "fixture")
        self.assertEqual(restarted.services.env["TELE_SITE"], self.env["TELE_SITE"])
        with self.assertRaisesRegex(ServiceError, "예약 메일"):
            restarted.services.reserve("연습", "오후")
        self.assertIs(Store(self.path).preferences()["debugging"], True)

    def test_status_changes_at_large_text_and_back(self):
        Store(self.path).update({"debugging": False, "font": 120})
        ctrl, window = self.start()
        for ports in (Headset(), Headset(101), Headset(sink=102), Headset(101, 102)):
            ctrl.usb.status = ports.status
            ctrl.changed.emit("usb", {})
            self.app.processEvents()
            self.assertIn(ports.status, window.status.text())
            self.assertLessEqual(window.height(), 1280)
            self.assertLessEqual(window.width(), 720)
            self.assertLessEqual(window.status.heightForWidth(window.status.width()), window.status.height())
        window._back()
        ctrl.changed.emit("usb", {})
        self.assertEqual(window.mode, "home")

    def test_offline_mode_keeps_device_simulation(self):
        self.env["TELE_OFFLINE"] = "1"
        Store(self.path).update({"debugging": False})
        ctrl, window = self.start()
        self.assertFalse(window.debug_box.isEnabled())
        self.assertTrue(window.debug_box.isChecked())
        ctrl.action("settings", {"debugging": False})
        self.assertTrue(ctrl.mock_camera and ctrl.services.mock)

    def test_other_pages_cannot_change_io(self):
        ctrl, window = self.start()
        window._enter("chat")
        ctrl.action("settings", {"debugging": False})
        self.assertTrue(ctrl.mock_camera and ctrl.services.mock)
        self.assertIsNone(Store(self.path).preferences()["debugging"])
