"""Estimate the orientation of a phone using only its detected crop."""

from functools import lru_cache
from math import cos, hypot, radians, sin, tan
from typing import NamedTuple

import cv2
import numpy as np

from .train_level import LAYERS, MODEL


class Level(NamedTuple):
    roll: float = 0.0
    skew: float = 0.0


@lru_cache(maxsize=1)
def _network():
    if not MODEL.is_file():
        return None
    try:
        model = cv2.ml.ANN_MLP_load(str(MODEL))
        if model.isTrained() and tuple(model.getLayerSizes().ravel()) == LAYERS:
            return model
    except (cv2.error, SystemError, OSError):
        pass
    return None


def _edge(lines):
    if not lines:
        return None
    # 테두리가 두 겹으로 잡힐 때는 가장 긴 선과 방향이 비슷한 것만 모아요.
    main = max(lines)[2]
    group = [(pos - .5, direction) for _, pos, direction in lines if abs(direction - main) < .012]
    return np.median(group, axis=0)


def _features(roi):
    h, w = roi.shape[:2]
    if min(h, w) < 64:
        return None
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    if h > 640:
        gray = cv2.resize(gray, (round(w * 640 / h), 640), interpolation=cv2.INTER_AREA)
    h, w = gray.shape
    lines = cv2.createLineSegmentDetector(cv2.LSD_REFINE_STD).detect(gray)[0]
    if lines is None:
        return None

    top, bottom, left, right = [], [], [], []
    for x, y, u, v in lines.reshape(-1, 4):
        dx, dy = u - x, v - y
        if abs(dx) >= .40 * w and abs(dy) < .20 * abs(dx):
            direction = (dy if dx > 0 else -dy) / hypot(dx, dy)
            pos = ((y + v) / 2 - (x + u - w) / 2 * dy / dx) / h
            if min(pos, 1 - pos) < .16:
                (top if pos < .5 else bottom).append((abs(dx) / w, pos, direction))
        elif abs(dy) >= .30 * h and abs(dx) < .20 * abs(dy):
            direction = (-dx if dy > 0 else dx) / hypot(dx, dy)
            pos = ((x + u) / 2 - (y + v - h) / 2 * dx / dy) / w
            if min(pos, 1 - pos) < .24:
                (left if pos < .5 else right).append((abs(dy) / h, pos, direction))

    top, bottom, left, right = map(_edge, (top, bottom, left, right))
    if top is not None and bottom is not None:
        if abs(top[1] - bottom[1]) > .09:
            return None
        # 화면 안의 기울어진 선이 실제 양쪽 테두리와 충돌하면 건너뛰어요.
        if (left is not None and right is not None
                and abs((top[1] + bottom[1] - left[1] - right[1]) / 2) > .052):
            return None
    elif left is not None and right is not None and abs(left[1] - right[1]) < .035:
        top = bottom = None
    else:
        return None
    # 네 변마다 검출 여부, 중심으로부터의 거리, 선분의 방향을 전달해요.
    return np.array([(1, *edge) if edge is not None else (0, 0, 0)
                     for edge in (top, bottom, left, right)], np.float32).reshape(1, 12)


def estimate_level(roi):
    model = _network()
    if model is None:
        return None
    try:
        features = _features(roi)
        if features is None:
            return None
        roll, skew = map(float, model.predict(features)[1][0])
    except cv2.error:
        return None
    if not (abs(roll) <= 9 and abs(skew) <= 5):
        return None
    return Level(roll if abs(roll) >= .2 else 0, skew if abs(skew) >= .5 else 0)


def level_crop(roi, level):
    if not level.roll and not level.skew:
        return roi
    h, w = roi.shape[:2]
    x, y = (w - 1) / 2, (h - 1) / 2
    angle = radians(level.roll)
    c, s = cos(angle), sin(angle)
    # 가로선의 기울기 차이를 좌우 배율로 보정하고 회전까지 한 번에 적용해요.
    center = np.array([[1, 0, -x], [0, 1, -y], [0, 0, 1]])
    adjust = np.array([[c, s, 0], [-s, c, 0], [tan(radians(level.skew)) / h, 0, 1]])
    transform = adjust @ center
    corners = np.float64([[[0, 0], [w - 1, 0], [0, h - 1], [w - 1, h - 1]]])
    try:
        # 보정 뒤 네 모서리가 모두 들어가도록 바탕만 넓혀요. 원본은 축소하지 않아요.
        projected = cv2.perspectiveTransform(corners, transform)[0]
        low = projected.min(axis=0)
        width, height = np.ceil(projected.max(axis=0) - low).astype(int) + 3
        shift = np.eye(3)
        shift[:2, 2] = 1 - low
        return cv2.warpPerspective(roi, shift @ transform, (int(width), int(height)),
                                   borderMode=cv2.BORDER_CONSTANT, borderValue=(240, 235, 228))
    except cv2.error:
        return roi
