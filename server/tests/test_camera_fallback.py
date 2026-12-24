"""Exercise real-mode camera transitions with generated pixels and fake camera hardware."""

import os
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import cv2
import numpy as np
from tele.leveling import Level, level_crop
from tele.services import ServiceError
from tele.vision import Camera, PhoneView, cell_mark, guidance_images, phone_view


class CameraFallbackTests(unittest.TestCase):
    def setUp(self):
        self.frame = np.full((640, 360, 3), (0, 230, 0), np.uint8)
        self.frame[60:580, 54:306] = (220, 30, 10)
        self.box = np.array([54, 60, 306, 580])
        self.mark = {"type": "point", "x": .5, "y": .5}

    def test_full_frame_and_crop_use_their_own_images_and_grid_bounds(self):
        full = phone_view(self.frame, level=Level(5))
        crop = phone_view(self.frame, self.box, Level())
        self.assertTrue(full.full_frame)
        self.assertFalse(crop.full_frame)
        self.assertFalse(PhoneView(crop.frame, crop.bounds, crop.original).full_frame)
        self.frame[:] = 0
        np.testing.assert_array_equal(full.original[0, 0], (0, 230, 0))
        np.testing.assert_array_equal(crop.original[0, 0], (220, 30, 10))
        for view, shape in ((full, (640, 360)), (crop, (520, 252))):
            pair = guidance_images(view.phone, view.original)
            self.assertNotEqual(pair["image"], pair["overlay"])
            for key, size in (("image", shape), ("overlay", view.phone.shape[:2])):
                decoded = cv2.imdecode(np.frombuffer(pair[key], np.uint8), cv2.IMREAD_COLOR)
                self.assertEqual(decoded.shape[:2], size)
            area = view.geometry()
            cols, rows = pair["grid"]
            self.assertEqual(cols, area["columns"])
            first = cell_mark("A1", pair["grid"], view.bounds)
            last = cell_mark(f"{chr(64 + cols)}{rows}", pair["grid"], view.bounds)
            for axis, extent in (("x", "w"), ("y", "h")):
                self.assertAlmostEqual(first[axis], area[axis])
                self.assertAlmostEqual(last[axis] + last[extent], area[axis] + area[extent])

    def test_revision_survives_jitter_but_not_reposition_or_reacquisition(self):
        with patch.object(Camera, "_run"):
            camera = Camera(False, self.fail)
            camera.thread.join(2)
        self.addCleanup(camera.close)
        with self.assertRaises(ServiceError):
            camera.snapshot()
        left = np.array([0, 60, 190, 580])
        right = np.array([170, 60, 360, 580])
        camera._publish(self.frame, (left, Level()))
        old = camera.snapshot().revision
        self.assertTrue(camera.apply_mark(self.mark, old))
        camera._publish(self.frame, (left + [0, 48, 0, 48], Level()))
        self.assertEqual(camera.snapshot().revision, old)
        self.assertEqual(camera.mark, self.mark)
        camera._publish(self.frame, (right, Level()))
        self.assertEqual(camera.edge, "right")
        self.assertIsNone(camera.mark)
        self.assertFalse(camera.apply_mark(self.mark, old))
        last = camera.snapshot().revision
        camera._publish(self.frame, None)
        camera._publish(self.frame, (right, Level()))
        self.assertFalse(camera.apply_mark(self.mark, last))
        camera.close()
        self.assertIsNone(camera.latest)
        self.assertFalse(camera.apply_mark(self.mark, old))

    def start_camera(self, detector):
        sensor = Mock(camera_properties={}, camera_controls={})
        sensor.capture_array.return_value = cv2.rotate(self.frame, cv2.ROTATE_90_CLOCKWISE)
        modules = {"libcamera": SimpleNamespace(controls=None),
                   "picamera2": SimpleNamespace(Picamera2=lambda: sensor)}
        self.enterContext(patch.dict("sys.modules", modules))
        self.enterContext(patch.dict(os.environ, TELE_ROTATION="270"))
        self.enterContext(patch("tele.vision.Detector", detector))
        self.enterContext(patch("tele.vision.estimate_level", return_value=Level(3, -1)))
        self.notices = []
        camera = Camera(False, self.notices.append)
        self.addCleanup(camera.thread.join, 3)
        self.addCleanup(camera.close)
        return camera

    def wait_for(self, condition):
        end = time.monotonic() + 4
        while not condition():
            if time.monotonic() >= end:
                self.fail("Camera state timeout")
            time.sleep(.01)

    def test_live_loop_shows_full_while_loading_then_levels_and_immediately_restores(self):
        load, lose = threading.Event(), threading.Event()

        def detector():
            load.wait(5)
            return Mock(locate=lambda _: None if lose.is_set() else self.box)

        camera = self.start_camera(detector)
        self.addCleanup(load.set)
        self.wait_for(lambda: camera.view is not None)
        first = camera.snapshot()
        self.assertTrue(first.full_frame)
        np.testing.assert_array_equal(first.original, self.frame)
        self.assertTrue(camera.apply_mark(self.mark, first.revision))
        load.set()
        self.wait_for(lambda: not camera.snapshot().full_frame)
        crop = camera.snapshot()
        self.assertIsNone(camera.mark)
        self.assertFalse(camera.apply_mark(self.mark, first.revision))
        expected = level_crop(self.frame[60:580, 54:306], Level(3, -1))
        np.testing.assert_array_equal(crop.original, expected)
        self.assertTrue(camera.apply_mark(self.mark, crop.revision))
        lose.set()
        self.wait_for(lambda: camera.snapshot().full_frame)
        self.assertIsNone(camera.mark)
        self.assertEqual(camera.edge, "")
        self.assertFalse(camera.apply_mark(self.mark, crop.revision))
        np.testing.assert_array_equal(camera.snapshot().original, self.frame)
        self.assertEqual(self.notices, [])

    def test_missing_detector_keeps_camera_live(self):
        detector = Mock(side_effect=FileNotFoundError)
        camera = self.start_camera(detector)
        self.wait_for(lambda: self.notices and camera.view is not None)
        before = camera.snapshot()
        self.wait_for(lambda: camera.view is not before)
        self.assertTrue(camera.snapshot().full_frame)
        self.assertEqual(len(self.notices), 1)
        detector.assert_called_once()
