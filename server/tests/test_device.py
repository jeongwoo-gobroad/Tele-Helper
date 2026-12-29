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
from PyQt6.QtCore import QSize, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QAbstractButton, QApplication

from tele.controller import Controller
from tele.guidance import COLORS
from tele.remote import parse_command
from tele.services import ServiceError, Services
from tele.store import DEFAULTS, Store
from tele.ui import Window
from tele.vision import (
    MODEL,
    Detector,
    WIDTH,
    HEIGHT,
    annotated,
    cell_mark,
    crop,
    grid_image,
    guidance_images,
    guidance_mark,
    mock_camera,
    phone_view,
)


class VisionTests(unittest.TestCase):
    def test_two_views_keep_native_crop_without_background(self):
        frame = np.zeros((1230, 706, 3), np.uint8)
        frame[15:1215, 53:653] = (62, 140, 241)
        view = phone_view(frame, (53, 15, 653, 1215))
        frame[:] = 0
        pair = guidance_images(view.phone, view.original)
        original, grid = (cv2.imdecode(np.frombuffer(pair[k], np.uint8), cv2.IMREAD_COLOR)
                          for k in ("image", "overlay"))
        self.assertEqual(original.shape, (1200, 600, 3))
        self.assertLessEqual(np.abs(original.astype(int) - [62, 140, 241]).max(), 3)
        self.assertEqual(grid.shape, view.phone.shape)
        self.assertGreater(np.std(grid[:, :, 0]), 1)
        self.assertEqual(pair["grid"], (2, 4))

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
        self.assertEqual(parse_command(json.dumps(dict(mark, color="other", opacity=18))), mark)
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

    def test_point_uses_actual_intersection_and_box_uses_the_same_crop(self):
        frame = np.full((HEIGHT, WIDTH, 3), 80, np.uint8)
        bounds = (30, 60, 420, 840)
        for vertex, x, y in [("tl", 135, 270), ("tr", 240, 270), ("bl", 135, 375), ("br", 240, 375)]:
            data = dict(mode="point", cell="B3", vertex=vertex, opacity=45, color="blue")
            point = guidance_mark(data, (4, 8), bounds)
            self.assertAlmostEqual(point["x"] * WIDTH, x)
            self.assertAlmostEqual(point["y"] * HEIGHT, y)
            self.assertEqual(point["radius"], 35)
            output = annotated(frame, point)
            np.testing.assert_allclose(output[y, x], 80 * .55 + np.array(COLORS["blue"]) * .45, atol=1)
            np.testing.assert_array_equal(output[0, 0], frame[0, 0])
        for color in COLORS:
            for opacity in (30, 45, 60, 75):
                data = dict(mode="cell", cell="B3", vertex="", opacity=opacity, color=color)
                box = guidance_mark(data, (4, 8), bounds)
                output = annotated(frame, box)
                alpha = opacity / 100
                np.testing.assert_allclose(output[320, 185], 80 * (1 - alpha) + np.array(COLORS[color]) * alpha, atol=1)
        self.assertIsNone(guidance_mark(dict(mode="none", cell=""), (4, 8), bounds))
        self.assertTrue(np.all(frame == 80))

    def test_grid_uses_phone_without_letterbox(self):
        for w, h, blank_rows, dense_rows in ((540, 960, 4, 14), (432, 960, 5, 18), (380, 960, 5, 20)):
            for busy, cols, rows in ((False, 2, blank_rows), (True, 8, dense_rows)):
                image = np.zeros((h, w, 3), np.uint8)
                if busy:
                    image = np.random.default_rng(12).integers(0, 256, image.shape, np.uint8)
                view = phone_view(image, (0, 0, w, h))
                jpeg, shape = grid_image(view.phone)
                self.assertEqual(shape, (cols, rows))
                region = view.geometry()
                self.assertEqual(region["columns"], cols)
                last = cell_mark(chr(64 + cols) + str(rows), shape, view.bounds)
                for axis, span in (("x", "w"), ("y", "h")):
                    self.assertAlmostEqual(last[axis] + last[span], region[axis] + region[span])
                decoded = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
                self.assertEqual(decoded.shape, view.phone.shape)
                self.assertEqual(rows, min(range(1, 25), key=lambda r: abs(view.phone.shape[0] / r - view.phone.shape[1] / cols)))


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
        box = cell_mark("C3", (4, 7), c.camera.view.bounds)
        self.assertEqual(c.camera.mark, dict(box, color="blue", opacity=45))
        c.action("leave")
        self.wait(lambda: "연습" in c.db.history()[0]["title"])
        self.assertEqual(len(c.db.history()[0]["messages"]), 2)
        self.assertEqual(c.db.history()[0]["messages"][-1]["mode"], "cell")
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
            Store(self.db).preferences(), {**DEFAULTS, "font": 120, "volume": 0, "gain": 120}
        )

    def test_chat_preserves_transcription_with_mock_playback(self):
        self.ctrl.action("enter", {"mode": "chat"})
        with patch.object(self.api, "transcribe", return_value="귤은 몇 개인가요?"):
            self.ctrl.action("record")
            self.ctrl.action("stop")
            self.wait(lambda: any(k == "transcript" for k, _ in self.events))
        self.assertEqual(self.events[-1][1]["text"], "귤은 몇 개인가요?")

    def test_chat_web_preference_is_read_per_turn(self):
        self.ctrl.action("enter", {"mode": "chat"})
        with patch.object(self.api, "ask", return_value={"text": "답변"}) as ask:
            for picked in (True, False):
                self.events.clear()
                self.ctrl.action("send", {"text": "질문", "web_required": picked})
                self.wait(lambda: any(k == "reply" for k, _ in self.events))
                self.assertIs(ask.call_args.kwargs["web_required"], picked)
        self.assertNotIn("web_required", self.ctrl.messages[0])

    def test_deep_changes_per_request_in_chat_and_language_practice(self):
        for mode in ("chat", "learn"):
            self.ctrl.action("enter", {"mode": mode})
            with patch.object(self.api, "ask", return_value={"text": "답변"}) as ask:
                for index, deep in enumerate((True, False, True)):
                    self.events.clear()
                    if mode == "learn" and index == 0:
                        self.ctrl.action("learn", dict(language="영어", level="하", situation="길 묻기", deep=True))
                    else:
                        self.ctrl.action("send", dict(text="질문", deep=deep, web_required=True))
                    self.wait(lambda: any(k == "reply" for k, _ in self.events))
                    opts = ask.call_args.kwargs
                    self.assertIs(opts["deep"], deep)
                    if mode == "learn":
                        self.assertEqual(opts["situation"], "길 묻기")
                        self.assertIs(opts["web_required"], index > 0)
                    else:
                        self.assertTrue(opts["web_required"])
                self.assertFalse(any("deep" in msg for msg in self.ctrl.messages))
            self.ctrl.action("leave")

    def test_deep_suggestion_requires_consecutive_taps_on_same_step(self):
        self.ctrl.action("enter", {"mode": "assist"})
        self.wait(lambda: self.ctrl.camera.latest is not None)

        def send(text="잘 안돼요", *, retry=True, deep=False):
            self.events.clear()
            self.ctrl.action("send", dict(text=text, retry=retry, deep=deep))
            self.wait(lambda: any(k == "reply" for k, _ in self.events))
            self.assertIs(ask.call_args.kwargs["deep"], deep)
            return any(k == "suggest_deep" for k, _ in self.events)

        with patch.object(self.api, "ask", side_effect=lambda *a, **kw: {"text": "안내"}) as ask:
            self.assertFalse(send())
            for new_step in ("지시한 걸 했어요", "모르겠어요", "다른 질문", "잘 안돼요"):
                self.assertFalse(send(new_step, retry=False))
                self.assertFalse(send())
            self.assertTrue(send())
            self.assertEqual([k for k, _ in self.events][-2:], ["reply", "suggest_deep"])
            self.assertFalse(send())
            self.assertFalse(send(deep=True))
            self.assertFalse(send())
            self.ctrl.action("leave")
            self.ctrl.action("enter", {"mode": "assist"})
            self.wait(lambda: self.ctrl.camera.latest is not None)
            self.assertFalse(send())
            self.assertTrue(send())
            self.assertEqual(ask.call_count, 15)

    def test_suggestion_threshold_can_be_disabled_or_changed(self):
        for threshold in (0, 1, 3):
            self.ctrl.action("settings", {"deep_after": threshold})
            self.assertEqual(Store(self.db).preferences()["deep_after"], threshold)
            self.ctrl.action("enter", {"mode": "assist"})
            self.wait(lambda: self.ctrl.camera.latest is not None)
            for index in range(1, 5):
                self.events.clear()
                self.ctrl.action("send", dict(text="잘 안돼요", retry=True))
                self.wait(lambda: any(k == "reply" for k, _ in self.events))
                self.assertEqual(any(k == "suggest_deep" for k, _ in self.events), index == threshold)
            self.ctrl.action("leave")
        self.assertEqual(self.ctrl.db.update({"deep_after": -1})["deep_after"], 0)
        self.assertEqual(self.ctrl.db.update({"deep_after": 12})["deep_after"], 10)

    def test_failed_request_delays_suggestion_until_next_reply(self):
        self.ctrl.action("settings", {"deep_after": 1})
        self.ctrl.action("enter", {"mode": "assist"})
        self.wait(lambda: self.ctrl.camera.latest is not None)
        with patch.object(self.api, "ask", side_effect=[ServiceError("연결 오류"), {"text": "안내"}]) as ask:
            for expected in ("error", "reply"):
                self.events.clear()
                self.ctrl.action("send", dict(text="잘 안돼요", retry=True))
                self.wait(lambda: any(k == expected for k, _ in self.events))
                self.assertEqual(any(k == "suggest_deep" for k, _ in self.events), expected == "reply")
            self.assertEqual(ask.call_count, 2)

    def test_theme_change_does_not_write_audio_volume(self):
        self.api.mock = False
        with patch("tele.controller.audio_settings") as mixer:
            self.ctrl.action("settings", {"theme": "auto", "idle_minutes": 2})
            self.ctrl.audio.submit(lambda: None).result(timeout=2)
            mixer.assert_not_called()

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

    @patch("tele.controller.subprocess.run")
    def test_power_requires_local_choice_and_confirmation(self, power):
        self.api.env["TELE_ALLOW_SHUTDOWN"] = "1"
        window = Window(self.ctrl, QSize(720, 1280))
        self.addCleanup(window.close)
        window.show()
        self.app.processEvents()

        def tap(name):
            button = window.page.findChild(QAbstractButton, name)
            self.assertTrue(button and button.isVisible() and button.isEnabled(), name)
            QTest.mouseClick(button, Qt.MouseButton.LeftButton)
            self.app.processEvents()

        for exit_button in ("cancel", "back", "home"):
            tap("shutdown")
            power.assert_not_called()
            tap(exit_button)
            power.assert_not_called()
        for choice in ("poweroff", "reboot"):
            tap("shutdown")
            tap(choice)
            tap("back")
            tap(choice)
            tap("cancel")
            tap("shutdown")
            tap(choice)
            tap("home")
            power.assert_not_called()
            tap("shutdown")
            tap(choice)
            power.assert_not_called()
            tap("confirm")
            self.ctrl.power_job.result(timeout=2)
            self.assertFalse(window.page.findChild(QAbstractButton, "confirm").isEnabled())
            power.assert_called_once_with(
                ["sudo", "-n", "/usr/bin/systemctl", choice], check=True, timeout=8
            )
            tap("home")
            power.reset_mock()

    @patch("tele.controller.subprocess.run")
    def test_power_only_if_allowed(self, power):
        self.ctrl.action("enter", {"mode": "shutdown"})
        for action in ("shutdown", "reboot"):
            self.ctrl.action(action)
            self.assertEqual(self.events[-1][0], "error")
        self.ctrl.action("leave")
        self.api.env["TELE_ALLOW_SHUTDOWN"] = "1"
        for action in ("shutdown", "reboot"):
            self.ctrl.action(action)
        self.assertIsNone(self.ctrl.power_job)
        power.assert_not_called()

    @patch("tele.controller.subprocess.run", side_effect=PermissionError)
    def test_failed_reboot_shows_error_and_unlocks_controls(self, power):
        self.api.env["TELE_ALLOW_SHUTDOWN"] = "1"
        window = Window(self.ctrl, QSize(720, 1280))
        self.addCleanup(window.close)
        window.show()
        window._enter("shutdown")
        window.page.findChild(QAbstractButton, "reboot").click()
        button = window.page.findChild(QAbstractButton, "confirm")
        button.click()
        self.wait(lambda: any(key == "error" for key, _ in self.events))
        self.assertIn("전원", window.status.text())
        self.assertTrue(button.isEnabled())
        self.assertTrue(window.page.findChild(QAbstractButton, "cancel").isEnabled())
        power.assert_called_once()

    @patch("tele.controller.subprocess.run")
    def test_queued_power_is_not_duplicated_or_run_after_leaving(self, power):
        self.api.env["TELE_ALLOW_SHUTDOWN"] = "1"
        self.ctrl.action("enter", {"mode": "shutdown"})
        with patch.object(self.ctrl.work, "submit") as submit:
            submit.return_value.done.return_value = False
            self.ctrl.action("reboot")
            self.ctrl.action("shutdown")
            submit.assert_called_once()
            queued = submit.call_args.args[0]
        self.ctrl.action("leave")
        queued()
        power.assert_not_called()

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
