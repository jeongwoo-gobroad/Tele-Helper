"""Camera, on-device phone detection and a common coordinate system for both guides."""

import hashlib
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

import cv2
import numpy as np

from .guidance import COLORS, VERTICES
from .leveling import Level, estimate_level, level_crop
from .services import ServiceError

MODEL = Path(__file__).resolve().parents[1] / "models/yolo9_t.onnx"
DIGEST = "628cc6f139903089e49ef84955b1b343c459cc1a2baf431a950bf98b070c733a"
MODEL_URL = "https://huggingface.co/LibreYOLO/libreyolo-web/resolve/4421dab86a8a00005a8ed349cf388234f5e3c4b1/yolo9_t.onnx"
WIDTH, HEIGHT = 480, 960
ALIGN = "휴대전화를 거치대 가운데에 놓고 다시 시도해 주세요."


def mock_camera():
    from PIL import Image, ImageDraw, ImageFont

    # 설계의 122.31 × 212.45 mm 촬영 범위 안에 83 × 168 mm 폰을 놓아요.
    image = Image.new("RGB", (734, 1274), "#cad3dc")
    draw = ImageDraw.Draw(image)
    box = (118, 133, 616, 1141)
    draw.rounded_rectangle(box, 58, "#182236", "#78818e", 5)
    draw.rounded_rectangle((133, 151, 601, 1123), 44, "#f3f7ff")
    draw.rounded_rectangle((328, 160, 406, 179), 10, "#172036")
    candidates = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "C:/Windows/Fonts/malgun.ttf",
    ]
    family = next((p for p in candidates if Path(p).exists()), None)

    def label(x, y, text, size, color="#1c304d"):
        font = (
            ImageFont.truetype(family, size, index=int(family.endswith(".ttc")))
            if family
            else ImageFont.load_default()
        )
        draw.text((x, y), text, font=font, fill=color, anchor="mm")

    label(367, 280, "10:08", 74)
    label(367, 356, "연습용 휴대전화", 25, "#2458a7")
    apps = [
        ("전화", "#219263"),
        ("메시지", "#3271dd"),
        ("사진", "#c14d77"),
        ("설정", "#657897"),
        ("시계", "#185987"),
        ("지도", "#358e97"),
        ("날씨", "#408ace"),
        ("연락처", "#b65d22"),
        ("메모", "#ac7214"),
    ]
    for i, (name, color) in enumerate(apps):
        x, y = 197 + 170 * (i % 3), 450 + 210 * (i // 3)
        draw.rounded_rectangle((x - 48, y - 48, x + 48, y + 48), 26, color)
        if i == 2:
            draw.ellipse((x + 7, y - 28, x + 22, y - 13), fill="white")
            draw.polygon(
                [
                    (x - 31, y + 21),
                    (x - 7, y - 11),
                    (x + 5, y + 3),
                    (x + 17, y - 5),
                    (x + 32, y + 21),
                ],
                fill="white",
            )
        elif i == 1:
            draw.rounded_rectangle((x - 28, y - 21, x + 28, y + 17), 10, "white")
            draw.polygon(
                [(x - 14, y + 15), (x - 14, y + 27), (x - 1, y + 15)], fill="white"
            )
        else:
            label(x, y - 1, name[0], 39, "white")
        label(x, y + 78, name, 26)
    draw.rounded_rectangle((292, 1084, 442, 1092), 4, "#36435b")
    return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR), box


class Detector:
    def __init__(self, path=MODEL):
        if hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST:
            raise ValueError("unexpected detector weights")
        self.net = cv2.dnn.readNetFromONNX(str(path))

    def locate(self, frame):
        # 가까운 거치대에서는 휴대전화가 프레임을 거의 채워요.
        for size in (640, 448, 224):
            box = self._detect(frame, size)
            if box is not None:
                return box
        return None

    def _detect(self, frame, size):
        h, w = frame.shape[:2]
        scale = size / max(h, w)
        rw, rh = round(w * scale), round(h * scale)
        x, y = (640 - rw) // 2, (640 - rh) // 2
        border = np.median(frame[:8, ::16], axis=(0, 1)) if size < 640 else 114
        canvas = np.full((640, 640, 3), border, np.uint8)
        canvas[y : y + rh, x : x + rw] = cv2.resize(
            frame, (rw, rh), interpolation=cv2.INTER_AREA
        )
        self.net.setInput(cv2.dnn.blobFromImage(canvas, 1 / 255, swapRB=True))
        pred = self.net.forward()[0]
        scores = pred[4 + 67]  # COCO cell phone
        for i in np.argsort(-scores)[:30]:
            if scores[i] < 0.25:
                break
            a, b, c, d = (pred[:4, i] - [x, y, x, y]) / scale
            # 테두리가 프레임 끝에 닿으면 예측 좌표가 몇 픽셀씩 음수가 될 수 있어요.
            if a < -w * .008 or c > w * 1.008:
                continue
            a, c = max(a, 0), min(c, w)
            if (
                0.34 < (c - a) / max(1, d - b) < 0.70
                and 0.52 * h < d - b < 0.99 * h
                and 0 <= a < w / 2 < c <= w
                and 0 <= b < h / 2 < d <= h
            ):
                return np.array([a, b, c, d])
        return None


