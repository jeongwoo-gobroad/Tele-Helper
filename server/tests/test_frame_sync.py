"""Keep family call and AI marks on the camera view that produced their coordinates."""

import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PyQt6.QtCore import QSize, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QAbstractButton, QApplication

from tele.controller import Controller
from tele.remote import Remote, Screen, parse_command
from tele.services import Services
from tele.ui import Window
from tele.vision import Camera, cell_mark, guidance_images


FRAME = np.full((360, 640, 3), 180, np.uint8)
PORTRAIT = np.rot90(FRAME).copy()
POINT = {"type": "point", "x": .3, "y": .5}
BOX = {"type": "box", "x": .4, "y": .45, "w": .2, "h": .1}
CLEAR = {"type": "clear"}
MISSING = {"type": "grid", "missing": True}


class VideoFrameTests(unittest.IsolatedAsyncioTestCase):
    async def test_call_video_uses_the_same_full_frame_as_preview_and_ai(self):
        with patch.object(Camera, "_run"):
            camera = Camera(False, self.fail)
            camera.thread.join(2)
        self.addCleanup(camera.close)
        screen = Screen(camera)
        self.addCleanup(screen.stop)
        frame = np.zeros((1536, 864, 3), np.uint8)
        frame[:64] = (255, 0, 0)
        frame[-64:] = (0, 0, 255)
        frame[:, :32] = (0, 255, 0)
        frame[:, -32:] = (0, 255, 255)
        for value in (25, 190, 25):
            frame[240:1080, 180:720] = value
            camera._publish(frame)
            view = camera.snapshot()
            video = (await screen.recv()).to_ndarray(format="bgr24")
            np.testing.assert_array_equal(video, camera.latest)
            x, y, w, h = view.bounds
            np.testing.assert_array_equal(video[y:y + h, x:x + w], view.phone)
            np.testing.assert_array_equal(view.original, frame)
            self.assertEqual(view.revision, 0)
            self.assertEqual(view.bounds, (12, 74, 456, 811))


class RemoteFrameTests(unittest.TestCase):
    def setUp(self):
        with patch.object(Camera, "_run"), patch.object(Remote, "run"):
            self.camera = Camera(False, self.fail)
            self.camera.thread.join(2)
            self.addCleanup(self.camera.close)
            self.note = Mock()
            self.remote = Remote(self.camera, Services({"TELE_OFFLINE": "1"}), self.fail, self.note, Mock())
            self.remote.thread.join(2)
            self.addCleanup(self.remote.close)
        self.sent = []
        self.remote.guide = Mock(send=self.sent.append)

    def receive(self, command):
        self.remote.receive(self.remote.guide, json.dumps(command))

    def test_preserves_valid_revisions_for_every_mark_and_legacy_commands(self):
        for command in (POINT, BOX, CLEAR):
            for extra in ({}, {"revision": 0}, {"revision": 2**53 - 1}):
                payload = {**command, **extra}
                self.assertEqual(parse_command(json.dumps(payload)), payload)
            for invalid in (None, False, -1, 1.5, "1", 2**53):
                with self.subTest(kind=command["type"], invalid=invalid):
                    self.assertIsNone(parse_command(json.dumps(dict(command, revision=invalid))))

    def test_grid_does_not_reset_when_the_phone_is_covered(self):
        self.camera._publish(FRAME)
        full = self.remote.send_grid(None)
        self.assertEqual(full, dict(self.camera.view.geometry(), fullFrame=True, revision=0))
        self.remote.send_grid(full)
        covered = FRAME.copy()
        covered[:, :310] = 0
        for frame in (covered, FRAME) * 4:
            self.camera._publish(frame)
            self.assertEqual(self.remote.send_grid(full), full)
        self.assertEqual(list(map(json.loads, self.sent)), [full])
        self.camera._publish(PORTRAIT)
        rotated = self.remote.send_grid(full)
        self.assertEqual(rotated, dict(self.camera.view.geometry(), fullFrame=True, revision=1))
        self.remote.send_grid(rotated)
        self.camera._clear()
        self.assertEqual(self.remote.send_grid(rotated), MISSING)
        self.remote.send_grid(MISSING)
        self.assertIsNone(self.remote.guide_revision)
        self.assertEqual(list(map(json.loads, self.sent)), [full, MISSING, rotated, MISSING])

    def test_stale_marks_and_clear_cannot_change_current_frame(self):
        self.camera._publish(FRAME)
        old = self.remote.send_grid(None)
        self.receive(dict(POINT, revision=0))
        self.assertEqual(self.camera.mark, POINT)
        self.camera._publish(PORTRAIT)
        self.assertIsNone(self.camera.mark)
        # 카메라가 먼저 바뀌고 새 격자를 아직 보내지 않은 구간이에요.
        for command in (POINT, dict(POINT, revision=0), dict(BOX, revision=1)):
            self.receive(command)
            self.assertIsNone(self.camera.mark)
        self.remote.send_grid(old)
        self.receive(dict(BOX, revision=1))
        self.assertEqual(self.camera.mark, BOX)
        for command in (CLEAR, POINT, dict(BOX, x=.1)):
            self.receive(dict(command, revision=0))
            self.assertEqual(self.camera.mark, BOX)
        self.receive(dict(CLEAR, revision=1))
        self.assertIsNone(self.camera.mark)
        self.receive(POINT)
        self.assertEqual(self.camera.mark, POINT)
        self.receive(CLEAR)
        self.assertIsNone(self.camera.mark)

    def test_notes_still_arrive_and_are_acknowledged_without_a_frame(self):
        self.remote.send_grid(None)
        self.receive({"type": "note", "text": "  사진을 선택하세요.  ", "revision": 7})
        self.note.assert_called_once_with("사진을 선택하세요.")
        self.assertEqual(self.sent[-1], "note-ok")
        self.assertEqual(self.remote.events[0][1], {"role": "assistant", "content": "메모 · 사진을 선택하세요."})
        self.assertIsNone(self.camera.mark)


class AssistFrameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.services = Services({"TELE_OFFLINE": "1", "TELE_MOCK_TRANSCRIPT": "사진을 보고 싶어요."})
        self.controller = Controller(Path(folder) / "frames.db", self.services)
        self.window = Window(self.controller, QSize(720, 1280))
        self.addCleanup(self.close_window)
        self.window.show()
        self.app.processEvents()
        with patch.object(Camera, "_run"):
            self.tap("assist")
            self.camera = self.controller.camera
            self.camera.thread.join(2)
        self.controller.timer.stop()
        self.publish(FRAME)

    def close_window(self):
        self.window.close()
        self.controller.work.shutdown()
        self.controller.audio.shutdown()
        self.window.deleteLater()
        self.controller.deleteLater()
        self.app.processEvents()

    def tap(self, name):
        button = self.window.page.findChild(QAbstractButton, name)
        self.assertTrue(button and button.isVisible() and button.isEnabled(), name)
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.app.processEvents()

    def publish(self, frame):
        self.camera._publish(frame)
        self.controller._preview()
        self.app.processEvents()

    def wait_for(self, condition):
        deadline = time.monotonic() + 4
        while not condition():
            if time.monotonic() >= deadline:
                self.fail("Timed out waiting for a Qt reply")
            QTest.qWait(10)

    def question(self):
        self.tap("record")
        self.tap("record")
        self.wait_for(lambda: self.window.transcript)
        self.tap("send")

    def test_only_send_captures_one_frame_for_both_images(self):
        self.assertTrue(self.window.phone_visible and self.controller.camera_full_frame)
        self.assertIn("전체 화면", self.window.position_hint.text())
        with patch.object(self.services, "ask", wraps=self.services.ask) as ask, \
                patch.object(self.camera, "snapshot", wraps=self.camera.snapshot) as snapshot:
            steps = (("send", "사진을 보고 싶어요."), ("했어요", "지시한 걸 했어요"),
                     ("잘 안돼요", "잘 안돼요"), ("모르겠어요", "모르겠어요"))
            for index, (button, expected) in enumerate(steps, 1):
                with self.subTest(button=button):
                    if button != "send":
                        self.tap(button)
                        self.assertEqual(ask.call_count, index - 1)
                        self.assertEqual(snapshot.call_count, index - 1)
                    self.publish(np.full_like(FRAME, 30 * index))
                    view = self.camera.view
                    pair = guidance_images(view.phone, view.original)
                    if button == "send":
                        self.question()
                    else:
                        self.tap("send")
                    self.assertEqual(snapshot.call_count, index)
                    self.wait_for(lambda: not self.window.busy)
                    self.assertEqual(ask.call_count, index)
                    args, options = ask.call_args
                    self.assertEqual(args[0], "assist")
                    self.assertEqual(args[1][-1]["content"], expected)
                    self.assertIs(options["full_frame"], True)
                    for key in ("image", "overlay", "grid"):
                        self.assertTrue(options[key] == pair[key], key)
                    reply = self.controller.messages[-1]
                    self.assertEqual(reply["role"], "assistant")
                    mark = cell_mark(reply["cell"], pair["grid"], view.bounds)
                    self.assertEqual(self.camera.mark, dict(mark, color=reply["color"], opacity=reply["opacity"]))

    def test_progress_cancel_and_deep_toggle_never_capture_or_ask(self):
        self.question()
        self.wait_for(lambda: not self.window.busy)
        with patch.object(self.camera, "snapshot") as snapshot, patch.object(self.services, "ask") as ask:
            self.tap("잘 안돼요")
            self.tap("deep")
            self.publish(PORTRAIT)
            self.tap("record")
            self.assertFalse(self.window.recording or self.window.transcript)
            self.assertFalse(self.window.submit.isVisible())
            self.assertEqual(self.controller.retries, 0)
            snapshot.assert_not_called()
            ask.assert_not_called()

    def test_delayed_ai_marker_is_discarded_after_a_sensor_size_change(self):
        started, resume = threading.Event(), threading.Event()
        self.addCleanup(resume.set)
        original = self.services.ask

        def delayed(*args, **kwargs):
            answer = original(*args, **kwargs)
            started.set()
            resume.wait(5)
            return answer

        with patch.object(self.services, "ask", side_effect=delayed):
            self.question()
            self.assertTrue(started.wait(3))
            self.publish(PORTRAIT)
            self.assertTrue(self.controller.camera_full_frame)
            self.assertTrue(self.window.position_hint.isVisible())
            resume.set()
            self.wait_for(lambda: not self.window.busy)
        self.assertIsNone(self.camera.mark)
        reply = self.controller.messages[-1]
        self.assertEqual(reply["mode"], "none")
        self.assertIn("화면이 바뀌어", reply["content"])
        self.assertTrue({"cell", "vertex", "opacity", "color", "revision", "bounds", "grid"}.isdisjoint(reply))
