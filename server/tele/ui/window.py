"""Single-screen navigation. Only the backend handles devices and network I/O."""

from datetime import datetime, timedelta, timezone

from PyQt6.QtCore import QSize, Qt, QTimer
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import QApplication, QFrame, QGridLayout, QSizePolicy, QWidget

from .icons import icon
from .widgets import (
    BLUE, CENTER, INK, LINE, MENU, PALE, PAPER, RED, SUBTLE, TEAL, WHITE,
    Feed, Style, Tile, add_chart, add_sources, article, column, korean_date, row, stepper,
)

LESSONS = {
    "language": ("어떤 언어로 이야기할까요?", ["영어", "일본어"]),
    "level": ("난이도를 골라 주세요", ["초급", "하", "중"]),
    "situation": ("어떤 상황을 연습할까요?", [
        "인사하기", "식당 주문", "길 묻기", "물건 사기",
        "호텔 체크인", "병원 방문", "공항 수속", "취미 이야기",
    ]),
}


def korean_time():
    return datetime.now(timezone(timedelta(hours=9))).replace(tzinfo=None)


class Window(QWidget):
    def __init__(self, backend, size=None):
        super().__init__()
        self.backend = backend
        self.prefs = dict(backend.preferences)
        screen = QApplication.primaryScreen().size()
        size = size or (screen if screen.width() < screen.height() else QSize(720, 1280))
        self.resize(size)
        self.setWindowTitle("Tele Helper")
        self.setObjectName("tele")
        self.setStyleSheet(f"QWidget#tele {{background:{PAPER};}}")
        self.theme = Style(size, self.prefs["font"])
        self.p = self.theme.px
        self.layout_box = column(self)
        self.mic_timeout = QTimer(self)
        self.mic_timeout.setSingleShot(True)
        self.mic_timeout.setTimerType(Qt.TimerType.PreciseTimer)
        self.mic_timeout.setInterval(90_000)
        self.mic_timeout.timeout.connect(self._toggle)
        self.mode = "home"
        self.active = False
        self.page = None
        self._home()
        self.clock = QTimer(self)
        self.clock.timeout.connect(self._tick)
        self.clock.start(10_000)
        backend.changed.connect(self._event)
        backend.frame.connect(self._frame)

    def _tick(self):
        now = korean_time()
        self.date.setText(korean_date(now))
        if self.mode == "home":
            self.time.setText(now.strftime("%H:%M"))

    def _shell(self, title="", subtitle=""):
        if self.page:
            self.layout_box.removeWidget(self.page)
            self.page.hide()
            self.page.deleteLater()
        self.page = QWidget()
        self.layout_box.addWidget(self.page)
        stack = column(self.page)
        t, p = self.theme, self.p
        self.body = column(gap=p(18))
        self.body.setContentsMargins(p(32), p(32), p(32), p(26))
        stack.addLayout(self.body, 1)
        footer = QFrame()
        footer.setObjectName("footer")
        footer.setStyleSheet(f"QFrame#footer {{background:white;border-top:1px solid {LINE};}}")
        nav = row(footer, gap=p(12))
        nav.setContentsMargins(p(20), p(12), p(26), p(12))
        for name, caption, callback in (("back", "뒤로", self._back), ("home", "홈", self._home)):
            button = t.button(caption, callback, image=name, tone="plain", name=name)
            button.setFixedWidth(p(176))
            nav.addWidget(button)
        self.date = t.label(korean_date(korean_time()), 27, SUBTLE, True, CENTER, False)
        nav.addWidget(self.date, 1)
        stack.addWidget(footer)
        if title:
            header = row(gap=p(16))
            header.addWidget(t.glyph(self.mode, 44, MENU[self.mode][2]))
            header.addWidget(t.label(title, 39, INK, True), 1)
            if getattr(self.backend, "mock", False):
                header.addWidget(t.label("장치 모의 입력", 21, TEAL, True, wrap=False))
            self.body.addLayout(header)
        if subtitle:
            self.body.addWidget(t.label(subtitle, 24, SUBTLE))

    def _home(self):
        self._leave()
        self.mode = "home"
        self._shell()
        t, p = self.theme, self.p
        bar = row(gap=p(12))
        bar.addWidget(t.glyph("brand", 44))
        bar.addWidget(t.label("Tele Helper", 28, BLUE, True, wrap=False))
        bar.addStretch(1)
        if getattr(self.backend, "mock", False):
            bar.addWidget(t.label("장치 모의 입력", 23, TEAL, True, wrap=False))
        self.time = t.label("", 28, SUBTLE, True, CENTER, False)
        bar.addWidget(self.time)
        self._tick()
        self.body.addLayout(bar)
        welcome = t.label("무엇을 도와드릴까요?", 45, INK, True, wrap=False)
        welcome.setFont(t.font(45, True, text=welcome.text(), width=p(650)))
        self.body.addWidget(welcome)
        self.body.addSpacing(p(3))
        grid = QGridLayout()
        grid.setSpacing(p(18))
        for i, name in enumerate(MENU):
            grid.addWidget(Tile(t, name, self._enter), i // 2, i % 2)
        for i in range(3):
            grid.setRowStretch(i, 1)
        grid.setRowMinimumHeight(3, p(100))
        self.body.addLayout(grid, 1)

    def _leave(self):
        self.mic_timeout.stop()
        if self.active:
            self.active = False
            self.backend.action("leave", {})
        self.busy = False
        self.recording = False
        self.step = ""
        self.transcript = ""
        self.preview = None
        self.status = None
        self.record = None
        self.controls = []
        self.can_review = False

    def _back(self):
        if self.step == "detail":
            self._history()
        elif self.step in ("level", "situation"):
            self._choices("language" if self.step == "level" else "level")
        elif self.step == "lesson":
            self._leave()
            self._choices("situation")
            self._activate()
        else:
            self._home()

    def closeEvent(self, event):
        self._leave()
        super().closeEvent(event)

    def _activate(self):
        self.active = True
        self.backend.action("enter", {"mode": self.mode})

    def _enter(self, mode):
        self._leave()
        self.mode = mode
        if mode == "remote":
            self._confirm(
                "정우와 연결할까요?",
                "휴대전화 화면과 목소리가 정우에게 전달돼요. 대화는 AI가 글로 바꿔 "
                "요약하고 지원 이력에 남겨요.\n\n비밀번호나 인증번호는 가려 주세요. "
                "아래 홈을 누르면 공유가 끝나요.",
                "동의하고 연결하기", self._connect,
            )
            return
        if mode == "shutdown":
            self._confirm(
                "기기를 끌까요?", "이 기기의 전원이 꺼져요. 휴대전화는 계속 켜져 있어요.",
                "전원 끄기", lambda: self.backend.action("shutdown", {}), danger=True,
            )
        elif mode == "learn":
            self.lesson = {}
            self._choices("language")
        elif mode == "history":
            self.records = []
            self._history()
        elif mode == "settings":
            self._settings()
        elif mode == "reserve":
            self._reserve()
        else:
            self._conversation()
        self._activate()

    def _confirm(self, title, text, action, callback, danger=False):
        self._shell(" ".join(MENU[self.mode][:2]).strip())
        t = self.theme
        self.body.addStretch()
        self.body.addWidget(t.glyph(self.mode, 92, RED if danger else BLUE), 0, CENTER)
        self.body.addWidget(t.label(title, 42, INK, True, CENTER))
        self.body.addWidget(t.label(text, 30, SUBTLE, align=CENTER))
        self.body.addStretch()
        self._status()
        self.body.addWidget(t.button(action, callback, tone="danger" if danger else "primary",
                                     image=self.mode, name="confirm", height=94))
        self.body.addWidget(t.button("취소", self._home, name="cancel"))

    def _status(self, text=""):
        self.status = self.theme.label(text, 25, SUBTLE, True, CENTER)
        self.status.setVisible(bool(text))
        self.body.addWidget(self.status)

    def _phone(self, stretch):
        self.phone_visible = False
        self.preview = self.theme.label("휴대전화를 뒤쪽 거치대에 올려 주세요", 26,
                                        SUBTLE, True, CENTER)
        self.preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.preview.setMinimumHeight(self.p(220))
        self.preview.setStyleSheet(
            f"color:{SUBTLE};background:#dfe9f5;border-radius:{self.p(28)}px;")
        self.body.addWidget(self.preview, stretch)

    def _connect(self):
        self._shell("정우한테 지원받기", "휴대전화 화면과 소리를 공유해요.")
        self._status("연결을 준비하고 있어요")
        self._phone(4)
        self.notes = Feed(self.theme)
        self.notes.setMinimumHeight(self.p(135))
        self.body.addWidget(self.notes, 1)
        self._note("정우가 남긴 메모가 여기에 보여요.")
        self.body.addWidget(self.theme.button("공유 끝내기", self._home, tone="danger",
                                              image="stop", name="disconnect"))
        self._activate()

    def _note(self, text):
        if self.notes.items.count():
            self.notes.discard(self.notes.items.itemAt(0).widget())
        panel = self.theme.panel()
        messages = column(panel, self.p(18), self.p(4))
        messages.addWidget(self.theme.label("정우의 메모", 23, BLUE, True))
        messages.addWidget(self.theme.label(text, 28, INK))
        self.notes.append(panel)

    def _choices(self, step):
        self.step = step
        t = self.theme
        self._shell("AI와 외국어 학습하기")
        prompt, choices = LESSONS[step]
        selected = [self.lesson[key] for key in list(LESSONS)[:list(LESSONS).index(step)]]
        if selected:
            self.body.addWidget(t.label("  ·  ".join(selected), 27, TEAL, True))
        self.body.addStretch()
        self.body.addWidget(t.label(prompt, 36, INK, True))
        grid = QGridLayout()
        grid.setSpacing(self.p(16))
        columns = 2 if step == "situation" else 1
        for i, choice in enumerate(choices):
            pick = lambda c=choice: self._pick(step, c)
            caption = {"초급": "초급   처음 시작해요", "하": "하   짧게 말해요",
                       "중": "중   대화를 이어 가요"}.get(choice, choice)
            grid.addWidget(t.button(caption, pick, height=126, size=32, name=choice,
                                    width=312 if columns == 2 else 650), i // columns, i % columns)
        self.body.addLayout(grid)
        self.body.addStretch()

    def _pick(self, step, choice):
        self.lesson[step] = choice
        if step == "situation":
            self.step = "lesson"
            self._conversation()
            self.backend.action("learn", self.lesson.copy())
        else:
            self._choices("level" if step == "language" else "situation")

    def _conversation(self):
        t = self.theme
        title = " ".join(MENU[self.mode][:2])
        self._shell(title, "AI가 말을 글로 바꿔요. 답변은 AI 음성이에요.")
        if self.mode == "assist":
            self._phone(5)
        self.feed = Feed(t)
        self.feed.setMinimumHeight(self.p(170))
        self.body.addWidget(self.feed, 3)
        if self.mode == "assist":
            self._bubble("안내", "질문이나 진행 상황을 보낼 때 화면 사진도 AI에게 보내요. "
                         "비밀번호와 인증번호는 가려 주세요.")
        elif self.mode == "chat":
            self._bubble("안내", "궁금한 것을 말해 주세요. 필요한 경우 인터넷에서 찾아드려요.")
        else:
            self._bubble("오늘의 연습", "  ·  ".join(self.lesson.values()))
        self._status()
        if self.mode == "assist":
            progress = row(gap=self.p(12))
            for label, message in (("했어요", "지시한 걸 했어요"), ("잘 안돼요", "잘 안돼요"),
                                   ("모르겠어요", "모르겠어요")):
                button = t.button(label, lambda s=message: self._send(s), width=205,
                                  size=27, name=label)
                self.controls.append(button)
                progress.addWidget(button, 1)
            self.body.addLayout(progress)
        self._voice()
        self._sync()

    def _bubble(self, author, text, own=False, chart=None, unit="", scroll=True):
        t = self.theme
        bubble = t.panel(PALE if own else WHITE)
        body = column(bubble, self.p(21), self.p(6))
        body.addWidget(t.label(author, 23, BLUE if own else TEAL, True))
        body.addWidget(t.label(text, 29))
        if chart:
            add_chart(t, body, chart, unit)
        self.feed.append(bubble, scroll)
        return bubble

    def _voice(self):
        self.record = self.theme.button("눌러서 말하기", self._toggle, tone="primary",
                                        name="record", image="record", height=92)
        self.body.addWidget(self.record)
        if self.mode != "reserve":
            self.submit = self.theme.button("보내기", self._accept, tone="primary",
                                            name="send", image="check")
            self.submit.hide()
            self.body.addWidget(self.submit)

    def _toggle(self):
        self.recording = not self.recording
        if self.recording:
            if self.transcript and self.mode != "reserve":
                self.feed.discard(self.draft)
            if self.mode == "reserve":
                self._topic("말씀하신 내용이 여기에 보여요.")
            self.transcript = ""
        else:
            self.busy = True
        self._sync()
        self.backend.action("record" if self.recording else "stop", {})

    def _accept(self):
        if self.transcript:
            self._send(self.transcript)

    def _send(self, text):
        if self.busy or self.recording:
            return
        if self.mode == "assist" and not self.phone_visible:
            self._message("휴대전화가 화면에 보이면 다시 보내 주세요.", error=True)
            return
        if self.transcript:
            self.feed.discard(self.draft)
        self._bubble("나", text, own=True)
        self.transcript = ""
        self.busy = True
        self._sync()
        self.backend.action("send", {"text": text})

    def _sync(self):
        if self.recording:
            if not self.mic_timeout.isActive():
                self.mic_timeout.start()
        else:
            self.mic_timeout.stop()
        for control in self.controls:
            control.setVisible(self.can_review and not self.transcript)
            control.setEnabled(not (self.busy or self.recording))
        if not self.record:
            return
        pending = bool(self.transcript)
        self.record.setEnabled(not self.busy or self.recording)
        if self.recording:
            caption, glyph = "말하기 끝내기", "stop"
        else:
            caption, glyph = "다시 말하기" if pending else "눌러서 말하기", "record"
        self.record.setText(" " + caption)
        self.record.setAccessibleName(caption)
        self.record.setIcon(icon(glyph, WHITE, self.p(34)))
        if self.mode == "reserve":
            self.booking.setEnabled(pending and not self.busy)
        else:
            self.submit.setVisible(pending)
            self.submit.setEnabled(not self.busy)

    def _frame(self, image):
        if not self.active or not self.preview:
            return
        self.phone_visible = isinstance(image, QImage) and not image.isNull()
        if not self.phone_visible:
            self.preview.setText("공유가 끝났어요." if self.mode == "remote" and self.status and "끝났어요" in self.status.text()
                                 else "휴대전화 화면이 잘 보이도록 놓아 주세요.")
            return
        self.preview.setPixmap(QPixmap.fromImage(image).scaled(
            self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))

    def _reserve(self):
        t = self.theme
        self._shell("정우한테 지원예약", "원하는 시간을 고르고 도움이 필요한 내용을 말해 주세요.")
        panel = t.panel()
        body = column(panel, self.p(24), self.p(16))
        body.addWidget(t.label("희망 시간  ·  한국 시간", 25, BLUE, True))
        day, self.day_label = stepper(t, "day", lambda d: self._shift(days=d))
        clock, self.hour_label = stepper(t, "time", lambda d: self._shift(minutes=d * 30))
        body.addLayout(day)
        body.addLayout(clock)
        self.body.addWidget(panel)
        next_hour = (korean_time() + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
        self.slot = next_hour
        self._shift()
        self.feed = Feed(t)
        self.body.addWidget(self.feed, 1)
        self._topic("말씀하신 내용이 여기에 보여요.")
        self._status()
        self._voice()
        self.booking = t.button("정우에게 예약 요청 보내기", self._book, tone="primary",
                                image="reserve", name="book", height=92)
        self.body.addWidget(self.booking)
        self._sync()

    def _topic(self, text):
        if self.feed.items.count():
            self.feed.discard(self.feed.items.itemAt(0).widget())
        self._bubble("도움받을 내용", text, scroll=False)

    def _shift(self, **delta):
        if self.busy:
            return
        proposed = self.slot + timedelta(**delta)
        if proposed <= korean_time():
            self._message("지금보다 나중 시간을 골라 주세요.", error=True)
            return
        if self.status and not self.busy:
            self.status.hide()
        self.slot = proposed
        self.day_label.setText(korean_date(proposed))
        period = "오전" if proposed.hour < 12 else "오후"
        self.hour_label.setText(f"{period} {proposed.hour % 12 or 12}시 {proposed.minute:02d}분")

    def _book(self):
        if self.busy or not self.transcript:
            return
        if self.slot <= korean_time():
            self._message("시간이 지났어요. 다시 골라 주세요.", error=True)
            return
        self.busy = True
        self._sync()
        self.backend.action("reserve", {
            "topic": self.transcript, "slot": self.slot.isoformat(timespec="minutes"),
        })

    def _reserved(self, text):
        self.step = "reserved"
        self.record = None
        self.status = None
        self._shell("정우한테 지원예약")
        self.body.addStretch()
        self.body.addWidget(self.theme.glyph("check", 84, TEAL), 0, CENTER)
        self.body.addWidget(self.theme.label(text, 34, INK, True, CENTER))
        self.body.addStretch()
        self.body.addWidget(self.theme.button("홈으로", self._home, tone="primary", image="home"))

    def _settings(self):
        t = self.theme
        self._shell("설정", "더하기와 빼기로 원하는 만큼 조절하세요.")
        self.values = {}
        for key, label in (("font", "글자 크기"), ("volume", "소리 크기"), ("gain", "마이크 증폭")):
            panel = t.panel()
            body = column(panel, self.p(24), self.p(14))
            body.addWidget(t.label(label, 27, SUBTLE, True))
            buttons, value = stepper(t, key, lambda d, k=key: self._adjust(k, d))
            body.addLayout(buttons)
            self.values[key] = value
            value.setText(f"{self.prefs[key]}%")
            self.body.addWidget(panel)
        self._status()
        self.body.addStretch()
        self.body.addWidget(t.button("완료", self._home, tone="primary", name="done"))

    def _adjust(self, key, direction):
        limits = {"font": (90, 120), "volume": (0, 100), "gain": (0, 150)}
        low, high = limits[key]
        value = max(low, min(high, self.prefs[key] + direction * 10))
        if value != self.prefs[key]:
            self.backend.action("settings", {**self.prefs, key: value})

    def _history(self):
        self.step = "list"
        self._shell("지원 이력 보기", "항목을 누르면 자세한 내용을 볼 수 있어요.")
        self.feed = Feed(self.theme)
        self.body.addWidget(self.feed, 1)
        self._status()
        if not self.records:
            self._bubble("지원 이력", "아직 저장된 내용이 없어요.")
        for record in self.records:
            mode = record.get("mode")
            heading = " ".join(MENU[mode][:2]) if mode in MENU else "도움"
            date = record.get("date", "")
            button = article(self.theme, f"{date}  ·  {heading}", record["title"],
                             lambda item=record: self._detail(item))
            self.feed.append(button, scroll=False)

    def _detail(self, record):
        self.step = "detail"
        self.current_record = record
        self.status = None
        self._shell("지원 이력 보기", record.get("date", ""))
        self.feed = Feed(self.theme)
        self.body.addWidget(self.feed, 1)
        self._bubble(record["title"], record["summary"], scroll=False)
        for message in record.get("messages", []):
            own = message["role"] == "user"
            other = "정우" if record.get("mode") == "remote" else "AI"
            self._bubble("나" if own else other, message["content"], own, scroll=False)

    def _message(self, text, error=False):
        if self.status:
            self.status.setText(text)
            self.status.setStyleSheet(f"color:{RED if error else SUBTLE};background:transparent;")
            self.status.setVisible(bool(text))

    def _event(self, kind, data):
        if kind == "settings":
            changed = self.prefs["font"] != data["font"]
            self.prefs.update(data)
            self.theme.font_percent = self.prefs["font"]
            if self.mode == "settings":
                if changed:
                    self._settings()
                else:
                    for key, label in self.values.items():
                        label.setText(f"{self.prefs[key]}%")
            return
        if not self.active:
            return
        if kind == "notice":
            self._message(data["text"], True)
        elif kind in ("status", "error"):
            self.busy = bool(data.get("busy"))
            if kind == "error":
                self.recording = False
            self._message(data["text"], kind == "error")
        elif kind == "recording" and self.record:
            self.recording = bool(data["active"])
        elif kind == "transcript" and self.record:
            self.busy = self.recording = False
            self.transcript = data["text"].strip()
            if self.mode == "reserve":
                self._topic(self.transcript)
            else:
                self.draft = self._bubble("이대로 보낼까요?", self.transcript, own=True)
            self._message("")
        elif kind == "reply" and self.record and self.mode != "reserve":
            self.busy = False
            self.can_review = True
            self._message("")
            cell = data.get("cell")
            self._bubble(f"AI  ·  {cell} 칸" if cell else "AI", data["text"],
                         chart=data.get("chart"), unit=data.get("unit", ""))
            add_sources(self.theme, self.feed, data.get("sources", []))
        elif kind == "note" and self.mode == "remote":
            self._note(data["text"])
        elif kind == "reserved" and self.mode == "reserve":
            self._reserved(data["text"])
        elif kind == "history" and self.mode == "history":
            self.records = data["items"]
            if self.step == "list":
                self._history()
            elif self.step == "detail" and "id" in self.current_record:
                for item in self.records:
                    if item.get("id") == self.current_record["id"] and item != self.current_record:
                        self._detail(item)
                        break
        self._sync()
