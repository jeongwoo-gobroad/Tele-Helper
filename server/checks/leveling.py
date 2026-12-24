"""Benchmark leveling on synthetic phone crops in memory, without a camera or API."""

import argparse
import json
from itertools import product

import cv2
import numpy as np
from tele.leveling import estimate_level, level_crop
from tele.vision import mock_camera
from tqdm import tqdm

ANGLES = (0, -2, 2, -5, 5, -7, 7)


def _screen(rng, dark):
    h, w = 680, 324
    paper, ink = ((26, 35, 45), (227, 225, 220)) if dark else ((246, 249, 252), (44, 33, 27))
    image = np.full((h, w, 3), 12, np.uint8)
    image[10:-10, 9:-9] = paper
    cv2.putText(image, "12:30", (26, 56), cv2.FONT_HERSHEY_SIMPLEX, 1, ink, 2, cv2.LINE_AA)
    for y in range(100, h - 28, 56):
        color = tuple(map(int, rng.integers(50, 221, 3)))
        if dark:
            for x in range(42, w - 10, 60):
                cv2.rectangle(image, (x - 16, y - 16), (x + 16, y + 16), color, -1)
        else:
            cv2.circle(image, (38, y), 15, color, -1)
            cv2.putText(image, f"Item {rng.integers(1, 99)}", (74, y + 6),
                        cv2.FONT_HERSHEY_SIMPLEX, .58, ink, 1, cv2.LINE_AA)
    for y in (210, 434):
        cv2.line(image, (16, y), (w - 17, y + int(rng.integers(-18, 19))), ink, 2)
    return image


def _warp(image, roll, skew, rng):
    h, w = image.shape[:2]
    source = np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])
    quad = source - source.mean(axis=0)
    # 좌우 변 길이를 다르게 만든 뒤 네 꼭짓점을 회전해 실제로 기울어진 영상을 만들어요.
    lift = np.tan(np.radians(skew / 2)) * (w - 1) / 2
    quad[:, 1] += np.array([lift, -lift, lift, -lift])
    rotation = cv2.getRotationMatrix2D((0, 0), -roll, 1)
    quad = cv2.transform(quad[None], rotation)[0]
    pad = int(rng.integers(4, 14))
    quad += pad - quad.min(axis=0)
    size = tuple(map(int, np.ceil(quad.max(axis=0)) + pad + 1))
    matrix = cv2.getPerspectiveTransform(source, quad)
    shade = int(rng.integers(130, 225))
    roi = cv2.warpPerspective(image, matrix, size, borderValue=(shade,) * 3)
    roi = cv2.GaussianBlur(roi, (5, 5), rng.uniform(.3, 1.3))
    # 보정 전후의 위치를 잴 네 점은 모델에 보여 주지 않아요.
    dots = np.zeros_like(image)
    for x, y in (source * .84 + source.mean(axis=0) * .16).round().astype(int):
        cv2.circle(dots, (x, y), 5, (0, 255, 0), -1)
    marks = cv2.warpPerspective(dots, matrix, size)
    # skew는 화면의 세로 전체 높이당 각도 변화이므로 회전 뒤의 여백도 포함해요.
    target = skew * size[1] * np.cos(np.radians(roll)) / (h - 1)
    return roi, marks, target


def _angles(marks):
    h, w = marks.shape[:2]
    y, x = np.nonzero((marks[:, :, 1] > 150) & (marks[:, :, 0] < 80))
    points = []
    for bottom, right in product((False, True), repeat=2):
        keep = ((y >= h / 2) == bottom) & ((x >= w / 2) == right)
        if not keep.any():
            raise ValueError("A reference point was lost during leveling")
        points.append((x[keep].mean(), y[keep].mean()))
    tl, tr, bl, br = np.array(points)
    edges = np.array([tr - tl, br - bl, bl - tl, br - tr])
    return np.degrees(np.arctan2(edges[:, 1], edges[:, 0])) - [0, 0, 90, 90]


def _negatives():
    for shade in (0, 127, 255):
        blank = np.full((680, 324, 3), shade, np.uint8)
        yield "blank", blank
        lines = blank.copy()
        color = (255 if shade < 128 else 0,) * 3
        for x in (126, 192):
            cv2.line(lines, (x + 15, 50), (x - 15, 630), color, 3)
        for y in (190, 380):
            cv2.line(lines, (32, y), (292, y + 14), color, 2)
        yield "interior", lines


def benchmark(seed=4719, repeats=1):
    if repeats < 1:
        raise ValueError("repeats must be positive")
    rng = np.random.default_rng(seed)
    frame, (x1, y1, x2, y2) = mock_camera()
    mock = frame[y1:y2, x1:x2]
    kinds = ("mock", "bright", "dark")
    hits = dict.fromkeys(kinds, 0)
    errors, before, after = [], [], []
    cases = product(range(repeats), kinds, ANGLES, (-1, 0, 1))
    count = repeats * len(kinds) * len(ANGLES) * 3
    for _, kind, roll, sign in tqdm(cases, total=count, desc="수평 보정 검사", unit="건", disable=None):
        image = mock if kind == "mock" else _screen(rng, kind == "dark")
        roi, marks, skew = _warp(image, roll, sign * rng.uniform(.8, 3.5), rng)
        before.append(_angles(marks))
        level = estimate_level(roi)
        if level is None:
            # 미검출은 원본이 그대로 보이므로 보정 후 오차에도 그대로 넣어요.
            after.append(before[-1])
            continue
        hits[kind] += 1
        errors.append((level.roll - roll, level.skew - skew))
        after.append(_angles(level_crop(marks, level)))
    negatives = list(_negatives())
    false_hits = [name for name, image in negatives if estimate_level(image) is not None]

    def residual(angles):
        horizontal, vertical = np.abs(angles).reshape(-1, 2, 2).mean(axis=(0, 2))
        return {"horizontal": round(float(horizontal), 3), "vertical": round(float(vertical), 3)}

    return {
        "seed": seed, "cases": count, "accepted": len(errors),
        "coverage_pct": round(100 * len(errors) / count, 2), "accepted_by_kind": hits,
        "accepted_mae_deg": dict(zip(("roll", "skew"), np.abs(errors).mean(axis=0).round(3).tolist(),
                                     strict=True)) if errors else None,
        "all_before_mae_deg": residual(before), "all_after_mae_deg": residual(after),
        "negative_cases": len(negatives), "false_accepts": len(false_hits),
        "false_accepts_by_kind": {kind: false_hits.count(kind) for kind in ("blank", "interior")},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=4719)
    parser.add_argument("--repeats", type=int, default=1)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    print(json.dumps(benchmark(args.seed, args.repeats), allow_nan=False, indent=2))
