"""Run a paced hour of practice and five questions in a separate Qt window and DB."""

import argparse
import json
import os
import re
import tempfile
import time
from datetime import UTC, datetime
from difflib import SequenceMatcher
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from checks.day_samples import CHAT, PRACTICE
from checks.lesson_walk import SIZE, tap
from checks.screen_walk import StillCamera, public_cases, score, wait_for
from dotenv import dotenv_values
from PyQt6.QtGui import QFont
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QAbstractButton, QApplication
from tele.__main__ import prepare_audio_locale
from tele.controller import Controller
from tele.services import Services, common
from tele.services.voice import Voice, _wav
from tele.ui import Window
from tele.ui.widgets import Bubble, SourceCard
from tele.vision import grid_shape, phone_view
from tqdm import tqdm

SCREENS = ("kr06", "sysand11")
SESSIONS = [row[0] for row in PRACTICE] + ["chat1", "chat2", "chat3", *SCREENS]


class Meter:
    def __init__(self, log, live):
        self.log = log
        self.live = live
        self.session = "boot"
        self.step = "start"
        self.attempts = set()
        self.outstanding = False

    def write(self, event, **fields):
        now = datetime.now(UTC).isoformat(timespec="milliseconds")
        row = dict(utc=now, session=self.session, step=self.step, event=event, **fields)
        self.log.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.log.flush()

    def request(self, kind, payload, send):
        # 한 단계에서 전사와 답변은 각각 한 번만 보내고, 안내의 웹 재검토만 구분해요.
        key = self.session, self.step, kind
        model = payload["model"]
        if (not self.live or self.outstanding or key in self.attempts or
                model != ("gpt-transcribe" if kind == "stt" else "gpt-6-luna") or
                (self.session.startswith(("ja-", "en-")) and payload.get("tools"))):
            raise RuntimeError("Unexpected request")
        self.attempts.add(key)
        self.outstanding = True
        self.write("send", kind=kind, model=model, effort=payload.get("reasoning", {}).get("effort"))
        data = send()
        usage = data.get("usage") or {}
        actions = [o.get("action", {}).get("type") for o in data.get("output", [])
                   if o.get("type") == "web_search_call"]
        self.write("receipt", kind=kind, model=data.get("model", model), usage=usage, actions=actions)
        self.outstanding = False
        return data

    def post(self, env, path, **kwargs):
        kind = {"audio/transcriptions": "stt", "responses": "text"}[path]
        payload = kwargs["data" if kind == "stt" else "json"]
        return self.request(kind, payload, lambda: common.openai(env, path, **kwargs))

    def stream(self, env, payload, on_event):
        if self.session in SCREENS:
            photos = [p["image_url"] for p in payload["input"][-1]["content"] if p["type"] == "input_image"]
            if len(photos) != 2 or photos[0] == photos[1]:
                raise RuntimeError("Expected original and overlay")
        kind = "recheck" if self.session in SCREENS and payload.get("tools") else "answer"
        return self.request(kind, payload, lambda: common.stream_response(env, payload, on_event))


