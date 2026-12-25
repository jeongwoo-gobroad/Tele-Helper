"""Manual margins in percent, clockwise rotation in degrees."""

import json
from typing import NamedTuple


class Framing(NamedTuple):
    left: int = 0
    right: int = 0
    top: int = 0
    bottom: int = 0
    angle: int = 0

    @classmethod
    def read(cls, value):
        try:
            items = json.loads(value) if isinstance(value, str) else value
            if not isinstance(items, (tuple, list)) or len(items) != 5 or any(type(x) is not int for x in items):
                return None
            frame = cls(*items)
            if (min(frame[:4]) < 0 or frame.left + frame.right > 80
                    or frame.top + frame.bottom > 80 or abs(frame.angle) > 180):
                return None
            return frame
        except (ValueError, RecursionError):
            return None

    def apply(self, image):
        import cv2
        import math
        import numpy as np

        h, w = image.shape[:2]
        y, x = round(h * self.top / 100), round(w * self.left / 100)
        cropped = image[y:max(y + 1, h - round(h * self.bottom / 100)),
                        x:max(x + 1, w - round(w * self.right / 100))]
        if not self.angle:
            return cropped
        if self.angle % 90 == 0:
            return np.ascontiguousarray(np.rot90(cropped, -self.angle // 90))
        # 잘라 낸 바깥쪽이 다시 보이지 않게 선택한 영역만 회전해요.
        h, w = cropped.shape[:2]
        matrix = cv2.getRotationMatrix2D(((w - 1) / 2, (h - 1) / 2), -self.angle, 1)
        a, b = abs(matrix[0, 0]), abs(matrix[0, 1])
        width, height = math.ceil(a * w + b * h), math.ceil(a * h + b * w)
        matrix[:, 2] += ((width - w) / 2, (height - h) / 2)
        return cv2.warpAffine(cropped.copy(), matrix, (width, height), borderValue=(35, 35, 35))