class PhoneView(NamedTuple):
    frame: np.ndarray
    bounds: tuple[int, int, int, int]
    original: np.ndarray
    full_frame: bool = False
    revision: int = 0

    @property
    def phone(self):
        x, y, w, h = self.bounds
        return self.frame[y : y + h, x : x + w]

    def geometry(self):
        x, y, w, h = self.bounds
        return {
            "type": "grid", "x": x / WIDTH, "y": y / HEIGHT,
            "w": w / WIDTH, "h": h / HEIGHT, "columns": grid_shape(self.phone)[0],
        }


def phone_view(frame, box=None, level=None):
    if box is None:
        roi = frame
    else:
        x1, y1, x2, y2 = map(round, box)
        roi = frame[y1:y2, x1:x2]
    if roi.size == 0:
        raise ServiceError(ALIGN)
    # 전체 화면에는 직전에 검출한 전화기의 기울기를 적용하지 않아요.
    if box is not None and level is not None:
        roi = level_crop(roi, level)
    out = np.full((HEIGHT, WIDTH, 3), (240, 235, 228), np.uint8)
    scale = min((WIDTH - 24) / roi.shape[1], (HEIGHT - 48) / roi.shape[0])
    w, h = round(roi.shape[1] * scale), round(roi.shape[0] * scale)
    x, y = (WIDTH - w) // 2, (HEIGHT - h) // 2
    out[y : y + h, x : x + w] = cv2.resize(roi, (w, h), interpolation=cv2.INTER_AREA)
    return PhoneView(out, (x, y, w, h), roi.copy(), full_frame=box is None)


def crop(frame, box):
    return phone_view(frame, box).frame


def grid_shape(frame):
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 60, 140)
    density = cv2.countNonZero(edges) / edges.size
    cols = 8 if density > 0.065 else 4 if density > 0.018 else 2
    h, w = gray.shape
    # 여백을 뺀 전화기에서 칸의 너비에 가장 가까운 높이를 골라요.
    target = h * cols / w
    low = max(1, int(target))
    rows = min((low, low + 1), key=lambda n: abs(h / n - w / cols))
    return cols, rows


def guidance_images(frame, original=None):
    # 같은 시점의 사진 두 장이에요. 원본은 글자를 읽고 작은 격자 사진은 칸을 찾는 데 써요.
    raw = frame if original is None else original
    ok, encoded = cv2.imencode(".jpg", raw, [cv2.IMWRITE_JPEG_QUALITY, 95])
    if not ok:
        raise ServiceError(ALIGN)
    overlay, grid = grid_image(frame)
    return {"image": encoded.tobytes(), "overlay": overlay, "grid": grid}


def grid_image(frame):
    cols, rows = grid_shape(frame)
    layer = frame.copy()
    height, width = frame.shape[:2]
    for y in range(rows):
        for x in range(cols):
            a, b = round(x * width / cols), round(y * height / rows)
            end = (round((x + 1) * width / cols) - 1, round((y + 1) * height / rows) - 1)
            cv2.rectangle(layer, (a, b), end, (183, 82, 5), 1)
            cv2.rectangle(layer, (a + 1, b + 1), (a + 31, b + 18), (125, 48, 0), -1)
            cv2.putText(
                layer,
                chr(x + 65) + str(y + 1),
                (a + 3, b + 14),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.39,
                (255, 255, 255),
                1,
                cv2.LINE_AA,
            )
    for row in range(1, rows):
        for col in range(1, cols):
            dot = (round(col * width / cols), round(row * height / rows))
            cv2.circle(layer, dot, 3, (85, 27, 0), -1, cv2.LINE_AA)
            cv2.circle(layer, dot, 2, (0, 220, 255), -1, cv2.LINE_AA)
    return cv2.imencode(".jpg", layer, [cv2.IMWRITE_JPEG_QUALITY, 91])[1].tobytes(), (
        cols,
        rows,
    )


