"""Phone Helper control uses local consent and a synthetic call."""

import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PyQt6.QtCore import QSize
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QAbstractButton

from tele.controller import Controller
from tele.device_control import DeviceControl
from tele.framing import Framing
from tele.remote import parse_command
from tele.services import Services
from tele.store import Store
from tele.ui import Window
from tele.ui.widgets import ArticleButton
from tele.vision import Camera, grid_shape, phone_view


class FramingTest(unittest.TestCase):
    def test_crop_before_rotation_and_padding(self):
        raw = np.zeros((100, 60, 3), np.uint8)
        raw[:, :6] = (255, 0, 0)
        raw[20:96, 6:48, 2] = 225
        cropped = raw[20:96, 6:48]
        for angle in (-180, -90, 0, 90, 180):
            out = Framing(10, 20, 20, 4, angle).apply(raw)
            np.testing.assert_array_equal(out, np.rot90(cropped, -angle // 90))
        out = Framing(10, 20, 20, 4, 15).apply(raw)
        self.assertGreater(out.shape[1], 42)
        self.assertLessEqual(out[:, :, 0].max(), 35)
        self.assertEqual(out[:, :, 2].max(), 225)
        self.assertIn(grid_shape(phone_view(Framing(40, 40).apply(raw)).phone)[0], (2, 4, 8))

    def test_limits_and_persistence(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "settings.sqlite3"
            db = Store(file)
            self.assertEqual(db.preferences()["framing"], Framing())
            frame = Framing(1, 4, 9, 22, -3)
            db.update({"framing": frame})
            for invalid in ([60, 30, 0, 0, 0], [0, 0, 0, 0, 181], [True] * 5, [-1] * 5, [], {}):
                db.update({"framing": invalid, "font": 110})
            self.assertEqual(Store(file).preferences()["framing"], frame)

    def test_equal_size_change_drops_marks_and_old_clicks(self):
        with patch.object(Camera, "_run"):
            camera = Camera(True, self.fail)
            camera.thread.join(1)
        frame = np.zeros((200, 100, 3), np.uint8)
        camera._publish(frame)
        self.assertTrue(camera.apply_mark({"type": "point"}, 0))
        camera.configure(Framing(angle=180))
        self.assertIsNone(camera.view)
        camera._publish(frame)
        self.assertFalse(camera.apply_mark({"type": "point"}, 0))
        self.assertIsNone(camera.mark)
        self.assertEqual(camera.snapshot().revision, 1)
        camera.close()


class SharingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["tests"])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.backend = Controller(Path(tmp.name) / "test.db", Services({"TELE_OFFLINE": "1"}))
        self.device = DeviceControl()
        self.enterContext(patch("tele.remote.Remote", return_value=SimpleNamespace(device=self.device, close=Mock())))
        self.window = Window(self.backend, QSize(720, 1280))
        self.window.show()
        self.addCleanup(self.finish)
        self.app.processEvents()

    def finish(self):
        self.window.close()
        self.backend.audio.shutdown()
        self.backend.work.shutdown()
        self.window.deleteLater()
        self.backend.deleteLater()
        self.app.processEvents()

    def local(self, name):
        button = self.window.findChild(QAbstractButton, name)
        self.assertTrue(button and button.isVisible() and button.isEnabled(), name)
        button.click()
        QTest.qWait(45)

    def start(self):
        self.local("remote")
        self.local("device-manage")
        self.assertIsNone(self.backend.camera)
        self.session = self.window.shared
        self.session.timer.stop()
        self.device.connected(True)
        self.device.receive({"type": "device-request"})
        self.session.poll()
        self.app.processEvents()

    def grant(self):
        self.start()
        self.local("control-allow")
        self.view = self.session.view
        self.assertTrue(self.view.isVisible())
        self.assertEqual(self.window.size(), QSize(720, 1280))

    def transmit(self):
        self.session.previous = None
        self.session.poll()
        ch = Mock(readyState="open", bufferedAmount=0)
        asyncio.run(self.device.transmit(ch))
        data = json.loads(ch.send.call_args.args[0])
        self.assertLess(len(data["image"]), 60500)
        return data["version"]

    def tap(self, target):
        self.app.processEvents()
        button = self.view.page.findChild(QAbstractButton, target) if isinstance(target, str) else target
        self.assertTrue(button and button.isVisible(), target)
        point = button.mapTo(self.view, button.rect().center())
        version = self.transmit()
        cmd = {"type": "device-tap", "version": version, "x": point.x() / self.view.width(),
               "y": point.y() / self.view.height()}
        self.device.receive(cmd)
        self.session.poll()
        QTest.qWait(60)
        self.device.receive(cmd)
        self.assertIsNone(self.device.tap)

    def test_landscape_editor_omits_padding(self):
        self.local("settings")
        self.local("camera")
        self.local("camera-rotate")
        for _ in range(30):
            QTest.qWait(50)
            image = self.window.preview.pixmap()
            if image.width() > image.height():
                break
        self.assertGreater(image.width(), image.height())
        self.local("back")
        self.assertEqual(self.backend.preferences["framing"], Framing())

    def test_camera_cancel_save_reset(self):
        self.local("settings")
        self.local("camera")
        self.local("camera-left-plus")
        self.local("camera-rotate")
        self.local("back")
        self.assertIsNone(self.backend.camera)
        self.assertEqual(self.backend.preferences["framing"], Framing())
        self.local("camera")
        self.local("camera-bottom-plus")
        self.local("camera-angle-minus")
        self.local("camera-save")
        self.assertEqual(self.backend.db.preferences()["framing"], Framing(bottom=1, angle=-1))
        self.local("camera")
        self.local("camera-reset")
        self.local("camera-save")
        self.assertEqual(self.backend.preferences["framing"], Framing())

    def test_consent_reject_and_timeout(self):
        self.start()
        self.assertIsNone(self.session.view)
        self.device.receive({"type": "device-tap", "version": 2, "x": .2, "y": .4})
        self.assertIsNone(self.device.tap)
        self.assertIsNone(self.device.picture)
        self.local("control-deny")
        self.assertFalse(self.device.allow())
        self.device.next_request = 0
        self.device.receive({"type": "device-request"})
        self.device.until = 0
        self.session.poll()
        self.assertFalse(self.device.allow())

    def test_remote_settings_crop_and_revocation(self):
        self.grant()
        self.tap("shutdown")
        self.assertEqual(self.view.mode, "home")
        self.tap("settings")
        self.tap("wifi")
        self.tap("debugging")
        self.assertFalse(self.view.step)
        self.tap("font-plus")
        self.tap("font-plus")
        self.assertEqual(self.backend.preferences["font"], 120)
        self.tap("camera")
        self.tap("camera-left-plus")
        self.tap("camera-rotate")
        self.tap("camera-save")
        self.assertIsNone(self.backend.camera)
        self.assertEqual(self.backend.preferences["framing"], Framing(left=1, angle=90))
        self.tap("camera")
        self.tap("camera-reset")
        QTest.qWait(120)
        self.assertEqual(self.backend.camera.framing, Framing())
        self.local("control-revoke")
        self.assertIsNone(self.backend.camera)
        self.assertEqual(self.backend.preferences["framing"], Framing(left=1, angle=90))
        self.assertIsNone(self.session.view)
        self.assertIsNone(self.device.picture)
        self.assertEqual(self.window.mode, "remote")

    def test_history_and_disconnect(self):
        self.backend.db.save("chat", "시험 이력", "시험 요약", [{"role": "assistant", "content": "긴 대화 " * 300}])
        self.grant()
        self.tap("history")
        self.tap(self.view.page.findChild(ArticleButton))
        self.assertEqual(self.view.step, "detail")
        version = self.transmit()
        self.device.receive({"type": "device-scroll", "direction": 1, "version": version})
        self.session.poll()
        self.assertGreater(self.view.feed.verticalScrollBar().value(), 0)
        self.tap("back")
        self.tap("home")
        self.assertEqual(self.view.mode, "home")
        self.device.connected(False)
        self.session.poll()
        self.assertIsNone(self.session.view)
        self.assertFalse(self.device.allow())

    def test_protocol_rejects_invalid_or_privileged_commands(self):
        tap = dict(type="device-tap", version=2, x=.5, y=.2)
        self.assertEqual(parse_command(json.dumps(tap)), tap)
        for data in (dict(tap, x=1), dict(tap, version=True), dict(tap, y=-1),
                     dict(tap, action="shutdown"), dict(tap, action="reboot"),
                     dict(type="reboot"), dict(type="poweroff"), dict(type="device-allow"),
                     dict(type="device-scroll", version=1, direction=0)):
            self.assertIsNone(parse_command(json.dumps(data)))
