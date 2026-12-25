"""Touch editor for the fixed camera view."""

from functools import partial

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QWidget

from ..framing import Framing
from .volume import VolumeSlider
from .widgets import BLUE, CENTER, INK, column, row


class FramingEditor(QWidget):
    def __init__(self, theme, initial, update, save):
        super().__init__()
        p = theme.px
        self.value = initial
        self.sliders = []
        self.labels = []
        self.refresh = QTimer(self)
        self.refresh.setSingleShot(True)
        self.refresh.timeout.connect(lambda: update(self.value))
        body = column(self, gap=p(8))
        for index, title in enumerate(("왼쪽", "오른쪽", "위쪽", "아래쪽", "회전")):
            key = "camera-" + Framing._fields[index]
            line = row(gap=p(8))
            name = theme.label(title, 24, INK, True, wrap=False)
            name.setFixedWidth(p(94))
            line.addWidget(name)
            value = theme.label("", 23, BLUE, True, CENTER, False)
            value.setFixedWidth(p(90))
            line.addWidget(value)
            self.labels.append(value)
            slider = VolumeSlider(theme, 0)
            slider.setRange(-180 if index == 4 else 0, 180 if index == 4 else 80)
            slider.setFixedHeight(p(64))
            slider.setObjectName(key)
            slider.setAccessibleName(title)
            slider.valueChanged.connect(partial(self.change, index))
            self.sliders.append(slider)
            for sign, text, suffix in ((-1, "−", "-minus"), (1, "+", "-plus")):
                button = theme.button(text, partial(self.step, index, sign), tone="soft",
                                      height=68, name=key + suffix, size=31)
                button.setAutoRepeat(True)
                button.setFixedWidth(p(70))
                line.addWidget(button)
                if sign < 0:
                    line.addWidget(slider, 1)
            body.addLayout(line)
        actions = row(gap=p(10))
        for key, caption, callback in (
            ("reset", "전체 화면", lambda: self.set_frame(Framing())),
            ("rotate", "90° 회전", lambda: self.change(4, (self.value.angle + 270) % 360 - 180)),
            ("save", "저장", self.commit),
        ):
            actions.addWidget(theme.button(caption, callback, tone="primary" if key == "save" else "soft",
                                            name="camera-" + key, width=193, size=26), 1)
        body.addLayout(actions)
        self.save = save
        self.render()

    def render(self):
        for i, (slider, label) in enumerate(zip(self.sliders, self.labels)):
            slider.blockSignals(True)
            slider.setValue(self.value[i])
            slider.blockSignals(False)
            label.setText(str(self.value[i]) + ("°" if i == 4 else "%"))

    def step(self, index, sign):
        self.sliders[index].setValue(self.value[index] + sign)

    def change(self, index, value):
        values = list(self.value)
        # 마주 보는 두 변 사이에 원래 길이의 20%는 남겨요.
        values[index] = min(value, 80 - values[index ^ 1]) if index < 4 else value
        self.set_frame(Framing(*values))

    def set_frame(self, frame):
        self.value = frame
        self.render()
        self.refresh.start(65)

    def commit(self):
        self.refresh.stop()
        self.save(self.value)
