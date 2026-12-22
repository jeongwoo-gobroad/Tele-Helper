"""A touch keyboard used only while joining a Wi-Fi network."""

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QSizePolicy, QWidget

from .widgets import INK, LEFT, SUBTLE, column, row

_LETTERS = ("1234567890", "qwertyuiop", "asdfghjkl", "zxcvbnm")
_SYMBOLS = ("!@#$%^&*()", "-_=+[]{}\\|", """;:'",.<>?""", "/`~")


class _PasswordField(QWidget):
    def __init__(self, theme):
        super().__init__()
        self.theme = theme
        self.data = bytearray()
        self.visible_text = False
        self.setFont(theme.font(29, True))
        self.setAccessibleName("와이파이 비밀번호")
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)

    def paintEvent(self, event):
        # 편집기나 레이블에 암호를 넣지 않아 복사나 실행 취소로 꺼낼 수 없어요.
        content = self.data.decode("ascii") if self.visible_text else "•" * len(self.data)
        painter = QPainter(self)
        painter.setPen(QColor(self.theme.colors[INK if content else SUBTLE]))
        text = self.fontMetrics().elidedText(content, Qt.TextElideMode.ElideLeft, self.width())
        painter.drawText(self.rect(), LEFT, text or "비밀번호")


class WifiKeyboard(QWidget):
    changed = pyqtSignal(int)

    def __init__(self, theme):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        body = column(self, gap=theme.px(9))
        line = row(gap=theme.px(9))
        panel = theme.panel()
        entry = row(panel, gap=theme.px(10))
        entry.setContentsMargins(theme.px(20), 0, theme.px(16), 0)
        self.field = _PasswordField(theme)
        entry.addWidget(self.field, 1)
        self.count = theme.label("0자", 22, SUBTLE, wrap=False)
        entry.addWidget(self.count)
        line.addWidget(panel, 1)
        self.reveal = theme.button("보기", self._reveal, tone="soft", height=78,
                                   size=25, name="wifi-reveal")
        self.reveal.setFixedWidth(theme.px(136))
        line.addWidget(self.reveal)
        body.addLayout(line)
        body.addSpacing(theme.px(5))
        self.mask_timer = QTimer(self)
        self.mask_timer.setSingleShot(True)
        self.mask_timer.timeout.connect(self._mask)

        self.keys = []
        for r, letters in enumerate(_LETTERS):
            line = row(gap=theme.px(6))
            keys = []
            for c in range(len(letters)):
                key = theme.button("", lambda i=r, j=c: self._type(self.letters[i][j]), height=72, size=30)
                line.addWidget(key, 1)
                keys.append(key)
            self.keys.append(keys)
            body.addLayout(line)
        self.delete = theme.button("한 자 지우기", self._delete, height=72, tone="soft",
                                   width=186, size=23, name="wifi-delete")
        self.delete.setFixedWidth(theme.px(186))
        line.addWidget(self.delete)
        controls = row(gap=theme.px(8))
        self.shift = theme.button("대문자", self._layout_keys, height=76, tone="soft",
                                  size=24, name="wifi-shift")
        self.symbols = theme.button("기호", self._layout_keys, height=76, tone="soft",
                                    size=24, name="wifi-symbols")
        self.shift.setCheckable(True)
        self.symbols.setCheckable(True)
        controls.addWidget(self.shift, 5)
        controls.addWidget(self.symbols, 4)
        controls.addWidget(theme.button("띄어쓰기", lambda: self._type(" "), height=76, size=24,
                                        name="wifi-space"), 6)
        self.erase = theme.button("모두 지우기", self.clear, height=76, tone="soft",
                                  width=190, size=23, name="wifi-clear")
        controls.addWidget(self.erase, 7)
        body.addLayout(controls)
        self.clear()

    def password(self):
        return self.field.data.decode("ascii")

    def _layout_keys(self):
        symbols = self.symbols.isChecked()
        upper = self.shift.isChecked()
        self.shift.setEnabled(not symbols)
        for key, text in ((self.shift, "소문자" if upper else "대문자"),
                          (self.symbols, "영문" if symbols else "기호")):
            key.setText(text)
            key.setAccessibleName(text)
        self.letters = _SYMBOLS if symbols else tuple(s.upper() if upper else s for s in _LETTERS)
        for keys, letters in zip(self.keys, self.letters):
            for index, key in enumerate(keys):
                if index >= len(letters):
                    key.hide()
                    key.setObjectName("")
                    continue
                char = letters[index]
                key.setText("&&" if char == "&" else char)
                key.setAccessibleName(char)
                key.setObjectName(f"wifi-key-{ord(char)}")
                key.show()

    def _type(self, char):
        if len(self.field.data) < 64:
            self.field.data.append(ord(char))
            self._update()

    def _delete(self):
        if self.field.data:
            self.field.data[-1] = 0
            self.field.data.pop()
            self._update()

    def _reveal(self):
        if self.field.visible_text:
            self._mask()
        else:
            self.field.visible_text = True
            self.reveal.setText("숨기기")
            self.reveal.setAccessibleName("숨기기")
            self.field.update()
            self.mask_timer.start(10_000)

    def _mask(self):
        self.mask_timer.stop()
        self.field.visible_text = False
        self.reveal.setText("보기")
        self.reveal.setAccessibleName("보기")
        self.field.update()

    def _update(self):
        length = len(self.field.data)
        self.field.update()
        self.count.setText(f"{length}자")
        for button in (self.reveal, self.delete, self.erase):
            button.setEnabled(bool(length))
        if not length:
            self._mask()
        self.changed.emit(length)

    def clear(self):
        self.field.data[:] = bytes(len(self.field.data))
        self.field.data.clear()
        self.shift.setChecked(False)
        self.symbols.setChecked(False)
        self._layout_keys()
        self._update()

    def hideEvent(self, event):
        self.clear()
        super().hideEvent(event)
