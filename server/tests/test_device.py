import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import cv2
import numpy as np
from PyQt6.QtWidgets import QApplication

from tele.controller import Controller
from tele.remote import parse_command
from tele.services import Services
from tele.store import Store
from tele.vision import (
    MODEL,
    Detector,
    WIDTH,
    HEIGHT,
    annotated,
    cell_mark,
    crop,
    grid_image,
    mock_camera,
)


class VisionTests(unittest.TestCase):
    def test_padding_and_geometry(self):
        frame, box = mock_camera()
        image = crop(frame, box)
        self.assertEqual(image.shape, (HEIGHT, WIDTH, 3))
        np.testing.assert_array_equal(image[0, 0], [240, 235, 228])
        self.assertAlmostEqual((box[2] - box[0]) / (box[3] - box[1]), 83 / 168)
        jpg, grid = grid_image(image)
        self.assertEqual(grid, (4, 8))
        self.assertEqual(
            cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR).shape,
            image.shape,
        )
        self.assertEqual(grid_image(np.zeros_like(image))[1], (2, 4))
        self.assertEqual(
            grid_image(
                np.random.default_rng(7).integers(0, 256, image.shape, dtype=np.uint8)
            )[1],
            (8, 16),
        )

    @unittest.skipUnless(MODEL.is_file(), "run fetch_model.py for ONNX checks")
    def test_actual_weights_with_synthetic_frame(self):
        frame, box = mock_camera()
        detector = Detector()
        predicted = detector.locate(frame)
        self.assertIsNotNone(predicted)
        self.assertLess(float(np.max(np.abs(predicted - box))), 22)
        self.assertIsNone(detector.locate(np.zeros_like(frame)))

    def test_marks_and_bounds(self):
        mark = cell_mark("H16", (8, 16))
        self.assertEqual(mark, dict(type="box", x=0.875, y=0.9375, w=0.125, h=0.0625))
        self.assertIsNone(cell_mark("C3", (2, 4)))
        raw = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
        marked = annotated(raw, mark)
        self.assertTrue(np.any(marked))
        self.assertFalse(np.any(raw))
        self.assertEqual(parse_command(json.dumps(mark)), mark)
        for msg in (
            "[]",
            "{}",
            "bad",
            '{"type":"point","x":NaN,"y":1}',
            '{"type":"shutdown"}',
            '{"type":"box","x":1,"y":0,"w":1,"h":1}',
            '{"type":"point","x":true,"y":0}',
        ):
            self.assertIsNone(parse_command(msg))
        self.assertEqual(
            len(parse_command(json.dumps({"type": "note", "text": "a" * 200}))["text"]),
            140,
        )


class DeviceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "test.sqlite3"
        self.api = Services(
            {"TELE_OFFLINE": "1", "TELE_MOCK_AUDIO": "1", "TELE_MOCK_CAMERA": "1"}
        )
        self.ctrl = Controller(self.db, self.api)
        self.events = []
        self.ctrl.changed.connect(lambda name, data: self.events.append((name, data)))

    def tearDown(self):
        self.ctrl.action("leave")
        self.ctrl.work.shutdown()
        self.ctrl.audio.shutdown()
        self.ctrl.deleteLater()
        self.app.processEvents()
        self.temp.cleanup()

    def wait(self, condition):
        end = time.monotonic() + 8
        while not condition():
            if time.monotonic() > end:
                self.fail(str(self.events))
            self.app.processEvents()
            time.sleep(0.012)

    def test_voice_grid_and_history(self):
        c = self.ctrl
        c.action("enter", {"mode": "assist"})
        self.wait(lambda: c.camera.latest is not None)
        c.action("record")
        c.action("stop")
        self.wait(lambda: any(k == "transcript" for k, _ in self.events))
        c.action("send", self.events[-1][1])
        self.wait(lambda: c.camera.mark is not None and self.api.last_spoken)
        self.assertEqual(c.camera.mark, cell_mark("D3", (4, 8)))
        c.action("leave")
        self.wait(lambda: "연습" in c.db.history()[0]["title"])
        self.assertEqual(len(c.db.history()[0]["messages"]), 2)
        self.assertIsNone(c.camera)

    def test_stale_answer_is_discarded(self):
        c = self.ctrl
        c.action("enter", {"mode": "chat"})
        gen = c.generation
        c.action("leave")
        c.action("enter", {"mode": "history"})
        c.queued.emit(gen, "reply", {"text": "old"})
        self.app.processEvents()
        self.assertNotIn("reply", [k for k, _ in self.events])
        self.assertEqual(c.db.history(), [])

    def test_settings_survive_restart(self):
        self.ctrl.action("settings", dict(font=150, volume=-10, gain=120))
        self.assertEqual(
            Store(self.db).preferences(), dict(font=120, volume=0, gain=120)
        )

    def test_storage_failure_never_reuses_previous_session(self):
        self.ctrl.action("enter", {"mode": "chat"})
        self.ctrl.messages.append({"role": "user", "content": "previous"})
        with (
            patch.object(self.ctrl.db, "save", side_effect=OSError),
            self.assertLogs("tele.controller"),
        ):
            self.ctrl.action("leave")
        self.ctrl.action("enter", {"mode": "learn"})
        self.assertEqual(self.ctrl.messages, [])

    def test_receipt_survives_failed_history_write(self):
        self.ctrl.action("enter", {"mode": "reserve"})
        with (
            patch.object(self.api, "reserve", return_value="sent") as sent,
            patch.object(self.ctrl.db, "save", side_effect=OSError),
        ):
            self.ctrl.action("reserve", {"topic": "사진", "slot": "2099-02-03T10:30"})
            self.wait(lambda: any(key == "reserved" for key, _ in self.events))
            sent.assert_called_once()
        self.assertIn("다시 보내지", self.events[-1][1]["text"])

    def test_shutdown_only_if_allowed(self):
        with patch("tele.controller.subprocess.run") as power:
            self.ctrl.action("shutdown")
            power.assert_not_called()
            self.api.env["TELE_ALLOW_SHUTDOWN"] = "1"
            self.ctrl.action("shutdown")
            power.assert_called_once_with(
                ["sudo", "-n", "/usr/bin/systemctl", "poweroff"], check=True, timeout=8
            )

    def test_simulated_reservation_does_not_send_or_log(self):
        self.ctrl.action("enter", {"mode": "reserve"})
        self.ctrl.action("reserve", {"topic": "연습", "slot": "2099-02-03T10:30"})
        self.wait(lambda: any(key == "error" for key, _ in self.events))
        self.assertEqual(self.ctrl.db.history(), [])

    def test_reservation_only_after_receipt(self):
        self.ctrl.action("enter", {"mode": "reserve"})
        with patch.object(self.api, "reserve", return_value="fake-id"):
            self.ctrl.action(
                "reserve", {"topic": "사진 보기", "slot": "2099-02-03T10:30"}
            )
            self.wait(lambda: any(key == "reserved" for key, _ in self.events))
        self.assertEqual(self.ctrl.db.history()[0]["title"], "사진 보기")
