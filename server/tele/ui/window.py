"""Single-screen navigation. Only the backend handles devices and network I/O."""

from datetime import datetime, timedelta, timezone
from functools import partial

from PyQt6.QtCore import QSize, Qt, QTimer
from PyQt6.QtGui import QFontMetrics, QImage, QPixmap
from PyQt6.QtWidgets import QAbstractButton, QApplication, QFrame, QGridLayout, QLabel, QSizePolicy, QWidget

from ..helper import with_particle
from ..services.places import confirmed_query
from ..solar import DAEGU, coordinates, daylight
from ..store import DEFAULTS, LIMITS, LOCAL_VOICES, VOICES
from .icons import flag
from .volume import HeadsetButton, VolumePanel
from .wifi import WifiBadge, WifiPane
from .widgets import (
    BLUE, CENTER, INK, LEFT, RED, SUBTLE, TEAL,
    Bubble, Feed, ReplyOption, SourceCard, Style, Tile, add_chart, add_sources, article, column,
    korean_date, menu_for, practice_button, row, stepper,
)

LESSONS = {
    "language": ("어떤 언어로 이야기할까요?", ["영어", "일본어"]),
    "level": ("난이도를 골라 주세요", ["초급", "하", "중"]),
    "situation": ("어떤 상황을 연습할까요?", [
        "인사하기", "식당 주문", "길 묻기", "물건 사기",
        "호텔 체크인", "병원 방문", "공항 수속", "취미 이야기",
    ]),
}

PRACTICES = {
    "study": ("학습", "한국어 풀이를 보며 한 문장씩 연습해요."),
    "conversation": ("실제 회화", "자유롭게 대화하고 한국어 리뷰를 받아요."),
}

VOICE_LABELS = {
    "marin": "마린", "cedar": "시더", "alloy": "앨로이",
    "coral": "코럴", "ash": "애시", "sage": "세이지",
}

SAMPLE_LANGUAGES = (("ko", "한국어"), ("ja", "일본어"), ("en", "미국 영어"))
LOCAL_LABELS = {
    "seoyeon": ("서연", "유키", "그레이스"),
    "minjun": ("민준", "하루토", "대니"),
    "jihoon": ("지훈", "하루토", "맥스"),
}


def korean_time():
    return datetime.now(timezone(timedelta(hours=9))).replace(tzinfo=None)