def cell_mark(cell, grid, bounds=(0, 0, WIDTH, HEIGHT)):
    if not cell:
        return None
    cols, rows = grid
    x, y = ord(cell[0]) - 65, int(cell[1:]) - 1
    if not (0 <= x < cols and 0 <= y < rows):
        return None
    left, top, w, h = bounds
    return dict(
        type="box", x=(left + x * w / cols) / WIDTH, y=(top + y * h / rows) / HEIGHT,
        w=w / cols / WIDTH, h=h / rows / HEIGHT,
    )


def guidance_mark(answer, grid, bounds):
    box = cell_mark(answer.get("cell"), grid, bounds)
    if not box or not answer.get("mode"):
        return box
    if answer["mode"] == "point":
        dx, dy = VERTICES[answer["vertex"]]
        size = min(box["w"] * WIDTH, box["h"] * HEIGHT)
        box = dict(type="point", x=box["x"] + dx * box["w"], y=box["y"] + dy * box["h"],
                   radius=round(max(14, min(42, size / 3))))
    return dict(box, color=answer["color"], opacity=answer["opacity"])


def _tinted(frame, mark, x, y):
    layer = frame.copy()
    color = COLORS[mark["color"]]
    point = mark["type"] == "point"
    if point:
        shape, extent = cv2.circle, mark["radius"]
    else:
        shape = cv2.rectangle
        extent = (round((mark["x"] + mark["w"]) * WIDTH), round((mark["y"] + mark["h"]) * HEIGHT))
    shape(layer, (x, y), extent, color, -1, cv2.LINE_AA)
    alpha = mark["opacity"] / 100
    result = cv2.addWeighted(layer, alpha, frame, 1 - alpha, 0)
    # 밝은 화면과 어두운 화면 양쪽에서 윤곽이 남게 해요.
    for ink, stroke in [((255, 255, 255), 8), (color, 5)]:
        shape(result, (x, y), extent, ink, stroke, cv2.LINE_AA)
    return result


def annotated(frame, mark):
    if not mark:
        return frame
    x, y = round(WIDTH * mark["x"]), round(HEIGHT * mark["y"])
    if "opacity" in mark:
        return _tinted(frame, mark, x, y)
    image = frame.copy()
    for color, stroke in [((255, 255, 255), 12), ((32, 52, 240), 7)]:
        if mark["type"] == "point":
            cv2.circle(image, (x, y), 30, color, stroke, cv2.LINE_AA)
        else:
            end = (
                min(WIDTH - 4, x + round(WIDTH * mark["w"])),
                min(HEIGHT - 4, y + round(HEIGHT * mark["h"])),
            )
            cv2.rectangle(
                image, (max(4, x), max(4, y)), end, color, stroke, cv2.LINE_AA
            )
    return image


def _configure_camera(camera, controls):
    options = {"main": {"size": (1536, 864), "format": "RGB888"}, "buffer_count": 3}
    model = camera.camera_properties.get("Model", "").lower()
    # IMX708에서 출력과 같은 센서 모드를 고르면 거치대 양옆이 잘려요.
    if model.startswith("imx708") and any(
        mode["size"] == (2304, 1296) and mode["bit_depth"] == 10
        for mode in camera.sensor_modes
    ):
        options["sensor"] = {"output_size": (2304, 1296), "bit_depth": 10}
    if "AfMode" in camera.camera_controls:
        focus = {"AfMode": controls.AfModeEnum.Continuous}
        if "AfRange" in camera.camera_controls:
            focus["AfRange"] = controls.AfRangeEnum.Macro
        options["controls"] = focus
    camera.configure(camera.create_video_configuration(**options))


def _orient(frame, rotation):
    turn = {90: cv2.ROTATE_90_CLOCKWISE, 270: cv2.ROTATE_90_COUNTERCLOCKWISE, 180: cv2.ROTATE_180}
    return cv2.rotate(frame, turn[rotation]) if rotation in turn else frame


def _frame_edge(box, width, previous=""):
    if box is None:
        return ""
    # 테두리가 조금 흔들려도 안내가 깜빡이지 않게 해제할 때는 여유를 둬요.
    for side, gap in (("left", box[0]), ("right", width - box[2])):
        if gap <= width * (.03 if side == previous else .01):
            return side
    return ""


