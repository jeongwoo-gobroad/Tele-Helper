"""Touch input, mode persistence and USB status without opening physical devices."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QFontDatabase
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel
from tele.controller import Controller
from tele.services import ServiceError, Services
from tele.services.usb_audio import Headset, UsbAudio
from tele.store import Store
from tele.ui import Window
from tele.ui.widgets import COLORS, GREEN, RED
from tele.ui.wifi import WifiBadge
from tele.wifi import Status


class DeviceModeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if os.name == "nt":
            for weight in ("Regular", "Bold"):
                path = Path(os.environ["WINDIR"]) / "Fonts" / f"NotoSansKR-{weight}.ttf"
                if path.exists():
                    QFontDatabase.addApplicationFont(str(path))

    def setUp(self):
        self.folder = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(self.folder) / "mode.db"
        self.env = {"TELE_MOCK_CAMERA": "1", "TELE_MOCK_AUDIO": "1"}
        self.enterContext(patch.object(Services, "preload_local"))
        self.refresh = self.enterContext(patch.object(UsbAudio, "refresh"))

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

    def set_ports(self, ctrl, ports):
        ctrl.usb.current = ports
        ctrl.usb.status = ports.status
        ctrl.changed.emit("usb", {})
        self.app.processEvents()

    def assert_debug_badge(self, window):
        labels = [label.text() for label in window.page.findChildren(QLabel) if label.isVisible()]
        self.assertEqual(labels.count("장치 모의 입력"), 1)
        badge = window.page.findChild(QLabel, "audio-status")
        self.assertFalse(badge and badge.isVisible())

    def assert_audio_badge(self, window, connected):
        badge = window.page.findChild(QLabel, "audio-status")
        wifi = window.page.findChild(WifiBadge)
        self.assertTrue(badge and badge.isVisible())
        self.assertTrue(wifi and wifi.isVisible())
        self.assertEqual(badge.accessibleName(), "음성 장치 연결" if connected else "음성 장치 미연결")
        self.assertEqual(badge.property("art"), "headset" if connected else "headset-off")
        ink = GREEN if connected else RED
        self.assertEqual(badge.property("tint"), ink)
        color = COLORS[ink][int(window.theme.dark)]
        image = badge.pixmap().toImage()
        self.assertTrue(any(image.pixelColor(x, y).name() == color
                            for y in range(image.height()) for x in range(image.width())), color)
        labels = [label.text() for label in window.page.findChildren(QLabel) if label.isVisible()]
        for text in ("장치 모의 입력", "음성 장치 연결", "음성 장치 미연결"):
            self.assertNotIn(text, labels)
        self.assertEqual(window.size(), QSize(720, 1280))
        audio_rect = badge.rect().translated(badge.mapTo(window, badge.rect().topLeft()))
        wifi_rect = wifi.rect().translated(wifi.mapTo(window, wifi.rect().topLeft()))
        self.assertTrue(window.rect().contains(audio_rect) and window.rect().contains(wifi_rect))
        self.assertFalse(audio_rect.intersects(wifi_rect))
        self.assertLessEqual(audio_rect.top(), wifi_rect.center().y())
        self.assertGreaterEqual(audio_rect.bottom(), wifi_rect.center().y())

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
            self.set_ports(ctrl, ports)
            self.assert_audio_badge(window, bool(ports.source and ports.sink))
            self.assertIn(ports.status, window.status.text())
            self.assertLessEqual(window.status.heightForWidth(window.status.width()), window.status.height())
        window._back()
        self.set_ports(ctrl, Headset())
        self.assertEqual(window.mode, "home")
        self.assert_audio_badge(window, False)

    def test_live_badge_on_home_chat_and_settings_subpages(self):
        Store(self.path).update({"debugging": False, "font": 120})
        ctrl, window = self.start()
        for page in ("home", "chat", "learn", "settings", "wifi", "ai_voice"):
            with self.subTest(page=page):
                if page == "home":
                    window._home()
                elif page == "wifi":
                    window._wifi_settings()
                elif page == "ai_voice":
                    window._back()
                    window._voice_settings()
                else:
                    window._enter(page)
                self.app.processEvents()
                self.assertEqual(window.step or window.mode, "language" if page == "learn" else page)
                window.page.findChild(WifiBadge).update_status(Status("connected", "예시", 80))
                for ports in (Headset(), Headset(101, 102), Headset(sink=102), Headset(101, 102), Headset(101)):
                    self.set_ports(ctrl, ports)
                    self.assert_audio_badge(window, bool(ports.source and ports.sink))

    def test_theme_changes_recolor_existing_badge_and_debug_mode_replaces_it(self):
        Store(self.path).update({"debugging": True, "font": 120, "theme": "light"})
        ctrl, window = self.start()
        self.assert_debug_badge(window)
        self.tap(window)
        for ports, connected in ((Headset(101), False), (Headset(101, 102), True)):
            self.set_ports(ctrl, ports)
            for dark in (False, True, False):
                window.theme.apply(window, dark)
                self.app.processEvents()
                self.assert_audio_badge(window, connected)
        self.tap(window)
        ctrl.changed.emit("usb", {})
        self.app.processEvents()
        self.assert_debug_badge(window)
        window._home()
        self.app.processEvents()
        self.assert_debug_badge(window)

    def test_default_audio_monitor_leaves_alsa_route_in_place(self):
        self.env["TELE_AUDIO_DEVICE"] = "default"
        self.enterContext(patch("tele.controller.audio_settings"))
        probe = self.enterContext(patch("tele.controller.alsa_duplex_present", return_value=False))
        Store(self.path).update({"debugging": False})
        ctrl, window = self.start()
        ctrl.usb_timer.stop()
        ctrl.usb_job.result(timeout=3)
        self.assertIsNone(ctrl.usb)
        for connected in (False, True, False):
            probe.return_value = connected
            ctrl._poll_usb()
            ctrl.usb_job.result(timeout=3)
            self.app.processEvents()
            self.assert_audio_badge(window, connected)
        self.refresh.assert_not_called()

    def test_poll_updates_badge_if_ports_change_under_same_volume_warning(self):
        Store(self.path).update({"debugging": False})
        ctrl, window = self.start()
        ctrl.usb_timer.stop()
        ctrl.usb_job.result(timeout=3)
        ports = iter((Headset(101, 102), Headset(sink=102)))
        warning = "소리 크기를 조절하지 못했어요."

        def refresh(_values):
            ctrl.usb.current = next(ports)
            ctrl.usb.status = warning

        self.refresh.side_effect = refresh
        for connected in (True, False):
            ctrl._poll_usb()
            ctrl.usb_job.result(timeout=3)
            self.app.processEvents()
            self.assertIn(warning, window.status.text())
            self.assert_audio_badge(window, connected)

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
