"""Camera mode negotiation without libcamera, a physical sensor or live images."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call

import numpy as np
from tele.vision import Detector, _configure_camera


class CameraModeTests(unittest.TestCase):
    def test_small_side_overrun_is_clipped_but_missing_phone_is_rejected(self):
        detector = Detector.__new__(Detector)
        detector.net = Mock()
        pred = np.zeros((1, 84, 1), dtype=np.float32)
        detector.net.forward.return_value = pred
        frame = np.zeros((1536, 864, 3), dtype=np.uint8)
        for left, right, confidence, expected in (
            (-3, 485, .69, (0, 485)), (380, 866, .30, (380, 864)),
            (-25, 485, .90, None), (380, 900, .90, None), (-1, 490, .18, None),
        ):
            with self.subTest(left=left, right=right, confidence=confidence):
                pred[0, 71, 0] = confidence
                pred[0, :4, 0] = np.array([left, 190, right, 1270]) * (640 / 1536) + [140, 0, 140, 0]
                result = detector._detect(frame, 640)
                if expected is None:
                    self.assertIsNone(result)
                else:
                    np.testing.assert_allclose(result[[0, 2]], expected, atol=.001)

    def configure(self, model, modes, available):
        camera = Mock(camera_properties={"Model": model}, sensor_modes=modes,
                      camera_controls=dict.fromkeys(available))
        controls = SimpleNamespace(AfModeEnum=SimpleNamespace(Continuous=2),
                                   AfRangeEnum=SimpleNamespace(Macro=1))
        _configure_camera(camera, controls)
        camera.configure.assert_called_once_with(camera.create_video_configuration.return_value)
        config = camera.create_video_configuration.call_args.kwargs
        self.assertEqual(config["main"], {"size": (1536, 864), "format": "RGB888"})
        self.assertEqual(config["buffer_count"], 3)
        return config

    def test_module_3_uses_full_field_and_continuous_near_focus(self):
        modes = [{"size": (1536, 864), "bit_depth": 10}, {"size": (2304, 1296), "bit_depth": 10}]
        for model in ("imx708", "imx708_wide"):
            with self.subTest(model=model):
                config = self.configure(model, modes, ["AfMode", "AfRange"])
                self.assertEqual(config["sensor"], {"output_size": (2304, 1296), "bit_depth": 10})
                self.assertEqual(config["controls"], {"AfMode": 2, "AfRange": 1})

    def test_fixed_focus_sensor_keeps_defaults(self):
        config = self.configure("imx219", None, [])
        self.assertNotIn("sensor", config)
        self.assertNotIn("controls", config)

    def test_missing_mode_or_range_does_not_force_unsupported_settings(self):
        modes = [{"size": (1536, 864), "bit_depth": 10}, {"size": (2304, 1296), "bit_depth": 12}]
        config = self.configure("imx708", modes, ["AfMode"])
        self.assertNotIn("sensor", config)
        self.assertEqual(config["controls"], {"AfMode": 2})

    def test_detector_stops_at_first_valid_scale(self):
        frame = object()
        box = np.array([100, 120, 764, 1416])
        for index in range(4):
            detector = Detector.__new__(Detector)
            detector._detect = Mock(side_effect=[None] * index + [box])
            self.assertIs(detector.locate(frame), box if index < 3 else None)
            sizes = (640, 448, 224)[:index + 1]
            self.assertEqual(detector._detect.call_args_list, [call(frame, size) for size in sizes])
