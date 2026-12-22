"""Run four Qt language sessions. Only --live sends requests or saves captures."""

import argparse
import os
import re
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from dotenv import dotenv_values
from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QFont
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QAbstractButton, QApplication

from checks.live_ai import Audit, emit, korean
from checks.screen_walk import wait_for
from tele.controller import Controller
from tele.services import Services
from tele.ui import Window
from tele.ui.widgets import Bubble, SourceCard


# 두 요청 사이에 웹 참고를 바꿔 이전 출처를 새 답변에 붙이지 않는지도 봐요.
SESSIONS = {
    "en-study": ("영어", "하", "식당 주문", "Could I have some water, please?", False),
    "ja-study": ("일본어", "초급", "길 묻기", "駅はどこですか。", True),
    "en-conversation": ("영어", "중", "", "I planted some rosemary today. Do you like herbs?", True),
    "ja-conversation": ("일본어", "하", "", "昨日、近くの公園を散歩しました。", False),
}
SIZE = QSize(720, 1280)
REPLY_MS = 1500
REVIEW_MS = 4000


def tap(button):
    if not button or not button.isEnabled() or not button.isVisible():
        raise RuntimeError("Control unavailable")
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    QApplication.processEvents()


def capture(win, output, name, dwell):
    QTest.qWait(100)
    shot = win.grab()
    if shot.size() != SIZE or not shot.save(str(output / f"{name}.png")):
        raise RuntimeError("Expected a 720 by 1280 capture")
    QTest.qWait(dwell)


def check_qr(win, card, output, name):
    win.feed.ensureWidgetVisible(card.toggle, 0, 0)
    tap(card.toggle)
    wait_for(lambda: card.image.isVisible() or "너무 길어" in card.hint.text())
    if not card.image.isVisible():
        return False
    win.feed.ensureWidgetVisible(card.image, 0, 0)
    capture(win, output, name + "-qr", REPLY_MS)
    pixmap = card.image.pixmap()
    visible = (pixmap and not pixmap.isNull() and pixmap.width() == pixmap.height()
               and card.image.visibleRegion().boundingRect() == card.image.rect())
    win.feed.ensureWidgetVisible(card.toggle, 0, 0)
    tap(card.toggle)
    return bool(visible and not card.detail.isVisible())