def as_wav(pcm):
    samples = np.frombuffer(pcm, dtype="<i2").astype("float32")
    if not 2400 < len(samples) < 24_000 * 30 or np.std(samples) < 20:
        raise ValueError("Invalid speech sample")
    data = cv2.resize(samples.reshape(1, -1), (len(samples) * 2 // 3, 1), interpolation=cv2.INTER_AREA)
    return _wav(data.astype("<i2").tobytes(), 16000)


def similarity(left, right):
    def normalize(text):
        return re.sub(r"[\W_]+", "", text.casefold())

    return round(SequenceMatcher(None, normalize(left), normalize(right)).ratio(), 3)


class Day:
    def __init__(self, monitor, folder, key):
        self.meter = monitor
        env = {"TELE_MOCK_CAMERA": "1", "TELE_MOCK_AUDIO": "1"}
        if monitor.live:
            env.update(OPENAI_API_KEY=key, TELE_LOCAL_AUDIO_TEST="1")
        else:
            env["TELE_OFFLINE"] = "1"
        self.svc = Services(env)
        self.mic = Voice({"OPENAI_API_KEY": key})
        self.controller = Controller(folder / "day.sqlite3", self.svc)
        self.win = Window(self.controller, SIZE)
        self.events = []
        self.controller.changed.connect(lambda kind, data: self.events.append((kind, data)))
        self.win.show()
        QTest.qWait(150)
        self.drain()
        if self.win.size() != SIZE or (monitor.live and not self.svc._local):
            raise RuntimeError("Device setup failed")
        monitor.write("ready", live=monitor.live)

    def drain(self):
        done = self.controller.audio.submit(lambda: None)
        wait_for(done.done, 180)

    def press(self, name):
        # 이력 요약이 도착하면 Qt가 화면을 다시 그리므로 새 버튼이 보일 때 눌러요.
        def ready():
            button = self.win.page.findChild(QAbstractButton, name)
            return button and button.isVisible() and button.isEnabled()

        wait_for(ready)
        tap(self.win.page.findChild(QAbstractButton, name))

    def event(self, name):
        wait_for(lambda: any(k in ("error", name) for k, _ in self.events), 210)
        kind, data = next((k, d) for k, d in self.events if k in ("error", name))
        if kind == "error":
            raise RuntimeError(f"Failed during {name}")
        return data

    def answer(self, control, case=None):
        self.events.clear()
        self.svc.last_pcm = b""
        start = time.monotonic()
        self.press(control)
        data = self.event("review" if control == "review" else "reply")
        elapsed = time.monotonic() - start
        self.drain()
        text = data["text"]
        pcm = self.svc.last_pcm
        bubble = self.win.feed.findChildren(Bubble)[-1]
        if (not pcm or self.svc.last_spoken != text or self.win.pending or bubble.message.text() != text
                or any(k == "error" for k, _ in self.events)):
            raise RuntimeError("Speech or display mismatch")
        refs = len(data.get("sources", []))
        if refs != len(self.win.feed.findChildren(SourceCard)):
            raise RuntimeError("Source display mismatch")
        extra = {}
        if case:
            view = self.controller.camera.snapshot()
            extra = score(case, grid_shape(view.phone), data.get("cell"), self.controller.camera.mark, view.bounds)
        self.meter.write("shown", reply_s=round(elapsed, 3), total_s=round(time.monotonic() - start, 3),
                         speech_s=round(len(pcm) / 48000, 4), partials=sum(k == "partial" for k, _ in self.events),
                         sources=refs, chart=len(data.get("chart", [])), **extra)

    def say(self, phrase, case=None):
        self.events.clear()
        if self.meter.live:
            # 같은 모델의 다른 목소리로 마이크 입력을 만들고 전사 결과를 그대로 보내요.
            future = self.controller.audio.submit(self.svc.speak, phrase, ai_voice="minjun", ai_speed=90)
            wait_for(future.done, 90)
            future.result()
            wav = as_wav(self.svc.last_pcm)
            seconds = (len(wav) - 44) / 32000
            self.meter.write("microphone", seconds=round(seconds, 5))
        else:
            self.svc.env["TELE_MOCK_TRANSCRIPT"] = phrase
        self.press("record")
        if self.meter.live:
            QTest.qWait(round(seconds * 1000))
            with patch.object(self.svc, "transcribe", lambda _, *a, **kw: self.mic.transcribe(wav, *a, **kw)):
                self.press("record")
                self.event("transcript")
            if (self.meter.session, self.meter.step, "stt") not in self.meter.attempts:
                raise RuntimeError("Missing transcription request")
        else:
            self.press("record")
            self.event("transcript")
        self.meter.write("heard", similarity=similarity(phrase, self.win.transcript))
        self.answer("send", case)

    def pace(self, deadline):
        if self.meter.live:
            QTest.qWait(max(0, round(1000 * (deadline - time.monotonic()))))

    def practice(self, start, language, practice, level, situation, phrases):
        for control in ("learn", practice, language):
            self.press(control)
        if situation:
            self.press(level)
        self.answer(situation or level)
        # 인사와 마지막 리뷰에도 시간을 남기고 15분에 15번 말해요.
        for i, text in enumerate(phrases):
            self.pace(start + 23 + i * 56)
            self.meter.step = f"turn{i + 1}"
            self.say(text)
        if practice == "conversation":
            self.meter.step = "review"
            self.answer("review")
        self.pace(start + 900)

    def session(self, name, screens):
        self.meter.session, self.meter.step = name, "open"
        start = time.monotonic()
        self.meter.write("begin")
        if name in SCREENS:
            case = screens[name]
            with patch("tele.controller.Camera", return_value=StillCamera(phone_view(case.image, case.crop))):
                self.press("assist")
            wait_for(lambda: self.win.phone_visible)
            self.say(case.question, case)
        elif name.startswith("chat"):
            text, web = CHAT[int(name[-1]) - 1]
            self.press("chat")
            if web and self.meter.live:
                self.press("web-reference")
            self.say(text)
        else:
            self.practice(start, *next(row[1:] for row in PRACTICE if row[0] == name))
        self.meter.step = "history"
        messages = self.controller.messages.copy()
        self.press("home")

        def saved():
            history = self.controller.db.history()
            return (history and history[0]["messages"] == messages and history[0]["summary"]
                    and "요약이 준비되지" not in history[0]["summary"])

        wait_for(saved, 100)
        self.press("history")
        wait_for(lambda: self.win.records and self.win.records[0]["messages"] == messages)
        self.meter.write("saved", messages=len(messages), seconds=round(time.monotonic() - start, 2))
        self.press("home")


def run(log, screens, sessions, live, key):
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication.instance() or QApplication([])
    prepare_audio_locale()
    app.setFont(QFont("Noto Sans CJK KR"))
    meter = Meter(log, live)
    with (
        tempfile.TemporaryDirectory() as folder,
        patch("tele.services.assistant.stream_response", meter.stream),
        patch("tele.services.assistant.openai", meter.post),
        patch("tele.services.voice.openai", meter.post),
    ):
        day = Day(meter, Path(folder), key)
        try:
            for name in tqdm(sessions, desc="하루 사용 검사", unit="회"):
                day.session(name, screens)
            meter.write("done", sessions=len(day.controller.db.history()), calls=len(meter.attempts))
        finally:
            # 오류로 중단하면 미완성 대화에 대한 추가 요약 요청을 보내지 않아요.
            with patch.object(day.controller, "_store"):
                day.win.close()
            day.controller.work.shutdown()
            day.controller.audio.shutdown()


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("log", type=Path, help="New private JSONL path")
    parser.add_argument("--screens", type=Path, help="Path to docs/benchmarks/day.json")
    parser.add_argument("--images", type=Path, help="Directory containing the two checksum-pinned public images")
    parser.add_argument("--only", nargs="+", choices=SESSIONS)
    parser.add_argument("--live", action="store_true", help="Use paid APIs, local speech and real-time pacing")
    args = parser.parse_args()
    sessions = args.only or SESSIONS
    if len(set(sessions)) != len(sessions):
        parser.error("Repeated sessions are not allowed")
    screens = {case.name: case for case in public_cases(args.screens, args.images)} if args.screens else {}
    if set(sessions).intersection(SCREENS) - screens.keys():
        parser.error("Supply --screens with the selected public cases")
    key = dotenv_values(".env", interpolate=False).get("OPENAI_API_KEY") if args.live else ""
    if args.live and not key:
        parser.error("Missing API key")
    os.umask(0o077)
    with args.log.open("x", encoding="utf-8") as log:
        run(log, screens, sessions, args.live, key)


if __name__ == "__main__":
    main()
