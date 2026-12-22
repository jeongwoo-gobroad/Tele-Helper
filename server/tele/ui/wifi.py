"""Parent-facing Wi-Fi status and touch setup."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFontMetrics
from PyQt6.QtWidgets import QSizePolicy, QWidget

from ..wifi import Status, WifiError, validate_password
from .widgets import BLUE, CENTER, INK, RED, SUBTLE, TEAL, Feed, column, row
from .wifi_keyboard import WifiKeyboard


def signal_level(strength):
    if strength >= 65:
        return "wifi", "강함"
    if strength >= 35:
        return "wifi-mid", "보통"
    return "wifi-low", "약함"


class WifiBadge(QWidget):
    def __init__(self, theme, monitor, caption):
        super().__init__()
        self.setObjectName("wifi-status")
        self.theme = theme
        layout = row(self, gap=theme.px(6))
        self.symbol = theme.glyph("wifi", 34)
        layout.addWidget(self.symbol)
        self.text = theme.label("", 21, TEAL, True, wrap=False)
        if caption:
            layout.addWidget(self.text)
        else:
            self.text.setParent(self)
            self.text.hide()
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        self.update_status(monitor.current if monitor else Status("unavailable"))
        if monitor:
            monitor.changed.connect(self.update_status)

    def update_status(self, status):
        art, color = "wifi-off", SUBTLE
        if status.state == "connected":
            art, level = signal_level(status.strength)
            label = "약함" if level == "약함" else "연결됨"
            color = TEAL
            description = "와이파이 연결됨, 신호 " + level
        else:
            label = {"checking": "확인 중", "disabled": "꺼짐", "disconnected": "미연결"}.get(
                status.state, "확인 불가")
            if status.state == "checking":
                art = "wifi"
            elif not status.wired:
                color = RED
            description = "와이파이 " + label
        self.setAccessibleName(description)
        self.symbol.setProperty("tint", color)
        self.theme.draw_icon(self.symbol, art)
        self.text.setText(label)
        self.text.setProperty("ink", color)
        self.text.style().unpolish(self.text)
        self.text.style().polish(self.text)


class WifiPane(QWidget):
    def __init__(self, theme, monitor, done):
        super().__init__()
        self.theme, self.monitor, self.done = theme, monitor, done
        self.body = column(self)
        self.screen = self.keyboard = self.choice = self.signal_label = None
        self.networks = []
        self.notice = None
        self.state = monitor.current if monitor else Status("unavailable")
        if monitor:
            monitor.finished.connect(self._finished)
            monitor.changed.connect(self._status)
        self.refresh()

    def _reset(self):
        if self.screen:
            self.body.removeWidget(self.screen)
            self.screen.hide()
            self.screen.deleteLater()
        self.screen = QWidget()
        self.body.addWidget(self.screen)
        self.keyboard = self.choice = self.signal_label = None
        return column(self.screen, gap=self.theme.px(18))

    def _status(self, status):
        changed = (self.state.state, self.state.ssid, self.state.wired) != (status.state, status.ssid, status.wired)
        self.state = status
        if changed and not self.monitor.busy and not self.choice and self.isVisible():
            self.refresh()
        elif self.signal_label and status.state == "connected":
            self.signal_label.setText("연결된 와이파이   ·   신호 " + signal_level(status.strength)[1])

    def _name(self, ssid, size, width):
        t = self.theme
        label = t.label("", size, INK, True, wrap=False)
        label.setFont(t.font(size, True, ssid, t.px(width)))
        label.setText(QFontMetrics(label.font()).elidedText(ssid, Qt.TextElideMode.ElideRight, t.px(width)))
        label.setAccessibleName(ssid)
        return label

    def _summary(self):
        t, s = self.theme, self.state
        box = t.panel(own=True)
        layout = column(box, t.px(22), t.px(5))
        if s.state == "connected":
            _, level = signal_level(s.strength)
            self.signal_label = t.label("연결된 와이파이   ·   신호 " + level, 23, BLUE, True)
            layout.addWidget(self.signal_label)
            layout.addWidget(self._name(s.ssid or "이름 없음", 33, 600))
        else:
            text = {"checking": "연결을 확인하고 있어요", "disabled": "와이파이가 꺼져 있어요",
                    "disconnected": "연결된 와이파이가 없어요"}.get(s.state, "와이파이를 확인할 수 없어요")
            layout.addWidget(t.label(text, 28, BLUE, True))
        if s.wired:
            layout.addWidget(t.label("인터넷 선이 연결돼 있어요.", 22, SUBTLE))
        return box

    def refresh(self):
        if self.monitor:
            if self.monitor.busy:
                self._waiting(self.monitor.busy)
            elif self.state.state != "disabled":
                self._waiting("scan")
                self.monitor.scan()
            else:
                self._list()
        else:
            self._list("기기에서 와이파이 설정을 열어 주세요.", True)

    def _waiting(self, job):
        body = self._reset()
        t = self.theme
        body.addStretch()
        body.addWidget(t.glyph("wifi", 84), 0, CENTER)
        text = {"startup": "저장된 와이파이를 확인하고 있어요…", "forget": "자동 연결을 해제하고 있어요…",
                "scan": "주변 와이파이를 찾고 있어요…", "enable": "와이파이를 켜고 있어요…",
                "join": "와이파이에 연결하고 있어요…"}[job]
        body.addWidget(t.label(text, 32, BLUE, True, CENTER))
        if job == "join":
            body.addWidget(t.label("연결할 때까지 잠시 기다려 주세요.", 25, SUBTLE, align=CENTER))
        body.addStretch()

    def _finished(self, job, result, error):
        if not self.isVisible():
            return
        if job == "scan":
            self.networks = result or []
            message, failed = self.notice or ("", False)
            self.notice = None
            error = error or self.monitor.startup_error
            self._list(error or message, bool(error) or failed)
        elif job == "startup" or (job == "enable" and not error):
            self.refresh()
        elif job in ("join", "forget"):
            message = "와이파이에 연결됐어요." if job == "join" else "앱의 자동 연결을 해제했어요."
            self.notice = (error or message, bool(error))
            self.refresh()
        else:
            self._list(error, True)

    def back(self):
        if self.choice:
            self.refresh()
        else:
            self.done()

    def _list(self, notice="", error=False):
        t = self.theme
        body = self._reset()
        body.addWidget(self._summary())
        if notice:
            body.addWidget(t.label(notice, 26, RED if error else TEAL, True))
        preferred = self.monitor.preferred if self.monitor else None
        current = next((n for n in self.networks if n.active and n.saved and n.security in ("wpa2", "wpa3")), None)
        if preferred:
            auto = row(gap=t.px(12))
            info = column()
            info.addWidget(t.label("앱을 열면 자동 연결", 21, SUBTLE))
            info.addWidget(self._name(preferred.ssid, 25, 356))
            auto.addLayout(info, 1)
            remove = t.button("자동 연결 해제", self._forget, height=72, width=232, size=24, name="wifi-forget")
            remove.setFixedWidth(t.px(232))
            auto.addWidget(remove)
            body.addLayout(auto)
        if current and (not preferred or not preferred.matches(current)):
            body.addWidget(t.button("앱 시작 때 연결", lambda: self._select(current),
                                    height=72, size=26, tone="soft", name="wifi-remember"))
        if self.state.state == "disabled" and self.monitor:
            body.addWidget(t.button("와이파이 켜기", self._enable, image="wifi", tone="primary", name="wifi-on"))
            body.addStretch()
        else:
            line = row(gap=t.px(12))
            line.addWidget(t.label("주변 와이파이", 29, INK, True), 1)
            scan = t.button("다시 찾기", self.refresh, image="refresh", size=24, height=72, width=222,
                            tone="soft", name="wifi-refresh")
            scan.setFixedWidth(t.px(222))
            scan.setEnabled(bool(self.monitor))
            line.addWidget(scan)
            body.addLayout(line)
            feed = Feed(t)
            body.addWidget(feed, 1)
            others = [network for network in self.networks if not network.active]
            if not others and not notice:
                feed.append(t.label("다른 와이파이를 찾지 못했어요.\n공유기 가까이에서 다시 찾아보세요.", 25, SUBTLE), False)
            for i, network in enumerate(others):
                feed.append(self._network_button(network, i), False)
        body.addWidget(t.button("설정으로 돌아가기", self.done, name="wifi-done", tone="primary"))

    def _enable(self):
        self._waiting("enable")
        self.monitor.enable()

    def _forget(self):
        t = self.theme
        body = self._reset()
        self.choice = self.monitor.preferred
        body.addStretch()
        body.addWidget(self._name(self.choice.ssid, 34, 640))
        body.addWidget(t.label("자동 연결을 해제할까요?", 32, INK, True))
        body.addWidget(t.label("앱에 저장한 비밀번호를 지워요. 현재 연결은 유지돼요. "
                               "기기 자체에 저장된 와이파이는 다시 연결될 수 있어요.", 27, SUBTLE))
        body.addStretch()
        body.addWidget(t.button("자동 연결 해제", self._remove, tone="danger", name="wifi-remove"))
        body.addWidget(t.button("취소", self.refresh, name="wifi-cancel"))

    def _remove(self):
        self._waiting("forget")
        self.monitor.forget()

    def _network_button(self, network, index):
        t, p = self.theme, self.theme.px
        art, level = signal_level(network.strength)
        security = {"open": "비밀번호 없음", "unsupported": "지원하지 않는 방식"}.get(
            network.security, "저장됨" if network.saved else "비밀번호 필요")
        button = t.button("", lambda: self._select(network), name=f"wifi-network-{index}", height=136)
        button.setAccessibleName(f"{network.ssid}, {security}, 신호 {level}")
        button.setEnabled(network.security != "unsupported")
        layout = row(button, gap=p(17))
        layout.setContentsMargins(p(20), 0, p(20), 0)
        layout.addWidget(t.glyph(art, 40, BLUE))
        labels = column()
        labels.addWidget(self._name(network.ssid, 30, 460))
        labels.addWidget(t.label(f"{security}   ·   신호 {level}", 22, SUBTLE, wrap=False))
        layout.addLayout(labels, 1)
        if network.security != "open":
            layout.addWidget(t.glyph("lock", 31, SUBTLE))
        for widget in button.findChildren(QWidget):
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        return button

    def _select(self, network, retype=False):
        t = self.theme
        body = self._reset()
        self.choice = network
        body.addWidget(t.label("연결할 와이파이", 24, SUBTLE, True))
        body.addWidget(self._name(network.ssid, 36, 648))
        if network.security == "open":
            hint = "비밀번호가 없는 와이파이예요. 아는 곳의 와이파이가 맞을 때만 연결해 주세요."
        elif network.active:
            hint = "앱을 열 때 이 와이파이에 자동으로 연결할까요?"
        elif network.saved and not retype:
            hint = "기기에 저장된 비밀번호로 연결할까요?"
        else:
            hint = "공유기에 적힌 비밀번호를 넣어 주세요. 영문 대문자와 소문자를 구분해요."
        body.addWidget(t.label(hint, 26, SUBTLE))
        if not network.active and network.security != "open":
            body.addWidget(t.label("연결되면 저장하고 다음부터 앱을 열 때 자동으로 연결해요.", 23, BLUE))
        body.addStretch()
        if network.security != "open" and not network.active:
            if network.saved and not retype:
                body.addWidget(t.button("비밀번호 다시 입력", lambda: self._select(network, True),
                                        tone="soft", name="wifi-retype"))
            else:
                self.keyboard = WifiKeyboard(t)
                body.addWidget(self.keyboard)
        self.error = t.label("", 23, RED, True)
        # 글자를 고치는 도중에 자판이 위아래로 움직이지 않게 자리를 남겨요.
        if self.keyboard:
            self.error.setFixedHeight(self.error.fontMetrics().height() * 2 + t.px(4))
            body.addWidget(self.error)
        body.addStretch()
        actions = row(gap=t.px(12))
        actions.addWidget(t.button("다른 와이파이", self.refresh, name="wifi-cancel", width=295), 1)
        join = t.button("연결하기", self._join, tone="primary", name="wifi-join")
        if self.keyboard:
            join.setEnabled(False)
            self.keyboard.changed.connect(lambda length: join.setEnabled(bool(length)))
            self.keyboard.changed.connect(self.error.clear)
        actions.addWidget(join, 1)
        body.addLayout(actions)

    def _join(self):
        password = self.keyboard.password() if self.keyboard else ""
        try:
            validate_password(self.choice, password)
        except WifiError as exc:
            self.error.setText(str(exc))
            self.error.show()
            return
        if self.monitor.join(self.choice, password):
            if self.keyboard:
                self.keyboard.clear()
            self._waiting("join")
