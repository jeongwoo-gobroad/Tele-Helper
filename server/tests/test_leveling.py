"""Check tilt and crop isolation without camera images."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import cv2
import numpy as np
from tele import leveling, train_level
from tele.leveling import Level, estimate_level, level_crop
from tele.vision import PhoneTracker, _frame_edge, _orient, guidance_images, phone_view


def tilted_phone(degrees):
    corners = cv2.boxPoints(((240, 340), (272, 560), degrees)).round().astype(np.int32)
    x, y, w, h = cv2.boundingRect(corners)
    roi = np.full((h + 6, w + 6, 3), 24, np.uint8)
    cv2.fillConvexPoly(roi, corners - (x - 3, y - 3), (85, 234, 132), cv2.LINE_AA)
    return roi


class LevelingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not leveling.MODEL.is_file():
            path = Path(cls.enterClassContext(TemporaryDirectory())) / "test.xml"
            train_level.install(path)
            cls.enterClassContext(patch.object(leveling, "MODEL", path))
            leveling._network.cache_clear()
            cls.addClassCleanup(leveling._network.cache_clear)

    def test_inverted_mount_is_a_half_turn_without_mirroring(self):
        frame = np.arange(18, dtype=np.uint8).reshape(2, 3, 3)
        np.testing.assert_array_equal(_orient(frame, 270), _orient(frame, 90)[::-1, ::-1])
        np.testing.assert_array_equal(_orient(frame, 270)[0, 0], frame[0, -1])

    def test_predictions_drive_the_transform_and_invalid_outputs_are_rejected(self):
        roi = tilted_phone(3)
        with patch.object(leveling, "_network", return_value=None):
            self.assertIsNone(estimate_level(roi))
        with patch.object(leveling, "_network") as load:
            predict = load.return_value.predict
            for output in ((2.1, -1.5), (-3, 1), (np.nan, 0), (0, 6), (10, 0)):
                predict.return_value = (0, np.array([output]))
                level = estimate_level(roi)
                self.assertEqual(predict.call_args.args[0].shape, (1, 12))
                if abs(output[0]) < 9 and abs(output[1]) < 5:
                    self.assertEqual(level, Level(*output))
                else:
                    self.assertIsNone(level)
            predict.side_effect = cv2.error("prediction failed")
            self.assertIsNone(estimate_level(roi))
        with patch.object(cv2, "warpPerspective", side_effect=cv2.error("warp failed")):
            self.assertIs(level_crop(roi, Level(2)), roi)

    def test_tracker_follows_new_angles_and_forgets_lost_or_unreliable_frames(self):
        detector = Mock()
        tracker = PhoneTracker(detector)
        for angle in (4, -4):
            roi = tilted_phone(angle)
            h, w = roi.shape[:2]
            detector.locate.return_value = np.array([0, 0, w, h])
            box, level = tracker.locate(roi)
            self.assertAlmostEqual(level.roll, angle, delta=.7)
            view = phone_view(roi, box, level)
            expected = level_crop(roi, level)
            np.testing.assert_array_equal(view.original, expected)
            preview = cv2.resize(expected, view.bounds[2:], interpolation=cv2.INTER_AREA)
            np.testing.assert_array_equal(view.phone, preview)
        self.assertEqual(tracker.locate(np.zeros_like(roi))[1], Level())
        tracker.locate(roi)
        detector.locate.return_value = None
        self.assertIsNone(tracker.locate(roi))
        self.assertIsNone(tracker.level)
        self.assertIsNone(tracker.box)

    def test_conflicting_border_directions_are_rejected(self):
        image = np.zeros((600, 300, 3), np.uint8)
        for x in (8, 292):
            cv2.line(image, (x, 10), (x, 590), (255, 255, 255), 2)
        for y in (12, 544):
            cv2.line(image, (14, y), (286, y + 38), (255, 255, 255), 2)
        self.assertIsNone(estimate_level(image))

    def test_all_six_side_markers_survive_leveling_preview_and_jpeg(self):
        h, w = 1200, 584
        roi = np.zeros((h, w, 3), np.uint8)
        for x in (4, w - 5):
            for y in (4, h // 2, h - 5):
                cv2.circle(roi, (x, y), 3, (0, 255, 0), -1)
        self.assertIs(level_crop(roi, Level()), roi)
        for roll, skew in ((0, 0), (-.9, 3), (.9, -3), (5, 0), (0, 5),
                           (9, 5), (9, -5), (-9, 5), (-9, -5)):
            with self.subTest(roll=roll, skew=skew):
                view = phone_view(roi, (0, 0, w, h), Level(roll, skew))
                data = guidance_images(view.phone, view.original)
                sent = cv2.imdecode(np.frombuffer(data["image"], np.uint8), cv2.IMREAD_COLOR)
                self.assertEqual(sent.shape, view.original.shape)
                for image in (view.original, view.phone, sent):
                    mask = cv2.inRange(image, (0, 128, 0), (90, 255, 90))
                    count, _, stats, _ = cv2.connectedComponentsWithStats(mask)
                    self.assertEqual(count, 7)
                    self.assertGreaterEqual(stats[1:, cv2.CC_STAT_AREA].min(), 5)
                    self.assertFalse(mask[[0, -1]].any() or mask[:, [0, -1]].any())

    def test_box_smoothing_never_discards_newly_detected_sides(self):
        frame = np.zeros((640, 420, 3), np.uint8)
        detector = Mock()
        tracker = PhoneTracker(detector)
        for left, right in [(60, 360), (45, 370), (80, 389), (43, 361)]:
            detector.locate.return_value = np.array([left, 0, right, 640])
            box, _ = tracker.locate(frame)
            self.assertLessEqual(box[0], left)
            self.assertGreaterEqual(box[2], right)

    def test_edge_warning_has_a_release_margin_and_resets_on_loss(self):
        self.assertEqual(_frame_edge([2, 0, 560, 1000], 864), "left")
        self.assertEqual(_frame_edge([300, 0, 864, 1000], 864), "right")
        self.assertEqual(_frame_edge([300, 0, 849, 1000], 864, "right"), "right")
        self.assertEqual(_frame_edge([300, 0, 830, 1000], 864, "right"), "")
        self.assertEqual(_frame_edge(None, 864, "left"), "")

    def test_both_signs_straighten_phone_edges(self):
        for degrees in (4, -6):
            with self.subTest(degrees=degrees):
                roi = tilted_phone(degrees)
                level = estimate_level(roi)
                self.assertIsNotNone(level)
                self.assertAlmostEqual(level.roll, degrees, delta=0.7)
                result = level_crop(roi, level)
                self.assertGreater(result.shape[1], roi.shape[1])
                h, w = result.shape[:2]
                for y in (h // 2 - 270, h // 2, h // 2 + 270):
                    pixels = result[y].astype(int)
                    phone = np.flatnonzero(pixels[:, 1] - pixels[:, 0] > 80)
                    self.assertAlmostEqual(phone[0], w / 2 - 136, delta=5)
                    self.assertAlmostEqual(phone[-1], w / 2 + 136, delta=5)

    def test_opposite_top_and_bottom_slopes_are_both_corrected(self):
        roi = np.full((581, 279, 3), 24, np.uint8)
        corners = np.array([[3, 10], [275, 3], [275, 577], [3, 570]], dtype=np.int32)
        cv2.fillConvexPoly(roi, corners, (85, 234, 132), cv2.LINE_AA)
        level = estimate_level(roi)
        self.assertIsNotNone(level)
        self.assertAlmostEqual(level.skew, 3, delta=0.8)
        result = level_crop(roi, level).astype(int)
        phone = result[:, 25:-25, 1] - result[:, 25:-25, 0] > 80
        self.assertTrue(phone.any(axis=0).all())
        for edge in (phone, phone[::-1]):
            y = edge.argmax(axis=0)
            slope = np.polyfit(np.arange(len(y)), y, 1)[0]
            self.assertLess(abs(np.degrees(np.arctan(slope))), 0.7)

    def test_blank_interior_lines_and_excessive_roll_are_rejected(self):
        blank = np.zeros((600, 320, 3), np.uint8)
        self.assertIsNone(estimate_level(blank))
        for x in (128, 192):
            cv2.line(blank, (x + 18, 20), (x - 18, 580), (255, 255, 255), 3)
        self.assertIsNone(estimate_level(blank))
        self.assertIsNone(estimate_level(tilted_phone(18)))

    def test_rotation_never_samples_outside_crop_or_wraps_corners(self):
        frame = np.full((700, 420, 3), (0, 255, 0), np.uint8)
        roi = frame[50:-50, 50:-50]
        roi[:] = (10, 10, 220)
        result = level_crop(roi, Level(6))
        self.assertGreater(result.shape[1], roi.shape[1])
        self.assertEqual(result.dtype, roi.dtype)
        np.testing.assert_array_equal(result[300, 160], (10, 10, 220))
        corners = result[[0, 0, -1, -1], [0, -1, 0, -1]]
        self.assertTrue(np.all(corners == corners[0]))
        self.assertLess(np.ptp(corners[0]), 32)
        self.assertLess(np.max(result[..., 1].astype(int) - result[..., 0]), 32)
