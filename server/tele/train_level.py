"""Fit a small two-output network to projected phone edges. No camera data is used."""

import os
import tempfile
from pathlib import Path

import cv2
import numpy as np

MODEL = Path(__file__).resolve().parents[1] / "models" / "level-v1.xml"
LAYERS = (12, 16, 2)


def samples(count, seed):
    rng = np.random.default_rng(seed)
    shape = (count, 1, 1)
    width = rng.uniform(.36, .64, shape)
    roll = rng.uniform(-9, 9, shape)
    skew = rng.uniform(-4.8, 4.8, shape)
    skew[rng.random(shape) < .20] = 0
    tilt = np.deg2rad(roll)
    u, v = np.cos(tilt), np.sin(tilt)
    # 위·아래·왼쪽·오른쪽에 놓인 선분을 무작위 카메라 각도로 투영해요.
    side = np.array([-1, 1, -1, 1])[None, :, None]
    vertical = np.array([False, False, True, True])[None, :, None]
    offset = side * (.5 - rng.uniform(0, 1, (count, 4, 1)) * np.where(vertical, .24, .16))
    along = np.array([-.33, .33]) + rng.uniform(-.1, .1, (count, 4, 2))
    x, y = width * np.where(vertical, offset, along), np.where(vertical, along, offset)
    a, b = u * x - v * y, v * x + u * y
    depth = 1 - np.tan(np.deg2rad(skew)) * a - rng.uniform(-.02, .02, shape) * b
    x = a / depth + rng.normal(0, .00035, a.shape)
    y = b / depth + rng.normal(0, .00035, b.shape)
    dx, dy = np.diff(x), np.diff(y)
    pos = np.where(vertical, (x - y * dx / dy) / width, y - x * dy / dx).mean(axis=2)
    direction = (np.where(vertical, -dx, dy) / np.hypot(dx, dy))[:, :, 0]
    visible = rng.random((count, 4)) > .45
    horizontal = rng.random(count) < .78
    visible[horizontal, :2] = True
    visible[~horizontal, :2] = False
    visible[~horizontal, 2:] = True
    # 가로선 쌍이 없으면 원근을 추측하지 않게 훈련해요.
    skew[~horizontal] = 0
    inputs = np.stack((visible, pos * visible, direction * visible), axis=-1)
    return inputs.reshape(count, -1).astype(np.float32), np.column_stack(
        (roll.ravel(), skew.ravel())
    ).astype(np.float32)


def train():
    cv2.setRNGSeed(4701)
    inputs, labels = samples(4096, 4701)
    model = cv2.ml.ANN_MLP_create()
    model.setLayerSizes(np.array(LAYERS, np.int32))
    model.setActivationFunction(cv2.ml.ANN_MLP_SIGMOID_SYM)
    model.setTrainMethod(cv2.ml.ANN_MLP_RPROP, .01, 1e-7)
    model.setTermCriteria((cv2.TERM_CRITERIA_MAX_ITER, 600, 0))
    if not model.train(inputs, cv2.ml.ROW_SAMPLE, labels):
        raise RuntimeError("Could not train phone leveling network")
    return model


def validate(model):
    inputs, labels = samples(2048, 4729)
    predictions = model.predict(inputs)[1]
    return np.mean(np.abs(predictions - labels), axis=0)


def install(path=MODEL):
    model = train()
    error = validate(model)
    if not np.all(error < [.4, .65]):
        raise RuntimeError(f"Level model failed validation: {error}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".xml", delete=False) as f:
        tmp = Path(f.name)
    try:
        model.save(str(tmp))
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return error


if __name__ == "__main__":
    roll, skew = install()
    print(f"Validation MAE (degrees)  roll {roll:.3f}  skew {skew:.3f}")
