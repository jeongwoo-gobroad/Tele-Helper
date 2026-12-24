"""Exercise the fixed sensor view with generated pixels and fake camera hardware."""

import os
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import cv2
import numpy as np
from tele.leveling import Level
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

    def test_marks_survive_occlusion_until_the_sensor_dimensions_change(self):
        with patch.object(Camera, "_run"):
            camera = Camera(False, self.fail)
            camera.thread.join(2)
        self.addCleanup(camera.close)
        with self.assertRaises(ServiceError):
            camera.snapshot()
        camera._publish(self.frame)
        first = camera.snapshot()
        self.assertTrue(camera.apply_mark(self.mark, first.revision))
        for pixels in (np.zeros_like(self.frame), np.roll(self.frame, 90, axis=1), self.frame):
            camera._publish(pixels)
            self.assertEqual(camera.snapshot().revision, first.revision)
            self.assertEqual(camera.snapshot().bounds, first.bounds)
            self.assertEqual(camera.mark, self.mark)
        camera._publish(cv2.rotate(self.frame, cv2.ROTATE_90_CLOCKWISE))
        self.assertIsNone(camera.mark)
        self.assertFalse(camera.apply_mark(self.mark, first.revision))
        last = camera.snapshot().revision
        camera.close()
        self.assertIsNone(camera.latest)
        self.assertFalse(camera.apply_mark(self.mark, last))

    def start_camera(self, mock=False):
        self.sensor = Mock(camera_properties={}, camera_controls={})
        self.sensor.capture_array.return_value = cv2.rotate(self.frame, cv2.ROTATE_90_CLOCKWISE)
        modules = {"libcamera": SimpleNamespace(controls=None),
                   "picamera2": SimpleNamespace(Picamera2=lambda: self.sensor)}
        self.enterContext(patch.dict("sys.modules", modules))
        self.enterContext(patch.dict(os.environ, TELE_ROTATION="270"))
        for name in ("tele.vision.Detector", "tele.vision.PhoneTracker",
                     "tele.leveling.estimate_level", "tele.leveling.level_crop"):
            model = self.enterContext(patch(name, side_effect=AssertionError(name)))
            self.addCleanup(model.assert_not_called)
        self.notices = []
        camera = Camera(mock, self.notices.append)
        self.addCleanup(camera.thread.join, 3)
        self.addCleanup(camera.close)
        return camera

    def wait_for(self, condition):
        end = time.monotonic() + 4
        while not condition():
            if time.monotonic() >= end:
                self.fail("Camera state timeout")
            time.sleep(.01)

    def test_live_loop_only_applies_mount_orientation_through_repeated_occlusions(self):
        camera = self.start_camera()
        self.wait_for(lambda: camera.view is not None)
        first = camera.snapshot()
        self.assertTrue(first.full_frame)
        np.testing.assert_array_equal(first.original, self.frame)
        self.assertTrue(camera.apply_mark(self.mark, first.revision))
        for covered in (True, False) * 3:
            pixels = self.frame.copy()
            if covered:
                pixels[60:460, 32:] = (80, 140, 218)
            self.sensor.capture_array.return_value = cv2.rotate(pixels, cv2.ROTATE_90_CLOCKWISE)
            self.wait_for(lambda: np.array_equal(camera.snapshot().original, pixels))
            current = camera.snapshot()
            self.assertTrue(current.full_frame)
            self.assertEqual(current.bounds, first.bounds)
            self.assertEqual(current.revision, first.revision)
            self.assertEqual(camera.mark, self.mark)
            np.testing.assert_array_equal(current.phone,
                                          cv2.resize(pixels, first.bounds[2:], interpolation=cv2.INTER_AREA))
        self.assertEqual(self.notices, [])

    def test_practice_uses_the_same_full_frame_without_opening_models_or_sensor(self):
        self.enterContext(patch("tele.vision.mock_camera", return_value=(self.frame, self.box)))
        camera = self.start_camera(mock=True)
        camera.thread.join(3)
        self.assertTrue(camera.snapshot().full_frame)
        np.testing.assert_array_equal(camera.snapshot().original, self.frame)
        self.sensor.start.assert_not_called()
        self.assertEqual(self.notices, [])