class PhoneTracker:
    def __init__(self, detector=None):
        self.detector = detector
        self.box = self.level = None

    def locate(self, frame):
        if self.detector is None:
            self.detector = Detector()
        box = self.detector.locate(frame)
        if box is None:
            self.box = self.level = None
            return None
        stable = self.box is not None and np.max(abs(box - self.box)) <= 40
        if stable:
            # 새로 보인 가장자리는 바로 포함하고, 상자가 줄어들 때만 천천히 따라가요.
            smooth = self.box * .65 + box * .35
            smooth[:2] = np.minimum(smooth[:2], box[:2])
            smooth[2:] = np.maximum(smooth[2:], box[2:])
            box = smooth
        x1, y1, x2, y2 = map(round, box)
        level = estimate_level(frame[y1:y2, x1:x2])
        # 작은 흔들림만 줄이고, 전화기를 돌리거나 다시 놓으면 새 예측을 즉시 써요.
        if (stable and level and self.level and abs(level.roll - self.level.roll) < 1
                and abs(level.skew - self.level.skew) < 1.5):
            level = Level(*(old * .6 + new * .4 for old, new in zip(self.level, level)))
        self.box, self.level = box, level
        return box, level or Level()


def _region_changed(previous, current):
    if previous is None or current is None:
        return previous is not current
    # 검출 상자가 흔들릴 때는 표시를 유지하고, 거의 겹치지 않을 때만 지워요.
    a, b, c, d = previous
    x, y, u, v = current
    overlap = max(0, min(c, u) - max(a, x)) * max(0, min(d, v) - max(b, y))
    union = (c - a) * (d - b) + (u - x) * (v - y) - overlap
    return overlap < .25 * union


class Camera:
    def __init__(self, mock, error):
        self.mock = mock
        self.error = error
        self.view = None
        self.edge = ""
        self.mark = None
        self._box = None
        self._lock = threading.Lock()
        self.closed = threading.Event()
        self._detector = ThreadPoolExecutor(max_workers=1)
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    @property
    def latest(self):
        view = self.view
        return view.frame if view is not None else None

    def _publish(self, frame, tracked):
        box, level = tracked if tracked is not None else (None, None)
        view = phone_view(frame, box, level)
        with self._lock:
            if self.closed.is_set():
                return
            revision = self.view.revision if self.view is not None else 0
            if self.view is not None and _region_changed(self._box, box):
                revision += 1
                self.mark = None
            self.edge = _frame_edge(box, frame.shape[1], self.edge)
            self._box = box
            self.view = view._replace(revision=revision)

    def apply_mark(self, mark, revision):
        # 답변이 도착하기 전에 전체 화면과 전화기 화면이 바뀌었을 수 있어요.
        with self._lock:
            if self.closed.is_set() or self.view is None or self.view.revision != revision:
                return False
            self.mark = mark
            return True

    def _clear(self):
        with self._lock:
            self.edge = ""
            self.view = self.mark = self._box = None

    def _run(self):
        camera = None
        try:
            if self.mock:
                frame, box = mock_camera()
                detected = Detector().locate(frame) if MODEL.exists() else None
                self._publish(frame, (box if detected is None else detected, None))
                return
            from libcamera import controls
            from picamera2 import Picamera2

            tracker = PhoneTracker()
            camera = Picamera2()
            _configure_camera(camera, controls)
            camera.start()
            rotation = int(os.getenv("TELE_ROTATION", "90"))
            tracked = None
            check = None
            while not self.closed.is_set():
                frame = _orient(camera.capture_array(), rotation)
                if tracker is not None and (check is None or check.done()):
                    if check is not None:
                        try:
                            tracked = check.result()
                        except (OSError, ValueError, cv2.error):
                            tracker = tracked = None
                            self.error("전화기 자동 인식을 사용할 수 없어 카메라 전체 화면을 보여 드려요.")
                    if tracker is not None:
                        check = self._detector.submit(tracker.locate, frame)
                self._publish(frame, tracked)
                self.closed.wait(0.035)
        except Exception:
            self._clear()
            if not self.closed.is_set():
                self.error("카메라 연결을 확인해 주세요.")
        finally:
            if camera:
                self._clear()
                camera.close()

    def snapshot(self):
        view = self.view
        if view is None:
            raise ServiceError(ALIGN)
        return view

    def close(self):
        self.closed.set()
        self._clear()
        self._detector.shutdown(wait=False, cancel_futures=True)