class Walk:
    def __init__(self, win, backend, output):
        self.win, self.backend, self.output = win, backend, output
        self.audit = Audit()
        self.events = []
        self.expected = None
        backend.changed.connect(self.observe)

    def observe(self, name, data):
        if name in ("partial", "error", "reply", "review"):
            if name == "partial" and not self.events:
                self.audit.current["first_ms"] = round((time.monotonic() - self.start) * 1000)
            self.events.append((name, data))

    def button(self, name):
        return self.win.page.findChild(QAbstractButton, name)

    def http(self, method, url, **kwargs):
        # 화면 조작 한 번에 한 요청만 허용해요. 리뷰에는 검색을 쓰지 않아요.
        expected, self.expected = self.expected, None
        body = kwargs.get("json", {})
        if (not expected or url != "https://api.openai.com/v1/responses"
                or body.get("model") != "gpt-6-luna" or body.get("reasoning", {}).get("effort") != expected[2]
                or bool(kwargs.get("stream")) != (expected[0] == "reply")
                or (body.get("tool_choice") == "required") != expected[1]
                or [tool.get("type") for tool in body.get("tools", [])] != (["web_search"] if expected[1] else [])):
            self.audit.halt = True
            raise RuntimeError("Unexpected request")
        return self.audit.http(method, url, **kwargs)

    def turn(self, session, action, web=False):
        win, api, audit = self.win, self.backend.services, self.audit
        language, level, situation, transcript, _ = SESSIONS[session]
        review = action == "review"
        kind = "review" if review else "reply"
        name = f"{session}-{action}"
        if action == "send":
            tap(self.button("record"))
            tap(self.button("record"))
            wait_for(lambda: bool(win.transcript) or not win.busy)
            if win.transcript != transcript:
                raise RuntimeError("Mock transcript missing")
        if not review and self.button("web-reference").isChecked() != web:
            tap(self.button("web-reference"))
        prior = 0 if action == "start" else len(win.feed.findChildren(SourceCard))
        self.events.clear()
        self.expected = kind, web, "none" if action == "start" and not web else "low"
        audit.current["lesson_opening"] = action == "start" and not web
        self.start = time.monotonic()
        tap(self.button((situation or level) if action == "start" else action))
        wait_for(lambda: any(k in ("error", kind) for k, _ in self.events), timeout=155)
        audit.current["reply_ms"] = round((time.monotonic() - self.start) * 1000)
        event, data = self.events[-1]
        if event != kind or audit.halt:
            raise RuntimeError("No completed reply")
        text = data["text"]
        wait_for(lambda: api.last_spoken == text)
        QTest.qWait(100)
        bubble = win.feed.findChildren(Bubble)[-1]
        visible = bubble.message.visibleRegion().boundingRect() == bubble.message.rect()
        if not visible:
            win.feed.verticalScrollBar().setValue(bubble.y())
        capture(win, self.output, name, REVIEW_MS if review else REPLY_MS)
        cards = win.feed.findChildren(SourceCard)[prior:]
        refs = data.get("sources", [])
        parts = [d["text"] for k, d in self.events if k == "partial"]
        target = r"[A-Za-z]{2,}" if language == "영어" else r"[ぁ-んァ-ン一-龯]"
        checks = {
            "response": self.expected is None and audit.current.get("status") == "completed",
            "render": (win.pending is None and win.size() == SIZE and bubble.message.text() == text
                       and not bubble.message.visibleRegion().isEmpty()),
            "speech": bool(api.last_pcm) and api.last_spoken == text,
            "korean": korean(text) == (review or session.endswith("-study")),
            "language": review or bool(re.search(target, text)),
            "stream": not parts if review else bool(parts) and parts[-1] == text and all(text.startswith(p) for p in parts),
            "sources": (bool(refs) == web == bool(audit.current.get("web_ok"))
                        and all(s["url"].startswith("https://") for s in refs) and len(refs) == len(cards)),
        }
        if web:
            checks["qr"] = bool(cards) and check_qr(win, cards[0], self.output, name)
        audit.current.update(web=web, sources=len(refs), partials=len(parts), chars=len(text),
                             auto_visible=visible)
        return checks

    def session(self, name, test_web):
        practice = name.split("-")[1]
        language, level, _, transcript, web = SESSIONS[name]
        self.backend.services.env["TELE_MOCK_TRANSCRIPT"] = transcript
        for control in ("learn", practice, language):
            tap(self.button(control))
        if practice == "study":
            tap(self.button(level))
        start_web, send_web = test_web and web, test_web and not web
        steps = [("start", start_web), ("send", send_web)]
        if practice == "conversation":
            steps.append(("review", False))
        for action, use_web in steps:
            label = f"{name}-{action}"
            emit(start=label)
            if not self.audit.run(label, lambda: self.turn(name, action, use_web)):
                return False
        messages = self.backend.messages.copy()
        tap(self.button("home"))
        saved = self.backend.db.history()[0]
        valid = (saved["mode"] == "learn" and saved["messages"] == messages
                 and messages[0]["language"] == language
                 and messages[0]["practice"] == practice and messages[2]["content"] == transcript
                 and bool(messages[1].get("sources")) == start_web
                 and bool(messages[3].get("sources")) == send_web)
        if practice == "conversation":
            valid = (valid and "프리토킹" in saved["title"] and messages[-1].get("review") is True
                     and saved["summary"] == messages[-1]["content"])
        emit(session=name, history=valid, messages=len(messages))
        return valid


def run(output, names, key, display, *, test_web=False):
    if not display:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication.instance() or QApplication([])
    app.setFont(QFont("Noto Sans CJK KR"))
    output.mkdir(mode=0o700, parents=True)
    with tempfile.TemporaryDirectory() as folder:
        service = Services(dict(OPENAI_API_KEY=key, TELE_MOCK_AUDIO="1", TELE_MOCK_CAMERA="1"))
        backend = Controller(Path(folder) / "walk.sqlite3", service)
        backend.action("settings", {"theme": "dark"})
        win = Window(backend, SIZE)
        walk = Walk(win, backend, output)
        # 회화 리뷰는 그대로 저장하고 학습 이력 요약에만 별도 과금이 없게 해요.
        with (patch.object(service, "summary", return_value={"title": "연습", "summary": "검증용"}),
              patch("requests.request", walk.http),
              patch("tele.services.assistant.stream_response", walk.audit.stream)):
            try:
                win.showFullScreen() if display else win.show()
                QTest.qWait(300)
                if win.size() != SIZE:
                    raise RuntimeError("Check the display size before starting")
                passed = all(walk.session(name, test_web) for name in names)
                emit(passed=passed, steps=walk.audit.cases, totals=dict(walk.audit.totals))
                return passed
            finally:
                win.close()
                backend.work.shutdown()
                backend.audio.shutdown()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("output", type=Path)
    parser.add_argument("--only", nargs="+", choices=SESSIONS)
    parser.add_argument("--display", action="store_true", help="Show the Pi display")
    parser.add_argument("--test-web", action="store_true", help="Explicitly toggle web search in each session")
    parser.add_argument("--live", action="store_true", help="Use paid Luna responses and save PNGs")
    args = parser.parse_args(argv)
    names = args.only or list(SESSIONS)
    if len(set(names)) != len(names):
        parser.error("Choose each session only once")
    emit(live=args.live, sessions=names, test_web=args.test_web,
         requests=sum(2 + name.endswith("-conversation") for name in names))
    if not args.live:
        return
    key = dotenv_values(".env", interpolate=False).get("OPENAI_API_KEY")
    if not key:
        parser.error("Missing API key")
    if not run(args.output, names, key, args.display, test_web=args.test_web):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
