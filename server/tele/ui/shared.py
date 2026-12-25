"""Consent and a restricted view of Tele Helper inside a family call."""

from PyQt6.QtCore import QObject, QPoint, QSize, QTimer, pyqtSignal
from PyQt6.QtWidgets import QAbstractButton, QWidget

from ..store import LIMITS, LOCAL_VOICES, VOICES
from .volume import VolumeSlider
from .widgets import ArticleButton, CENTER, TEAL, column, row
from .window import Window


MENUS = {"settings", "assist", "chat", "learn", "reserve", "history"}
EDITABLE = {*LIMITS, "theme", "ai_voice", "framing"}
BUTTONS = {
    *MENUS, "home", "back", "done", "camera", "ai-voice", "voice-done",
    "theme-light", "theme-dark", "theme-auto", "study", "conversation",
    "영어", "일본어", "초급", "하", "중", "web-reference", "deep",
    "camera-reset", "camera-rotate", "camera-save",
    *("voice-" + name for name in LOCAL_VOICES + VOICES),
    *(key + suffix for key in (*LIMITS, "day", "time", "camera-left", "camera-right",
                               "camera-top", "camera-bottom", "camera-angle")
      for suffix in ("-minus", "-plus")),
}


class SharedBackend(QObject):
    changed = pyqtSignal(str, dict)
    frame = pyqtSignal(object)

    def __init__(self, backend, parent):
        super().__init__(parent)
        self.backend = backend
        self.preferences = backend.preferences
        self.helper_name = getattr(backend, "helper_name", "가족")
        self.mock = backend.mock
        self.audio_connected = getattr(backend, "audio_connected", False)
        self.assist_search = getattr(backend, "assist_search", False)
        self.enabled = True
        backend.frame.connect(self.frame)
        backend.changed.connect(self.forward)

    def forward(self, event, data):
        if self.enabled and event == "settings":
            self.preferences = data
            self.changed.emit(event, data)

    def action(self, name, data):
        if self.enabled and name == "enter" and data["mode"] == "history":
            try:
                self.changed.emit("history", {"items": self.backend.db.history()})
            except Exception:
                self.changed.emit("error", {"text": "저장된 이력을 읽지 못했어요."})
            return
        # 화면을 둘러봐도 새 통화, 녹음, 결제되는 AI 요청, 예약 발송은 시작하지 않아요.
        if self.enabled and ((name == "settings" and set(data) <= EDITABLE)
                             or name in ("camera-open", "camera-preview", "camera-close")):
            self.backend.action(name, data)


class SharedWindow(Window):
    def _web_action(self):
        return None

    def _open_map(self, *args):
        pass

    def _enter(self, mode):
        if mode in MENUS:
            super()._enter(mode)

    def _pick(self, step, choice):
        if step != self._lesson_start_step():
            super()._pick(step, choice)

    def _wifi_settings(self):
        pass

    def _toggle_volume(self):
        pass

    def targets(self):
        result = []
        for button in self.page.findChildren(QAbstractButton):
            name = button.objectName()
            if self.mode == "history" and self.step == "list" and isinstance(button, ArticleButton):
                result.append(button)
                continue
            if name not in BUTTONS or (self.mode == "learn" and self.step == self._lesson_start_step()
                                       and name not in {"back", "home", "deep", "web-reference"}):
                button.setEnabled(False)
            elif button.isVisible() and button.isEnabled():
                result.append(button)
        if self.step == "camera":
            result.extend(self.editor.sliders)
        return result

    def signature(self):
        return (self.page, tuple(self.prefs.items()), tuple(
            (w, w.mapTo(self, QPoint()), w.size(), w.value() if isinstance(w, VolumeSlider) else w.isChecked())
            for w in self.targets()), getattr(self, "slot", None),
                self.feed.verticalScrollBar().value() if self.mode == "history" else None)

    def tap(self, x, y):
        if x == "scroll":
            if self.mode == "history":
                bar = self.feed.verticalScrollBar()
                bar.setValue(bar.value() + y * max(1, int(bar.pageStep() * .74)))
            return
        point = QPoint(int(x * self.width()), int(y * self.height()))
        target = self.childAt(point)
        allowed = self.targets()
        while target and target != self:
            if target in allowed:
                if isinstance(target, VolumeSlider):
                    target.move_to(target.mapFrom(self, point).x())
                else:
                    target.click()
                return
            target = target.parentWidget()


class SharedSession(QObject):
    def __init__(self, window, device):
        super().__init__(window)
        self.window, self.device = window, device
        self.view = self.panel = self.previous = None
        self.request = QWidget()
        t = window.theme
        layout = column(self.request, gap=t.px(8))
        layout.addWidget(t.label("가족이 메뉴와 설정을 눌러도 될까요?\n대화와 지원 이력을 볼 수 있고\n카메라 범위를 넓혀 주변도 볼 수 있어요.",
                                 24, TEAL, True, CENTER))
        buttons = row(gap=t.px(12))
        buttons.addWidget(t.button("거절", self.revoke, name="control-deny", height=76))
        buttons.addWidget(t.button("이번 통화만 허용", self.allow, name="control-allow",
                                   height=76, width=360, tone="primary"))
        layout.addLayout(buttons)
        window.body.insertWidget(window.body.count() - 1, self.request)
        self.request.hide()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(135)
        self.ticks = 0

    def allow(self):
        if not self.device.allow():
            return
        w, t = self.window, self.window.theme
        w._close_volume()
        self.request.hide()
        self.panel = QWidget()
        body = column(self.panel, gap=t.px(5))
        bar = row(gap=t.px(10))
        bar.addWidget(t.label("가족이 조작 중", 24, TEAL, True, CENTER, False), 10)
        bar.addWidget(t.button("조작 중지", self.revoke, name="control-revoke", width=195, height=76, tone="soft"), 9)
        bar.addWidget(t.button("공유 끝내기", w._home, name="control-hangup", width=223, height=76, tone="danger"), 10)
        body.addLayout(bar)
        backend = SharedBackend(w.backend, self.panel)
        self.view = SharedWindow(backend, QSize(w.width(), w.height() - t.px(86)), wifi=w.wifi)
        self.view.location = w.location
        body.addWidget(self.view, 1)
        w.page.hide()
        w.layout_box.addWidget(self.panel)
        self.view.targets()

    def revoke(self):
        self.device.stop()
        self.request.hide()
        if self.view:
            self.view._leave()
            self.view.backend.enabled = False
            self.view.clock.stop()
            self.panel.hide()
            self.window.layout_box.removeWidget(self.panel)
            self.panel.deleteLater()
            self.view = self.panel = self.previous = None
            self.window.page.show()

    def close(self):
        self.timer.stop()
        self.revoke()
        self.deleteLater()

    def poll(self):
        state, tap = self.device.poll()
        if self.view and state != "active":
            self.revoke()
        self.request.setVisible(state == "pending")
        if not self.view:
            return
        view = self.view
        current = view.signature()
        if tap and current == self.previous:
            view.tap(*tap)
            self.previous = None
            view.targets()
            return
        self.ticks += 1
        changed = current != self.previous
        if changed or tap or view.preview or self.ticks % 35 == 0:
            self.device.capture(view.grab().toImage(), changed)
            self.previous = current