class Window(QWidget):
    def __init__(self, backend, size=None, *, wifi=None):
        super().__init__()
        self.backend = backend
        self.wifi = wifi
        self.helper_name = getattr(backend, "helper_name", "가족")
        self.menu = menu_for(self.helper_name)
        self.prefs = {**DEFAULTS, **backend.preferences}
        self.location = coordinates(getattr(getattr(backend, "services", None), "env", {}))
        screen = QApplication.primaryScreen().size()
        size = size or (screen if screen.width() < screen.height() else QSize(720, 1280))
        self.resize(size)
        self.setWindowTitle("Tele Helper")
        self.setObjectName("tele")
        self.theme = Style(size, self.prefs["font"])
        self._apply_theme(korean_time())
        self.p = self.theme.px
        self.layout_box = column(self)
        self.mic_timeout = QTimer(self)
        self.mic_timeout.setSingleShot(True)
        self.mic_timeout.setTimerType(Qt.TimerType.PreciseTimer)
        self.mic_timeout.setInterval(90_000)
        self.mic_timeout.timeout.connect(self._toggle)
        self.wait_timer = QTimer(self)
        self.wait_timer.setInterval(350)
        self.wait_timer.timeout.connect(self._animate_wait)
        self.speech_labels = {}
        self.speech_timer = QTimer(self)
        self.speech_timer.setInterval(380)
        self.speech_timer.timeout.connect(self._animate_speech)
        self.browser_panel = None
        self.shared = None
        self.mode = "home"
        self.active = False
        self.page = None
        self.volume_panel = None
        # 첫 화면을 그리는 중에 USB 검색이 끝나도 연결 신호를 놓치지 않게 해요.
        backend.changed.connect(self._event)
        backend.frame.connect(self._frame)
        self._home()
        self.clock = QTimer(self)
        self.clock.timeout.connect(self._tick)
        self.clock.start(10_000)

    def _tick(self):
        now = korean_time()
        self._apply_theme(now)
        self.date.setText(korean_date(now))
        if self.mode == "home":
            self.time.setText(now.strftime("%H:%M"))
        elif self.mode == "settings" and not self.step:
            self.sun_times.setText(self._sun_caption())

    def _apply_theme(self, now):
        self.sunrise, self.sunset = daylight(now.date(), self.location)
        choice = self.prefs["theme"]
        night = not self.sunrise <= now.time() < self.sunset
        self.theme.apply(self, choice == "dark" or (choice == "auto" and night))

    def _sun_caption(self):
        place = "대구" if self.location == DAEGU else "설정 지역"
        return f"{place}   일출 {self.sunrise:%H:%M}   일몰 {self.sunset:%H:%M}"

    def _menu_title(self, mode):
        return " ".join(self.menu[mode][:2]).strip()

    def _device_badge(self):
        if getattr(self.backend, "mock", False):
            self.audio_badge = None
            size = 20 if self.mode == "home" else 21
            return self.theme.label("장치 모의 입력", size, TEAL, True, wrap=False)
        self.audio_badge = HeadsetButton(self.theme)
        self.audio_badge.clicked.connect(self._toggle_volume)
        self._update_audio_badge()
        return self.audio_badge

    def _update_audio_badge(self):
        if self.audio_badge is None:
            return
        connected = getattr(self.backend, "audio_connected", False)
        self.audio_badge.set_connected(connected)
        if self.volume_panel:
            self.volume_panel.set_connected(connected)

    def _toggle_volume(self):
        if self.volume_panel:
            self._close_volume()
            return
        panel = VolumePanel(self.content, self.theme, self.prefs["volume"])
        self.volume_panel = panel
        panel.dismiss.connect(self._close_volume)
        panel.level.connect(lambda value: self.backend.action("settings", {"volume": value}))
        panel.set_connected(getattr(self.backend, "audio_connected", False))
        panel.open_below(self.audio_badge)

    def _close_volume(self):
        if self.volume_panel:
            panel, self.volume_panel = self.volume_panel, None
            panel.hide()
            panel.flush()
            panel.deleteLater()

    def _shell(self, title="", subtitle=""):
        self._close_browser()
        self._close_volume()
        if self.page:
            self.layout_box.removeWidget(self.page)
            self.page.hide()
            self.page.deleteLater()
        self.page = QWidget()
        self.layout_box.addWidget(self.page)
        stack = column(self.page)
        t, p = self.theme, self.p
        self.content = QWidget()
        self.body = column(self.content, gap=p(18))
        self.body.setContentsMargins(p(32), p(32), p(32), p(26))
        stack.addWidget(self.content, 1)
        footer = QFrame()
        footer.setObjectName("footer")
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
            header.addWidget(t.glyph(self.mode, 44, self.menu[self.mode][2]))
            heading = t.label(title, 39, INK, True)
            header.addWidget(heading, 1)
            available = self.width() - 2 * p(32) - p(44) - p(16)
            badge = self._device_badge()
            header.addWidget(badge)
            available -= badge.sizeHint().width() + p(16)
            signal = WifiBadge(t, self.wifi, self.mode == "settings")
            header.addWidget(signal)
            available -= signal.sizeHint().width() + p(16)
            heading.setFont(t.font(39, True, title, available))
            self.body.addLayout(header)
        if subtitle:
            self.body.addWidget(t.label(subtitle, 24, SUBTLE))

    def _home(self):
        self._leave()
        self.mode = "home"
        self._shell()
        t, p = self.theme, self.p
        bar = row(gap=p(8))
        bar.addWidget(t.glyph("brand", 44))
        bar.addWidget(t.label("Tele Helper", 26, BLUE, True, wrap=False))
        bar.addStretch(1)
        bar.addWidget(self._device_badge())
        bar.addWidget(WifiBadge(t, self.wifi, True))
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
        for i, name in enumerate(self.menu):
            grid.addWidget(Tile(t, name, self._enter, self.menu), i // 2, i % 2)
        for i in range(3):
            grid.setRowStretch(i, 1)
        grid.setRowMinimumHeight(3, p(100))
        self.body.addLayout(grid, 1)

    def _leave(self):
        if self.shared:
            self.shared.close()
            self.shared = None
        self._end_edit()
        self._close_browser()
        self.speech_timer.stop()
        self.speech_labels.clear()
        self.mic_timeout.stop()
        self.wait_timer.stop()
        self.pending = None
        if self.active:
            self.active = False
            self.backend.action("leave", {})
        self.busy = False
        self.recording = False
        self.step = ""
        self.wifi_pane = None
        self.transcript = ""
        self.progress_choice = None
        self.preview = None
        self.status = None
        self.record = None
        self.web_reference = None
        self.assist_search = False
        self.deep = None
        self.deep_prompt = None
        self.source_card = None
        self.source_view = None
        self.controls = []
        self.can_review = False
        self.review_button = None
        self.sent_speech = False
        self.review_ready = False
        self.furigana = False

    def _back(self):
        if self.browser_panel:
            self._close_browser()
        elif self.volume_panel:
            self._close_volume()
        elif self.source_card:
            self._close_source()
        elif self.step == "camera":
            self._end_edit()
            self._settings()
        elif self.step == "wifi":
            self.wifi_pane.back()
        elif self.step == "ai_voice":
            self._enter("settings")
        elif self.step == "detail":
            self._history()
        elif self.step == "power-confirm":
            self._power_menu()
        elif self.step in ("level", "situation"):
            self._choices("language" if self.step == "level" else "level")
        elif self.step in ("lesson", "reviewing", "reviewed"):
            self._leave()
            self._choices(self._lesson_start_step())
            self._activate()
        else:
            self._home()

    def closeEvent(self, event):
        self._close_volume()
        self._leave()
        super().closeEvent(event)

    def _activate(self):
        self.active = True
        self.backend.action("enter", {"mode": self.mode})

    def _enter(self, mode):
        self._leave()
        self.mode = mode
        if mode == "remote":
            self._support_options()
            return
        if mode == "shutdown":
            self._power_menu()
        elif mode == "learn":
            self.lesson = {"practice": "study"}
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

    def _power_menu(self):
        self.step = "power-menu"
        self.status = None
        self._shell(self._menu_title(self.mode))
        t = self.theme
        self.body.addStretch()
        self.body.addWidget(t.label("전원을 어떻게 할까요?", 42, INK, True, CENTER))
        self.body.addWidget(t.label("휴대전화 전원은 그대로예요.", 28, SUBTLE, align=CENTER))
        self.body.addSpacing(self.p(36))
        self.body.addWidget(t.button("완전히 꺼짐", lambda: self._power_confirm("shutdown"),
                                     image="shutdown", tone="danger", name="poweroff", size=34, height=110))
        self.body.addWidget(t.label("이 기기가 꺼진 채로 있어요.", 27, SUBTLE, align=CENTER))
        self.body.addSpacing(self.p(24))
        self.body.addWidget(t.button("재부팅", lambda: self._power_confirm("reboot"),
                                     image="refresh", tone="primary", name="reboot", size=34, height=110))
        self.body.addWidget(t.label("잠시 꺼졌다가 자동으로 다시 켜져요.", 27, SUBTLE, align=CENTER))
        self.body.addStretch()
        self.body.addWidget(t.button("취소", self._home, name="cancel"))

    def _power_confirm(self, action):
        self.step = "power-confirm"
        off = action == "shutdown"
        icon = "shutdown" if off else "refresh"
        title = "기기를 끌까요?" if off else "다시 시작할까요?"
        text = "다시 사용하려면 직접 켜야 해요." if off else "잠시 기다리면 자동으로 다시 켜져요."
        self._shell(self._menu_title(self.mode))
        t = self.theme
        self.body.addStretch()
        self.body.addWidget(t.glyph(icon, 92, RED if off else BLUE), 0, CENTER)
        self.body.addWidget(t.label(title, 42, INK, True, CENTER))
        self.body.addWidget(t.label(text, 30, SUBTLE, align=CENTER))
        self.body.addStretch()
        self._status()
        self.body.addWidget(t.button("전원 끄기" if off else "지금 재부팅",
                                     lambda: self.backend.action(action, {}),
                                     tone="danger" if off else "primary", image=icon, name="confirm", height=94))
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
        self.preview.setObjectName("preview")
        self.body.addWidget(self.preview, stretch)
        self.position_hint = self.theme.label("", 24, TEAL, True, CENTER)
        self.position_hint.hide()
        self.body.addWidget(self.position_hint)

    def _support_options(self):
        self._shell(self._menu_title("remote"))
        t, p = self.theme, self.p
        self.body.addStretch()
        title = f"{with_particle(self.helper_name, '과/와')} 연결할까요?"
        self.body.addWidget(t.label(title, 36, INK, True, CENTER))
        self.body.addWidget(t.label("버튼을 누르면 음성 통화에 동의하고 연결해요.\nAI가 대화를 요약해 이력에 남겨요.", 24, SUBTLE, align=CENTER))
        for name, label, icon, explanation, callback in (
            ("device-manage", "기기 관리", "settings",
             "이 기기의 메뉴와 설정을 함께 봐요. 조작과 이력 보기는 통화 중 따로 허용해요.",
             partial(self._connect, True)),
            ("confirm", "폰 관리", "camera",
             f"카메라 화면이 {self.helper_name}에게 전달돼요. 휴대전화와 주변의 비밀번호 등 개인 정보는 가려 주세요.",
             self._connect),
        ):
            card = t.panel()
            body = column(card, p(18), p(12))
            body.addWidget(t.label(explanation, 25, INK))
            body.addWidget(t.button(label, callback, tone="primary", image=icon, name=name, height=92))
            self.body.addWidget(card)
        self.body.addStretch()
        self.body.addWidget(t.button("취소", self._home, name="cancel"))

    def _connect(self, device=False):
        self._shell(self._menu_title("remote"), "기기 관리  ·  음성 통화 중에 조작을 허용할 수 있어요."
                    if device else "폰 관리  ·  카메라 화면과 소리를 공유해요.")
        self._status("연결을 준비하고 있어요")
        if device:
            self.body.addWidget(self.theme.glyph("settings", 90, BLUE), 0, CENTER)
        else:
            self._phone(4)
        self.notes = Feed(self.theme)
        self.notes.setMinimumHeight(self.p(135))
        self.body.addWidget(self.notes, 1)
        self._note(f"{with_particle(self.helper_name, '이/가')} 남긴 메모가 여기에 보여요.")
        self.body.addWidget(self.theme.button("공유 끝내기", self._home, tone="danger",
                                              image="stop", name="disconnect"))
        if device:
            self.active = True
            self.backend.action("enter", {"mode": "remote", "device": True})
        else:
            self._activate()
        remote = getattr(self.backend, "remote", None)
        if device and remote and getattr(remote, "device", None):
            from .shared import SharedSession

            self.shared = SharedSession(self, remote.device)

    def _note(self, text):
        if self.notes.items.count():
            self.notes.discard(self.notes.items.itemAt(0).widget())
        panel = self.theme.panel()
        messages = column(panel, self.p(18), self.p(4))
        messages.addWidget(self.theme.label(f"{self.helper_name}의 메모", 23, BLUE, True))
        messages.addWidget(self.theme.label(text, 28, INK))
        self.notes.append(panel)

    def _language_row(self, language, topic="", level="", button=None):
        t, p = self.theme, self.p
        native = {"영어": "English", "일본어": "日本語"}[language]
        container = button if button is not None else t.panel()
        line = row(container, gap=p(14))
        line.setContentsMargins(p(24), p(16), p(24), p(16))
        size = 32 if button is not None else 28
        flag_label = QLabel()
        flag_label.setPixmap(flag(language, p(44 if button is not None else 38)))
        flag_label.setAlignment(CENTER)
        flag_label.setFixedWidth(p(88 if button is not None else 74))
        flag_label.setAccessibleName("🇺🇸" if language == "영어" else "🇯🇵")
        line.addWidget(flag_label)
        for caption, align in ((language, CENTER), (topic or native, LEFT)):
            divider = QFrame()
            divider.setObjectName("divider")
            divider.setFixedSize(p(2), p(32))
            line.addWidget(divider)
            label = t.label(caption, size, INK, True, align, False, furigana=caption == "日本語")
            line.addWidget(label, 0, align)
        line.addStretch()
        if level:
            line.addWidget(t.label(level, 25, TEAL, True, wrap=False), 0, Qt.AlignmentFlag.AlignRight)
        if button is not None:
            button.setAccessibleName(f"{language} | {native}")
            for child in button.findChildren(QWidget):
                child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        else:
            container.setAccessibleName(f"{flag_label.accessibleName()} | {language} | {topic or native}")
            self.body.addWidget(container)

    def _choices(self, step):
        self.step = step
        self.deep = None
        self.web_reference = None
        t = self.theme
        practice = self.lesson["practice"]
        self._shell("AI와 외국어 학습하기" if step == "language" else self._lesson_title())
        prompt, choices = LESSONS[step]
        if step == "language":
            self.body.addStretch()
            self.body.addWidget(t.label("어떻게 연습할까요?", 36, INK, True))
            for key, (title, hint) in PRACTICES.items():
                choose = partial(self.lesson.update, practice=key)
                self.body.addWidget(practice_button(t, key, title, hint, key == practice, choose))
        else:
            level = self.lesson["level"] if step == "situation" else ""
            self._language_row(self.lesson["language"], level=level)
        self.body.addStretch()
        self.body.addWidget(t.label(prompt, 36, INK, True))
        if step == self._lesson_start_step():
            hint = ("난이도를 누르면 주제 없이 자유롭게 대화해요." if practice == "conversation"
                    else "상황을 누르면 시작해요. 웹 참고를 켜면 인터넷에서 찾아봐요.")
            self.body.addWidget(t.label(hint, 24, SUBTLE))
            options = row(gap=self.p(16))
            self.web_reference = ReplyOption(t, "web-reference", 320)
            self.deep = ReplyOption(t, "deep", 320)
            for box in (self.web_reference, self.deep):
                box.setFixedHeight(self.p(82))
                options.addWidget(box)
            self.body.addLayout(options)
        grid = QGridLayout()
        grid.setSpacing(self.p(16))
        columns = 2 if step == "situation" else 1
        for i, choice in enumerate(choices):
            pick = partial(self._pick, step, choice)
            caption = {"초급": "초급  |  처음 시작해요", "하": "하  |  짧게 말해요",
                       "중": "중  |  대화를 이어 가요"}.get(choice, choice)
            button = t.button("" if step == "language" else caption, pick, height=126, size=32,
                              name=choice, width=312 if columns == 2 else 650)
            if step == "language":
                self._language_row(choice, button=button)
            grid.addWidget(button, i // columns, i % columns)
        self.body.addLayout(grid)
        self.body.addStretch()

    def _lesson_title(self):
        return "AI와 실제 회화" if self.lesson["practice"] == "conversation" else "AI와 외국어 학습"

    def _lesson_start_step(self):
        return "level" if self.lesson["practice"] == "conversation" else "situation"

    def _pick(self, step, choice):
        self.lesson[step] = choice
        if step == self._lesson_start_step():
            if self.lesson["practice"] == "conversation":
                # 학습 도중 뒤로 돌아와 회화로 바꿔도 이전 상황을 넘기지 않아요.
                self.lesson["situation"] = ""
            deep = self.deep.isChecked()
            web = self.web_reference.isChecked()
            self.step = "lesson"
            self._conversation()
            self.deep.setChecked(deep)
            self.web_reference.setChecked(web)
            self._begin_reply()
            self.backend.action("learn", {**self.lesson, "deep": deep, "web_required": web})
        else:
            self._choices("level" if step == "language" else "situation")

    def _conversation(self):
        t = self.theme
        title = self._menu_title(self.mode)
        subtitle = "AI가 말을 글로 바꿔요. 답변은 AI 음성이에요."
        if self.mode == "learn":
            title = self._lesson_title()
            self.furigana = self.lesson["language"] == "일본어"
            if self.lesson["situation"] == "호텔 체크인":
                subtitle = "AI와 연습해요. 실제 이름과 번호는 말하지 마세요."
        self.assist_search = self.mode == "assist" and getattr(self.backend, "assist_search", False)
        if self.mode == "assist":
            subtitle = "필요하면 인터넷 자료도 확인해요." if self.assist_search else "인터넷 검색 없이 연습해요."
            subtitle += "\n비밀번호와 인증번호는 가려 주세요."
        self._shell(title, subtitle)
        if self.mode == "assist":
            self._phone(5)
        elif self.mode == "learn":
            topic = self.lesson["situation"] or "프리토킹"
            self._language_row(self.lesson["language"], topic, self.lesson["level"])
        self.feed = Feed(t, self._open_source if self.mode == "assist" else None, self._web_action())
        self.feed.setMinimumHeight(self.p(170))
        self.body.addWidget(self.feed, 3)
        if self.mode == "assist":
            self._bubble("안내", "‘보내기’를 누른 순간의 사진만 AI에게 보내요. "
                         "휴대전화 주변의 개인 정보도 가려 주세요." if self.assist_search else
                         "연습용 답변이 나와요. 화면에 표시된 칸을 찾아보세요.")
        elif self.mode == "chat":
            self._bubble("안내", "‘웹 참고’를 누르면 인터넷에서 찾아봐요. 오늘 날씨는 알아서 검색해요. "
                         "장소를 물어보시면 지도로 보여 드려요.")
        self._status()
        if self.mode == "assist":
            self._suggestion()
            progress = row(gap=self.p(12))
            for label, message in (("했어요", "지시한 걸 했어요"), ("잘 안돼요", "잘 안돼요"),
                                   ("모르겠어요", "모르겠어요")):
                select = partial(self._select_progress, message)
                button = t.button(label, select, width=205, size=27, name=label)
                self.controls.append(button)
                progress.addWidget(button, 1)
            self.body.addLayout(progress)
        self._voice()
        if self.mode == "learn" and self.lesson["practice"] == "conversation":
            self.review_button = t.button("회화 끝내고 한국어 리뷰 보기", self._review,
                                          tone="soft", name="review", image="check", width=650)
            self.body.addWidget(self.review_button)
        self._sync()

    def _review(self):
        if (self.step != "lesson" or not self.review_ready or self.busy
                or self.recording or self.transcript):
            return
        self.step = "reviewing"
        self._begin_reply(review=True)
        self.backend.action("review", {})

    def _show_review(self, data):
        self.step = "reviewed"
        self._reply({**data, "review": True})
        for button in (self.record, self.web_reference, self.deep, self.review_button):
            button.hide()
        self.body.addWidget(self.theme.button("난이도 다시 고르기", self._back,
                                              tone="primary", name="another-lesson"))

    def _open_source(self, card):
        # 작은 대화창에 잘리지 않게 하단 탐색 버튼 위를 모두 쓴다.
        self.source_card = card
        self.content.hide()
        self.source_view = QWidget()
        self.page.layout().insertWidget(0, self.source_view, 1)
        t, p = self.theme, self.p
        layout = column(self.source_view, p(32), p(18))
        layout.addStretch()
        layout.addWidget(t.glyph("qr", 52), 0, CENTER)
        for text, size, ink in ((card.domain, 26, TEAL), (card.title, 32, INK)):
            if text:
                label = t.label(text, size, ink, True, CENTER)
                label.setAccessibleName(text)
                label.setText(label.fontMetrics().elidedText(text, Qt.TextElideMode.ElideMiddle, p(650)))
                layout.addWidget(label)
        layout.addWidget(card.detail)
        layout.addStretch()
        layout.addWidget(t.button("QR코드 접기", self._close_source, tone="primary", name="close-source"))

    def _open_map(self, query, speech_id=None):
        if self.mode not in ("chat", "history"):
            return
        from .maps import MapPanel

        self._browse(MapPanel, query, speech_id)

    def _web_action(self):
        if not getattr(self.backend, "offline", False):
            return self._open_web

    def _open_web(self, url):
        from .maps import BrowserPanel

        self._browse(BrowserPanel, url)

    def _browse(self, panel, target, speech_id=None):
        if (self.browser_panel or self.source_card or self.recording or self.busy
                or getattr(self.backend, "offline", False)):
            return
        self._close_volume()
        self.feed.jump.stop()
        self.browser_panel = panel(self.theme, target, self._close_browser)
        self.page.layout().insertWidget(0, self.browser_panel, 1)
        self.content.hide()
        if speech_id in self.speech_labels:
            self.browser_panel.speech_id = speech_id
            self.browser_panel.show_speech(self.speech_labels[speech_id].text())

    def _close_browser(self):
        if self.browser_panel:
            panel, self.browser_panel = self.browser_panel, None
            panel.stop()
            panel.hide()
            self.page.layout().removeWidget(panel)
            panel.deleteLater()
            self.content.show()

    def _show_speech(self, bubble, speech_id):
        label = self.theme.label("음성으로 합성 중.", 20, TEAL, True)
        label.setObjectName("speech-hint")
        bubble.layout().insertWidget(0, label)
        self.speech_labels[speech_id] = label
        if not self.speech_timer.isActive():
            self.speech_phase = 0
            self.speech_timer.start()

    def _animate_speech(self):
        self.speech_phase = (self.speech_phase + 1) % 4
        text = "음성으로 합성 중" + "." * (1, 2, 3, 2)[self.speech_phase]
        for speech_id, label in self.speech_labels.items():
            label.setText(text)
            if self.browser_panel and self.browser_panel.speech_id == speech_id:
                self.browser_panel.show_speech(text)

    def _speech_ready(self, speech_id):
        label = self.speech_labels.pop(speech_id, None)
        if label:
            label.hide()
            label.deleteLater()
        if self.browser_panel and self.browser_panel.speech_id == speech_id:
            self.browser_panel.show_speech("")
        if not self.speech_labels:
            self.speech_timer.stop()

    def _close_source(self):
        card = self.source_card
        card.toggle.setChecked(False)
        card.layout().addWidget(card.detail)
        self.source_view.hide()
        self.source_view.setParent(None)
        self.source_view.deleteLater()
        self.source_view = self.source_card = None
        self.content.show()

    def _suggestion(self):
        t, p = self.theme, self.p
        self.deep_prompt = t.panel(own=True)
        box = column(self.deep_prompt, p(18), p(12))
        box.addWidget(t.label("다음 답부터 더 깊이 생각해 볼까요?", 27, INK, True, CENTER))
        actions = row(gap=p(12))
        actions.addWidget(t.button("깊은 사고 켜기", lambda: self._choose_deep(True),
                                   tone="primary", name="deep-enable", height=78, width=294), 1)
        actions.addWidget(t.button("그대로 하기", lambda: self._choose_deep(False),
                                   name="deep-keep", height=78, width=294), 1)
        box.addLayout(actions)
        self.deep_prompt.hide()
        self.body.addWidget(self.deep_prompt)

    def _choose_deep(self, enabled):
        # 답변을 다시 보내지 않고 다음 질문에 쓸 선택만 바꾼다.
        self.deep.setChecked(enabled)
        self.deep_prompt.hide()
        self._sync()

    def _bubble(self, author, text, own=False, scroll=True, *, markdown=False):
        bubble = Bubble(self.theme, author, text, own, furigana=self.furigana, markdown=markdown)
        self.feed.append(bubble, scroll)
        return bubble

    def _begin_reply(self, *, review=False):
        self.busy = True
        self._message("")
        search = self.web_reference and self.web_reference.isChecked()
        self.wait_text = "웹에서 찾아보고 있어요" if search else "답변을 준비하고 있어요"
        if review:
            self.wait_text = "한국어 리뷰를 준비하고 있어요"
        elif self.deep.isChecked():
            self.wait_text = ("웹에서 찾아보고 있어요.\n" if search else "") + (
                "고성능 모델이라 응답 속도가 느릴 수 있습니다"
            )
        self.pending = self._bubble("AI", self.wait_text + "…", markdown=self.mode == "chat")
        self.dots = 0
        self.wait_timer.start()
        self._sync()

    def _animate_wait(self):
        self.dots = (self.dots + 1) % 3
        self.pending.message.setText(self.wait_text + ("…", ".", "..")[self.dots])

    def _reply(self, data):
        self.wait_timer.stop()
        self.busy = False
        self.can_review = True
        if self.review_button and self.sent_speech:
            self.review_ready = True
        self._message("")
        bubble = self.pending or self._bubble("AI", "", markdown=self.mode == "chat")
        self.pending = None
        self.feed.follow(bubble)
        queries = self._decorate_reply(bubble, data)
        speech_id = data.get("_speech_id")
        if speech_id:
            self._show_speech(bubble, speech_id)
        if len(queries) == 1 and data.get("map_query") == queries[0]:
            self._open_map(queries[0], speech_id)

    def _decorate_reply(self, bubble, data):
        tags = ["한국어 리뷰" if data.get("review") else "AI"]
        if data.get("mode") == "point":
            tags.append("동그라미")
        elif data.get("cell"):
            tags.append(f"{data['cell']} 칸")
        if data.get("sources"):
            tags.append("웹 참고")
        bubble.author.setText("  ·  ".join(tags))
        bubble.message.setText(data.get("text") or data.get("content", ""))
        if data.get("chart"):
            add_chart(self.theme, bubble.layout(), data["chart"], data.get("unit", ""))
        queries = []
        chat = self.mode == "chat" or (self.mode == "history" and self.current_record.get("mode") == "chat")
        if chat and data.get("sources") and not getattr(self.backend, "offline", False):
            options = data.get("map_candidates") or [data.get("map_query")]
            for option in options[:5] if isinstance(options, list) else []:
                query = confirmed_query(option, data.get("text") or data.get("content", ""))
                if query and query not in queries:
                    queries.append(query)
        if queries:
            t, p = self.theme, self.p
            if len(queries) > 1:
                bubble.layout().addWidget(t.label("지도에서 볼 곳을 눌러 주세요.", 23, TEAL, True))
            for n, place in enumerate(queries, 1):
                text = f"{n}. {place}" if len(queries) > 1 else "지도 다시 보기"
                caption = QFontMetrics(t.font(26, True)).elidedText(
                    text, Qt.TextElideMode.ElideMiddle, p(445))
                button = t.button(caption, partial(self._open_map, place, data.get("_speech_id")),
                                  image="map", height=72, tone="soft", width=550,
                                  size=26, name=f"map-place-{n}")
                button.setAccessibleName(f"{place} 지도 보기")
                bubble.layout().addWidget(button)
                self.feed.drag.watch(button)
        add_sources(self.theme, self.feed, data.get("sources", []))
        return queries

    def _voice(self):
        with_web = self.mode in ("chat", "learn")
        self.record = self.theme.button("눌러서 말하기", self._toggle, tone="primary",
                                        name="record", image="record", height=92,
                                        width=250 if with_web else 0)
        if self.mode == "reserve":
            self.body.addWidget(self.record)
            return
        line = row(gap=self.p(10))
        line.addWidget(self.record, 1)
        if with_web:
            self.web_reference = ReplyOption(self.theme, "web-reference", 174)
            self.web_reference.setFixedHeight(self.record.height())
            line.addWidget(self.web_reference)
        self.deep = ReplyOption(self.theme, "deep", 200 if with_web else 222)
        self.deep.setFixedHeight(self.record.height())
        line.addWidget(self.deep)
        self.body.addLayout(line)
        self.submit = self.theme.button("보내기", self._accept, tone="primary",
                                        name="send", image="check")
        self.submit.hide()
        self.body.addWidget(self.submit)

    def _select_progress(self, message):
        if self.busy or self.recording or self.transcript:
            return
        self.progress_choice = self.transcript = message
        self.draft = self._bubble("보내기를 누르면 지금 화면을 찍어요", message, own=True)
        self._sync()

    def _toggle(self):
        if self.progress_choice:
            self.feed.discard(self.draft)
            self.progress_choice = None
            self.transcript = ""
            self._message("")
            self._sync()
            return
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
            self._send(self.transcript, retry=self.progress_choice == "잘 안돼요")

    def _send(self, text, *, retry=False):
        if self.busy or self.recording or self.step in ("reviewing", "reviewed"):
            return
        if self.mode == "assist" and not self.phone_visible:
            self._message("카메라 화면이 나오면 다시 보내 주세요.", error=True)
            return
        if self.transcript:
            self.feed.discard(self.draft)
        self._bubble("나", text, own=True)
        self.transcript = ""
        self.progress_choice = None
        data = {"text": text, "deep": self.deep.isChecked()}
        if retry:
            data["retry"] = True
        if self.web_reference:
            data["web_required"] = self.web_reference.isChecked()
        if self.review_button:
            self.sent_speech = True
        self._begin_reply()
        self.backend.action("send", data)

    def _sync(self):
        if self.step == "power-confirm":
            for name in ("confirm", "cancel"):
                self.page.findChild(QAbstractButton, name).setEnabled(not self.busy)
            return
        if self.step == "ai_voice":
            self._sync_sample()
            return
        if self.recording:
            if not self.mic_timeout.isActive():
                self.mic_timeout.start()
        else:
            self.mic_timeout.stop()
        suggesting = self.deep_prompt is not None and not self.deep_prompt.isHidden()
        for control in self.controls:
            control.setVisible(self.can_review and not self.transcript and not suggesting)
            control.setEnabled(not (self.busy or self.recording))
        if not self.record or self.step == "reviewed":
            return
        pending = bool(self.transcript)
        if self.review_button:
            self.review_button.setVisible(not pending)
            self.review_button.setEnabled(self.review_ready and not (self.busy or self.recording))
        self.record.setEnabled(not suggesting and (not self.busy or self.recording))
        if self.mode in ("chat", "learn", "assist"):
            for card in self.feed.findChildren(SourceCard):
                if self.mode == "assist":
                    card.toggle.setEnabled(not (self.recording or self.busy))
                if card.web:
                    card.web.setEnabled(not (self.recording or self.busy))
            for button in self.feed.findChildren(QAbstractButton):
                if button.objectName().startswith("map-place-"):
                    button.setEnabled(not (self.recording or self.busy))
        if self.web_reference:
            self.web_reference.setEnabled(not self.busy)
        if self.deep:
            self.deep.setEnabled(not self.busy and not suggesting)
        if self.progress_choice:
            caption, glyph = "선택 취소", "back"
        elif self.recording:
            caption, glyph = "말하기 끝내기", "stop"
        else:
            caption, glyph = "다시 말하기" if pending else "눌러서 말하기", "record"
        self.record.setText(" " + caption)
        self.record.setAccessibleName(caption)
        self.theme.draw_icon(self.record, glyph)
        if self.mode == "reserve":
            self.booking.setEnabled(pending and not self.busy)
        else:
            self.submit.setVisible(pending)
            self.submit.setEnabled(not self.busy)

    def _frame(self, image):
        if not self.active or not self.preview:
            return
        self.phone_visible = isinstance(image, QImage) and not image.isNull()
        cropped = any(self.prefs["framing"])
        hint = ("설정한 화면이에요. 주변도 확인해 주세요." if cropped else
                "카메라 전체 화면이에요. 주변도 함께 보여요.") if self.phone_visible and self.step != "camera" else ""
        if hint != self.position_hint.text():
            self.position_hint.setText(hint)
            self.position_hint.setVisible(bool(hint))
        if not self.phone_visible:
            self.preview.setText("공유가 끝났어요." if self.mode == "remote" and self.status and "끝났어요" in self.status.text()
                                 else "카메라 화면을 기다리고 있어요.")
            return
        self.preview.setPixmap(QPixmap.fromImage(image).scaled(
            self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))

    def _reserve(self):
        t = self.theme
        self._shell(self._menu_title("reserve"), "원하는 시간을 고르고 도움이 필요한 내용을 말해 주세요.")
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
        self.booking = t.button(f"{self.helper_name}에게 예약 요청 보내기", self._book, tone="primary",
                                image="reserve", name="book", height=92, width=656)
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
        self._shell(self._menu_title("reserve"))
        self.body.addStretch()
        self.body.addWidget(self.theme.glyph("check", 84, TEAL), 0, CENTER)
        self.body.addWidget(self.theme.label(text, 34, INK, True, CENTER))
        self.body.addStretch()
        self.body.addWidget(self.theme.button("홈으로", self._home, tone="primary", image="home"))

    def _settings(self):
        t, p = self.theme, self.p
        self._shell("설정")
        self.body.setSpacing(p(12))
        devices = row(gap=p(16))
        self.debug_box = ReplyOption(t, "debugging", 180)
        self.debug_box.setFixedHeight(p(78))
        self.debug_box.setChecked(getattr(self.backend, "mock", False))
        self.debug_box.setEnabled(not getattr(self.backend, "offline", False))
        self.debug_box.clicked.connect(self._set_debugging)
        devices.addWidget(self.debug_box)
        self.status = t.label(self._device_note(), 22, SUBTLE, True, LEFT)
        devices.addWidget(self.status, 1)
        self.body.addLayout(devices)
        appearance = t.panel()
        body = column(appearance, p(18), p(10))
        line = row(gap=p(12))
        line.addWidget(t.label("화면 모드", 28, INK, True, wrap=False))
        line.addStretch()
        self.sun_times = t.label(self._sun_caption(), 22, SUBTLE, wrap=False)
        line.addWidget(self.sun_times)
        body.addLayout(line)
        options = row(gap=p(12))
        for mode, label in (("light", "라이트"), ("dark", "다크"), ("auto", "자동")):
            selected = self.prefs["theme"] == mode
            button = t.button(
                label, lambda m=mode: self._choose_theme(m), name="theme-" + mode,
                image="check" if selected else mode, tone="primary" if selected else "soft",
                width=192, size=28,
            )
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setChecked(selected)
            options.addWidget(button, 1)
        body.addLayout(options)
        body.addWidget(t.label("자동은 해가 뜨면 밝게, 지면 어둡게 바뀌어요.", 23, SUBTLE))
        self.body.addWidget(appearance)

        dimming = t.panel()
        body = column(dimming, p(18), p(10))
        title = "안 쓸 때 화면 어둡게"
        line = row(gap=p(12))
        line.addWidget(t.label(title, 28, INK, True, wrap=False))
        line.addStretch()
        line.addWidget(t.label("0분이면 사용 안 함", 22, SUBTLE, wrap=False))
        body.addLayout(line)
        controls, minutes = stepper(t, "idle_minutes", lambda d: self._adjust("idle_minutes", d), title)
        body.addLayout(controls)
        self.body.addWidget(dimming)
        self.values = {"idle_minutes": minutes}
        adjustments = t.panel()
        group = column(adjustments, p(16), p(12))
        self._setting_row("deep_after", "깊은 사고 제안", group, "‘잘 안돼요’ 연속")
        for key, label in (("font", "글자 크기"), ("volume", "기기 소리"), ("gain", "마이크 증폭")):
            self._setting_row(key, label, group)
        self.body.addWidget(adjustments)
        self._show_values()
        self.body.addStretch()
        actions = row(gap=p(14))
        actions.addWidget(t.button("카메라", self._camera_settings, tone="soft",
                                   name="camera", image="camera", width=149, size=25), 10)
        actions.addWidget(t.button("와이파이", self._wifi_settings, tone="soft",
                                   name="wifi", width=145, size=25), 9)
        actions.addWidget(t.button("AI 목소리", self._voice_settings, tone="soft",
                                   name="ai-voice", image="voice", width=190, size=25), 12)
        actions.addWidget(t.button("완료", self._home, tone="primary", name="done"), 7)
        self.body.addLayout(actions)

    def _camera_settings(self):
        from .camera import FramingEditor

        self.step = "camera"
        self._shell("카메라 범위와 회전", "각 가장자리에서 잘라낼 양을 정하세요. 뒤로 가면 취소돼요.")
        self._phone(1)
        self._status("저장하면 AI 지원과 가족 통화에 함께 적용돼요.")
        self.editor = FramingEditor(self.theme, self.prefs["framing"],
                                    lambda f: self.backend.action("camera-preview", {"framing": f}),
                                    self._save_frame)
        self.body.addWidget(self.editor)
        self.backend.action("camera-open", {})

    def _save_frame(self, framing):
        self.backend.action("settings", {"framing": framing})
        if self.prefs["framing"] == framing:
            self._back()

    def _end_edit(self):
        if getattr(self, "step", "") == "camera":
            self.editor.refresh.stop()
            self.backend.action("camera-close", {})
            self.preview = None
            self.step = ""

    def _device_note(self):
        if getattr(self.backend, "offline", False):
            return "오프라인 연습 중에는 모의 장치를 써요."
        if getattr(self.backend, "mock", False):
            return "SSH 업데이트용 모의 입력\n끄면 실제 카메라와 소리를 써요."
        usb = getattr(self.backend, "usb", None)
        return "실제 입출력 모드\n" + (usb.status if usb else "기본 소리 장치 사용")

    def _set_debugging(self, checked):
        self.backend.action("settings", {"debugging": checked})
        self.debug_box.setChecked(getattr(self.backend, "mock", False))

    def _wifi_settings(self):
        self.step = "wifi"
        self._shell("와이파이")
        self.status = None
        self.wifi_pane = WifiPane(self.theme, self.wifi, lambda: self._enter("settings"))
        self.body.addWidget(self.wifi_pane, 1)

    def _setting_row(self, key, label, group=None, hint=""):
        t, p = self.theme, self.p
        line = row(gap=p(12))
        heading = column()
        heading.addWidget(t.label(label, 28, INK, True, wrap=False))
        if hint:
            heading.addWidget(t.label(hint, 21, SUBTLE, wrap=False))
        line.addLayout(heading, 2)
        buttons, value = stepper(t, key, lambda d: self._adjust(key, d), label)
        line.addLayout(buttons, 3)
        self.values[key] = value
        if group is not None:
            group.addLayout(line)
        else:
            panel = t.panel()
            line.setContentsMargins(p(22), p(14), p(22), p(14))
            panel.setLayout(line)
            self.body.addWidget(panel)

    def _voice_settings(self):
        t, p = self.theme, self.p
        self.step = "ai_voice"
        self._shell("AI 목소리 설정")
        self.body.setSpacing(p(10))
        self.values = {}
        self.choices = []
        self.samples = []
        self.engines = {}
        selected = "openai" if self.prefs.get("tts_engine") == "openai" else "local"
        engines = row(gap=p(14))
        notice = "OpenAI로 읽으면 글이 전송돼요. 요금이 들 수 있어요."
        for engine, label in (("local", "기기에서 읽기"), ("openai", "OpenAI로 읽기")):
            active = selected == engine
            button = t.button(label, partial(self._choose_engine, engine), name="tts-" + engine,
                              tone="primary" if active else "soft", image="check" if active else "",
                              width=320, height=80)
            if engine == "openai":
                button.setAccessibleDescription(notice)
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setChecked(active)
            self.engines[engine] = button
            engines.addWidget(button, 1)
        self.body.addLayout(engines)
        self.body.addWidget(t.label(notice, 22, SUBTLE))

        adjustments = t.panel()
        group = column(adjustments, p(16), p(12))
        self._setting_row("ai_speed", "말하는 속도", group)
        self._setting_row("ai_volume", "목소리 크기", group)
        self.body.addWidget(adjustments)
        voices = LOCAL_VOICES if selected == "local" else VOICES
        current = self.prefs["ai_voice"] if self.prefs["ai_voice"] in voices else voices[0]
        if selected == "local":
            self._local_voices(current)
        else:
            self._online_voices(current)
        self.body.addWidget(t.button("설정으로 돌아가기", self._back, name="voice-done"))
        self._sync_sample()

    def _choose_engine(self, engine):
        current = "openai" if self.prefs.get("tts_engine") == "openai" else "local"
        if not self.busy and engine != current:
            # 저장에 실패해도 실제 읽기 방식과 선택 표시가 어긋나지 않게 해요.
            self.engines[current].setChecked(True)
            self.backend.action("settings", {"tts_engine": engine})

    def _local_voices(self, current):
        t, p = self.theme, self.p
        panel = t.panel()
        body = column(panel, p(18), p(10))
        headings = row()
        headings.setContentsMargins(p(46), 0, p(12), 0)
        for _, label in SAMPLE_LANGUAGES:
            headings.addWidget(t.label(label, 24, SUBTLE, True, CENTER, False), 1)
        body.addLayout(headings)
        for voice in LOCAL_VOICES:
            selected = voice == current
            button = t.button("", lambda v=voice: self.backend.action("settings", {"ai_voice": v}),
                              name="voice-" + voice, height=86)
            button.setProperty("choice", True)
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setChecked(selected)
            labels = LOCAL_LABELS[voice]
            button.setAccessibleName(", ".join(
                f"{language} {name}" for (_, language), name in zip(SAMPLE_LANGUAGES, labels)
            ))
            line = row(button)
            line.setContentsMargins(p(12), 0, p(12), 0)
            if selected:
                line.addWidget(t.glyph("check", 34))
            else:
                line.addSpacing(p(34))
            for name in labels:
                line.addWidget(t.label(name, 28, BLUE if selected else INK, True, CENTER, False), 1)
            for child in button.findChildren(QWidget):
                child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            body.addWidget(button)
            self.choices.append(button)
        self.body.addWidget(panel)
        self.body.addStretch()
        self._status()
        previews = row(gap=p(14))
        for code, label in SAMPLE_LANGUAGES:
            title = "영어 듣기" if code == "en" else label + " 듣기"
            button = t.button(title, partial(self._play_sample, code), image="voice",
                              name="voice-sample-" + code, tone="primary", height=92, width=208)
            button.setAccessibleName(label + " 미리 듣기")
            previews.addWidget(button, 1)
            self.samples.append(button)
        self.body.addLayout(previews)

    def _online_voices(self, current):
        t, p = self.theme, self.p
        panel = t.panel()
        body = column(panel, p(18), p(10))
        body.addWidget(t.label("목소리 고르기", 28, INK, True))
        grid = QGridLayout()
        grid.setSpacing(p(10))
        for i, voice in enumerate(VOICES):
            selected = voice == current
            button = t.button(
                VOICE_LABELS[voice], lambda v=voice: self.backend.action("settings", {"ai_voice": v}),
                name="voice-" + voice,
                image="check" if selected else "", tone="primary" if selected else "soft",
                height=86, width=296,
            )
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setChecked(selected)
            grid.addWidget(button, i // 2, i % 2)
            self.choices.append(button)
        body.addLayout(grid)
        self.body.addWidget(panel)
        self._status()
        self.body.addStretch()
        self.sample = t.button("목소리 미리 듣기", self._play_sample, image="voice",
                               name="voice-sample", tone="primary", height=92)
        self.body.addWidget(self.sample)
        self.samples.append(self.sample)

    def _play_sample(self, language=None):
        if not self.busy:
            self.busy = True
            self._sync_sample()
            self.backend.action("voice_sample", {"language": language} if language else {})

    def _sync_sample(self):
        self._show_values()
        for button in (*self.engines.values(), *self.choices):
            button.setEnabled(not self.busy)
        audible = self.prefs["volume"] > 0 and self.prefs["ai_volume"] > 0
        for button in self.samples:
            button.setEnabled(audible and not self.busy)
        if not self.prefs["volume"]:
            self._message("듣고 싶으면 설정에서 기기 소리를 높여 주세요.")
        elif not self.prefs["ai_volume"]:
            self._message("목소리 크기를 높이면 AI가 답을 읽어 줘요.")
        elif not self.status.text():
            self._message("목소리를 고르면 바로 저장돼요." if self.prefs.get("tts_engine") == "openai"
                          else "한 줄을 고르면 세 언어의 목소리가 저장돼요.")

    def _choose_theme(self, mode):
        if self.prefs["theme"] != mode:
            self.backend.action("settings", {"theme": mode})

    def _show_values(self):
        for key, label in self.values.items():
            value = self.prefs[key]
            if key == "idle_minutes":
                label.setText(f"{value}분 뒤" if value else "0분  ·  사용 안 함")
            elif key == "deep_after":
                label.setText(f"{value}회" if value else "끔")
            else:
                label.setText(f"{value}%")
            for suffix, bound in zip(("minus", "plus"), LIMITS[key]):
                self.page.findChild(QWidget, f"{key}-{suffix}").setEnabled(not self.busy and value != bound)

    def _adjust(self, key, direction):
        low, high = LIMITS[key]
        step = 1 if key in ("idle_minutes", "deep_after") else 10
        value = max(low, min(high, self.prefs[key] + direction * step))
        if value != self.prefs[key]:
            self.backend.action("settings", {key: value})

    def _history(self):
        self.step = "list"
        self.furigana = False
        self._shell("지원 이력 보기", "항목을 누르면 자세한 내용을 볼 수 있어요.")
        self.feed = Feed(self.theme)
        self.body.addWidget(self.feed, 1)
        self._status()
        if not self.records:
            self._bubble("지원 이력", "아직 저장된 내용이 없어요.")
        for record in self.records:
            mode = record.get("mode")
            heading = self._menu_title(mode) if mode in self.menu else "도움"
            date = record.get("date", "")
            button = article(self.theme, f"{date}  ·  {heading}", record["title"],
                             lambda item=record: self._detail(item))
            self.feed.append(button, scroll=False)

    def _detail(self, record):
        self.step = "detail"
        self.current_record = record
        self.status = None
        self._shell("지원 이력 보기", record.get("date", ""))
        self.feed = Feed(self.theme, open_web=self._web_action())
        self.body.addWidget(self.feed, 1)
        messages = record.get("messages", [])
        # 예전 학습 이력은 언어 정보가 없어서 일본어 한자가 있을 때만 읽는 법을 붙여요.
        language = messages[0].get("language") if messages else None
        self.furigana = record.get("mode") == "learn" and language in (None, "일본어")
        # 회화 리뷰가 요약으로도 저장되면 마지막 말풍선에서 한 번만 보여 줘요.
        if (record.get("mode") == "learn" and messages and messages[-1].get("review")
                and record["summary"] == messages[-1]["content"]):
            self.feed.append(self.theme.label(record["title"], 30, INK, True), scroll=False)
        else:
            self._bubble(record["title"], record["summary"], scroll=False)
        for message in messages:
            own = message["role"] == "user"
            other = self.helper_name if record.get("mode") == "remote" else "AI"
            bubble = self._bubble("나" if own else other, message["content"], own, scroll=False,
                                  markdown=not own and record.get("mode") == "chat")
            if not own and record.get("mode") in ("chat", "assist", "learn"):
                self._decorate_reply(bubble, message)

    def _message(self, text, error=False):
        if self.status:
            self.status.setText(text)
            self.status.setProperty("ink", RED if error else SUBTLE)
            self.status.style().unpolish(self.status)
            self.status.style().polish(self.status)
            self.status.setVisible(bool(text))

    def _event(self, kind, data):
        if kind == "speech_ready":
            self._speech_ready(data.get("_speech_id"))
            return
        if kind == "usb":
            self._update_audio_badge()
            if self.mode == "settings" and not self.step and self.status:
                self._message(self._device_note())
            return
        if kind == "settings":
            changed = {key for key, value in data.items() if self.prefs.get(key) != value}
            self.prefs.update(data)
            self.theme.font_percent = self.prefs["font"]
            self._apply_theme(korean_time())
            if self.mode == "settings":
                if self.step in ("wifi", "camera"):
                    return
                if self.step == "ai_voice":
                    if changed & {"tts_engine", "ai_voice", "font"}:
                        self._voice_settings()
                    else:
                        self._message("")
                        self._sync_sample()
                elif changed & {"font", "theme", "debugging"}:
                    self._settings()
                else:
                    self._show_values()
            return
        if not self.active:
            return
        if kind == "partial":
            if self.pending and data.get("text"):
                self.wait_timer.stop()
                self.feed.follow(self.pending)
                self.pending.message.setText(data["text"])
            return
        if kind == "suggest_deep":
            if (self.mode == "assist" and self.can_review and self.prefs["deep_after"]
                    and not (self.busy or self.recording or self.transcript or self.deep.isChecked())):
                self.deep_prompt.show()
        elif kind == "notice":
            self._message(data["text"], True)
        elif kind in ("status", "error"):
            if kind == "status" and self.pending and data.get("busy"):
                return
            self.busy = bool(data.get("busy"))
            if kind == "error":
                self.recording = False
                if self.step == "reviewing":
                    self.step = "lesson"
                if self.pending:
                    self.wait_timer.stop()
                    self.feed.discard(self.pending)
                    self.pending = None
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
        elif kind == "review" and self.step == "reviewing":
            self._show_review(data)
        elif kind == "reply" and self.record and self.mode != "reserve":
            self._reply(data)
        elif kind == "note" and self.mode == "remote":
            self._note(data["text"])
        elif kind == "reserved" and self.mode == "reserve":
            self._reserved(data["text"])
        elif kind == "history" and self.mode == "history":
            self.records = data["items"]
            if self.step == "list":
                self._history()
            elif self.step == "detail" and not self.browser_panel and "id" in self.current_record:
                for item in self.records:
                    if item.get("id") == self.current_record["id"] and item != self.current_record:
                        self._detail(item)
                        break
        self._sync()
