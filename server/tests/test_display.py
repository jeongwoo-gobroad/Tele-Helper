import os
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPushButton

from tele.display import Backlight, IdleDimmer


class Backend(QObject):
    changed = pyqtSignal(str, dict)
    preferences = {"idle_minutes": 3}
    remote = None


class DisplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "brightness"
        self.path.write_text("15")
        self.marker = self.path.with_suffix(".previous")
        self.panel = Backlight(self.path, self.marker)
        self.backend = Backend()
        self.backend.services = SimpleNamespace(audio_active=False)
        self.dimmer = IdleDimmer(self.app, self.backend, self.panel)

    def tearDown(self):
        self.app.removeEventFilter(self.dimmer)
        self.dimmer.timer.stop()
        self.dimmer.deleteLater()

    def test_first_tap_only_restores_panel(self):
        button = QPushButton()
        clicks = []
        button.clicked.connect(lambda: clicks.append(1))
        self.assertEqual(self.dimmer.timer.interval(), 180000)
        self.dimmer._idle()
        self.assertEqual(self.path.read_text(), "1")
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.assertEqual(self.path.read_text(), "15")
        self.assertEqual(clicks, [])
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.assertEqual(clicks, [1])
        self.assertFalse(self.marker.exists())

    def test_disable_while_dimmed_and_restore_after_restart(self):
        self.panel.dim()
        Backlight(self.path, self.marker)
        self.assertEqual(self.path.read_text(), "15")
        self.backend.changed.emit("settings", {"idle_minutes": 0})
        self.assertFalse(self.dimmer.timer.isActive())
        self.dimmer._idle()
        self.assertEqual(self.path.read_text(), "15")
        self.backend.changed.emit("settings", {"idle_minutes": 120})
        self.assertEqual(self.dimmer.timer.interval(), 7200000)

    def test_conversation_does_not_dim(self):
        self.backend.services.audio_active = True
        self.dimmer._idle()
        self.assertEqual(self.path.read_text(), "15")
        self.backend.services.audio_active = False
        self.backend.remote = SimpleNamespace(connected=True, stopped=threading.Event())
        self.dimmer._idle()
        self.assertEqual(self.path.read_text(), "15")
        self.backend.remote.stopped.set()
        self.dimmer._idle()
        self.assertEqual(self.path.read_text(), "1")
        self.backend.changed.emit("reply", {})
        self.assertEqual(self.path.read_text(), "15")

    def test_external_change_and_no_panel(self):
        self.panel.dim()
        self.path.write_text("24")
        self.panel.restore()
        self.assertEqual(self.path.read_text(), "24")
        missing = Backlight(None)
        missing.dim()
        self.assertIsNone(missing.previous)
        self.path.write_text("1")
        self.panel.dim()
        self.assertIsNone(self.panel.previous)
