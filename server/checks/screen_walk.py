"""Exercise Qt phone guidance with dated, checksum-pinned public screenshots."""

import argparse
import hashlib
import json
import os
import re
import tempfile
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import cv2
import numpy as np
from dotenv import dotenv_values
from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QFont
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QAbstractButton, QApplication, QLabel

from checks.live_ai import Audit, emit
from tele.controller import Controller
from tele.services import Services
from tele.services.assistant import CONFIDENCE_FLOOR
from tele.services.common import stream_response
from tele.ui import Window
from tele.ui.widgets import SourceCard
from tele.vision import WIDTH, HEIGHT, grid_shape, guidance_mark, phone_view


@dataclass(frozen=True)
class Case:
    name: str
    group: str
    question: str
    target: tuple | None
    image: np.ndarray
    crop: tuple
    previous: tuple = ()


def read_cases(manifest):
    entries = json.loads(manifest.read_text("utf-8"))
    if any("screen" in item for item in entries):
        screens = {item["id"]: item for name in ("apps", "systems")
                   for item in json.loads(manifest.with_name(name + ".json").read_text("utf-8"))}
        entries = [{**screens[entry["screen"]], **entry} for entry in entries]
    return entries


def public_cases(manifest, images=None):
    folder = images or manifest.parent
    seen = set()
    for data in read_cases(manifest):
        name = data["id"]
        path = folder / data["file"]
        if not re.fullmatch(r"[a-z]+[0-9]+", name) or path.resolve().parent != folder.resolve():
            raise ValueError("Invalid public fixture path")
        published = date.fromisoformat(data["date"])
        if not date(2026, 6, 1) < published <= date.today() or not data["url"].startswith("https://"):
            raise ValueError(f"Check publication and source for {name}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != data["sha256"]:
            raise ValueError(f"Check image file for {name}")
        key = (data["sha256"], *data["crop"])
        if key in seen:
            raise ValueError(f"Repeated image region for {name}")
        seen.add(key)
        image = cv2.imread(str(path))
        if image is None:
            raise ValueError(f"Cannot decode {name}")
        h, w = image.shape[:2]
        l, t, r, b = data["crop"]
        target = data["target"]
        x, y, x2, y2 = target or data["crop"]
        if not (0 <= l <= x < x2 <= r <= w and 0 <= t <= y < y2 <= b <= h):
            raise ValueError(f"Invalid bounds for {name}")
        yield Case(name, data["group"], data["question"], tuple(target) if target else None,
                   image, tuple(data["crop"]), tuple(data.get("previous", ())))


def score(case, shape, cell, mark, bounds):
    if not case.target:
        return {"expected": "", "center_hit": not cell, "overlap": None, "hit": not cell}
    l, t, r, b = case.crop
    x1, y1, x2, y2 = case.target
    w, h = (r - l) / shape[0], (b - t) / shape[1]
    col = int(((x1 + x2) / 2 - l) / w)
    row = int(((y1 + y2) / 2 - t) / h)
    expected = chr(col + 65) + str(row + 1)
    if mark and mark["type"] == "point":
        left, top, width, height = bounds
        px = (mark["x"] * WIDTH - left) / width
        py = (mark["y"] * HEIGHT - top) / height
        x, y = l + px * (r - l), t + py * (b - t)
        dx = (x - (x1 + x2) / 2) * width / (r - l)
        dy = (y - (y1 + y2) / 2) * height / (b - t)
        center = dx * dx + dy * dy <= mark["radius"] ** 2
        return {"expected": expected, "center_hit": center, "overlap": None,
                "hit": center or (x1 <= x < x2 and y1 <= y < y2)}
    overlap = 0.
    if cell:
        x = l + (ord(cell[0]) - 65) * w
        y = t + (int(cell[1:]) - 1) * h
        # 긴 행은 오른쪽 화살표도 유효해요. 작은 쪽 면적 기준으로 겹친 비율을 따로 기록해요.
        area = max(0, min(x2, x + w) - max(x1, x)) * max(0, min(y2, y + h) - max(y1, y))
        overlap = area / min(w * h, (x2 - x1) * (y2 - y1))
    return {"expected": expected, "center_hit": cell == expected, "overlap": round(overlap, 3),
            "hit": cell == expected or overlap >= .5}


class StillCamera:
    def __init__(self, view):
        self.view = view
        self.latest = view.frame
        self.mark = None

    def snapshot(self):
        return self.view

    def apply_mark(self, mark, revision):
        if revision != self.view.revision:
            return False
        self.mark = mark
        return True

    def close(self):
        pass


def wait_for(condition, timeout=5):
    end = time.monotonic() + timeout
    while not condition():
        if time.monotonic() >= end:
            raise TimeoutError("Qt workflow did not reach the expected state")
        QTest.qWait(30)


def run_case(case, view, win, backend, output, index, total, hold, baseline, deep, policy):
    audit = Audit(deep)
    events = []
    observe = lambda name, data: events.append((name, data))
    backend.changed.connect(observe)
    backend.services.env["TELE_MOCK_TRANSCRIPT"] = case.question

    def tap(name):
        QTest.qWait(60)
        button = win.page.findChild(QAbstractButton, name)
        if not button or not button.isVisible() or not button.isEnabled():
            raise RuntimeError(f"Control unavailable: {name}")
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        QApplication.processEvents()

    with patch("tele.controller.Camera", return_value=StillCamera(view)):
        tap("assist")
    for label in win.page.findChildren(QLabel):
        if label.text() == "장치 모의 입력":
            label.setText(f"{case.name}  {index}/{total}")
    wait_for(lambda: win.phone_visible)
    if deep:
        tap("deep")
        if not win.deep.isChecked():
            raise RuntimeError("Deep thinking was not selected")
    if case.previous:
        backend.messages = [dict(role=k, content=v) for k, v in zip(("user", "assistant"), case.previous)]
        win._bubble("나", case.previous[0], own=True)
        win._bubble("AI", case.previous[1])
        win.can_review = True
        win._sync()
    if case.group == "done":
        control = "했어요"
    else:
        tap("record")
        tap("record")
        wait_for(lambda: bool(win.transcript))
        control = "send"

    def compare_low(env, payload, on_event, **kwargs):
        # 대조군은 실제 전송 직전에 추론 강도만 바꿔요.
        audit.current["effort"] = "low"
        return stream_response(env, {**payload, "reasoning": {"effort": "low"}}, on_event, **kwargs)

    original_ask = backend.services.ask

    def ask(mode, history, **kwargs):
        kwargs["web_required"] = policy == "always"
        return original_ask(mode, history, **kwargs)

    floor = 0. if policy == "never" else CONFIDENCE_FLOOR
    start = time.monotonic()
    with (patch("requests.request", audit.http), patch("tele.services.assistant.stream_response", audit.stream),
          patch.object(backend.services, "ask", ask), patch("tele.services.assistant.CONFIDENCE_FLOOR", floor),
          patch("checks.live_ai.stream_response", compare_low if baseline else stream_response)):
        tap(control)
        wait_for(lambda: any(k in ("error", "reply") for k, _ in events), 390 if deep else 210)
    seconds = round(time.monotonic() - start, 2)
    kind, data = next(x for x in events if x[0] in ("reply", "error"))
    QTest.qWait(240)
    cell = data.get("cell", "")
    shape = grid_shape(view.phone)
    mark = guidance_mark(data, shape, view.bounds)
    outcome = score(case, shape, cell, mark, view.bounds)
    refs = data.get("sources", [])
    confidence = data.get("confidence")
    needs_web = policy == "always" or (confidence is not None and confidence < floor)
    count = audit.totals["responses"]
    route = (bool(refs) == bool(audit.current.get("web_ok")) == needs_web and
             count == 1 + int(needs_web and policy != "always"))
    ok = bool(kind == "reply" and route and audit.current.get("images") == 2)
    render = (win.size() == QSize(720, 1280) and win.pending is None and
              backend.camera.mark == mark and
              len(win.feed.findChildren(SourceCard)) == len(refs))
    if not win.grab().save(str(output / (case.name + ".png"))):
        raise OSError("Unable to save QA capture")
    meta = dict(audit.current)
    meta.update(tokens_in=audit.totals["responses_input_tokens"], cached=audit.totals["cached_input_tokens"],
                tokens_out=audit.totals["responses_output_tokens"])
    result = dict(case=case.name, group=case.group, grid=shape, cell=cell, **outcome,
                  confidence=confidence, policy=policy, requests=count,
                  question_mark="?" in data.get("text", "") or "？" in data.get("text", ""),
                  mode=data.get("mode"), vertex=data.get("vertex"), color=data.get("color"),
                  opacity=data.get("opacity"),
                  seconds=seconds, success=ok, render=render, passed=bool(ok and outcome["hit"] and render),
                  calls=audit.totals["web_calls"], domains=[urlsplit(s["url"]).hostname for s in refs],
                  partials=sum(k == "partial" for k, _ in events), **meta)
    emit(**result)
    QTest.qWait(hold)
    backend.changed.disconnect(observe)
    tap("home")
    if audit.halt:
        raise RuntimeError("API run stopped. Review the last response before continuing.")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("output", type=Path)
    parser.add_argument("--manifest", type=Path, required=True, help="Manifest beside public screenshots")
    parser.add_argument("--images", type=Path, help="Override the directory containing the original files")
    parser.add_argument("--only", nargs="+")
    parser.add_argument("--hold", type=int, default=950)
    parser.add_argument("--live", action="store_true", help="Use paid API calls and save test captures")
    parser.add_argument("--display", action="store_true", help="Show on the Pi instead of offscreen")
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument("--baseline", action="store_true", help="Control run with low reasoning only")
    profile.add_argument("--deep", action="store_true", help="Tap Deep thinking for each question")
    parser.add_argument("--policy", choices=("auto", "always", "never"), default="auto")
    parser.add_argument("--wait", action="store_true", help="Wait for a tap on the support menu to begin")
    args = parser.parse_args()
    os.umask(0o077)
    cases = public_cases(args.manifest, args.images)
    names = [c.name for c in cases]
    if len(set(names)) != len(names) or (args.only and set(args.only) - set(names)):
        raise ValueError("Check case names")
    if args.only:
        names = [n for n in names if n in args.only]
    if not args.live:
        emit(cases=len(names), live=False)
        return
    key = dotenv_values(".env", interpolate=False).get("OPENAI_API_KEY")
    if not key:
        raise ValueError("Missing API key")
    args.output.mkdir(mode=0o700)
    if not args.display:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication([])
    app.setFont(QFont("Noto Sans CJK KR"))
    with tempfile.TemporaryDirectory() as tmp:
        service = Services(dict(TELE_MOCK_AUDIO="1", TELE_MOCK_CAMERA="1", OPENAI_API_KEY=key))
        backend = Controller(Path(tmp) / "walk.sqlite3", service)
        backend.action("settings", {"theme": "dark"})
        # 시험 이력과 추가 요약 요청은 남기지 않아요.
        backend._store = lambda *args: None
        win = Window(backend, QSize(720, 1280))
        win.showFullScreen() if args.display else win.show()
        QTest.qWait(300)
        if args.wait:
            emit(ready=True, cases=len(names))
            wait_for(lambda: win.mode == "assist", 900)
            win._home()
            QTest.qWait(160)
        passed = 0
        cases = public_cases(args.manifest, args.images)
        for case in cases:
            if case.name not in names:
                continue
            emit(start=case.name)
            view = phone_view(case.image, case.crop)
            result = run_case(case, view, win, backend, args.output, names.index(case.name) + 1,
                              len(names), args.hold, args.baseline, args.deep, args.policy)
            passed += int(result["passed"])
        emit(cases=len(names), passed=passed)
        win.close()
        backend.work.shutdown()
        backend.audio.shutdown()


if __name__ == "__main__":
    main()
