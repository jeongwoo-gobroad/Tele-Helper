"""Touch volume controls shared by the device pages."""

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PyQt6.QtWidgets import QAbstractButton, QFrame, QSlider, QWidget

from .widgets import BLUE, CENTER, GREEN, INK, RED, SUBTLE, column, row


def _tint(color, alpha):
    value = QColor(color)
    value.setAlpha(alpha)
    return value


class HeadsetButton(QAbstractButton):
    def __init__(self, theme):
        super().__init__()
        self.theme = theme
        self.setObjectName("audio-volume")
        self.setFixedSize(theme.px(84), theme.px(56))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.symbol = theme.glyph("headset-off", 34, RED)
        self.symbol.setObjectName("audio-status")
        self.symbol.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.symbol.setParent(self)
        self.symbol.move(theme.px(13), theme.px(10))

    def sizeHint(self):
        return self.size()

    def set_connected(self, connected):
        description = "음성 장치 연결" if connected else "음성 장치 미연결"
        self.setAccessibleName(description + ", 소리 크기 조절")
        self.symbol.setAccessibleName(description)
        self.symbol.setProperty("tint", GREEN if connected else RED)
        self.theme.draw_icon(self.symbol, "headset" if connected else "headset-off")
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(self.width() / 84, self.height() / 56)
        ink = self.theme.colors[self.symbol.property("tint")]
        dark = self.theme.dark
        pill = QRectF(2, 2, 80, 50)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 10, 25, 60 if dark else 24))
        painter.drawRoundedRect(pill.translated(0, 2), 25, 25)
        glass = QLinearGradient(0, 2, 0, 52)
        glass.setColorAt(0, QColor("#465970" if dark else "#ffffff"))
        glass.setColorAt(.57, QColor("#1c2a3d" if dark else "#edf3fa"))
        glass.setColorAt(1, QColor("#29394c" if dark else "#dee9f5"))
        painter.setBrush(glass)
        painter.setPen(QPen(_tint(ink, 105), 1.2))
        painter.drawRoundedRect(pill, 25, 25)
        painter.setBrush(_tint(ink, 48 if self.isDown() else 12))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(pill, 25, 25)
        painter.setPen(QPen(QColor(255, 255, 255, 95 if dark else 240), 1.6))
        painter.drawLine(QPointF(26, 4), QPointF(58, 4))
        pen = QPen(QColor(ink), 3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        for x, height in ((53, 3), (59, 6), (65, 10)):
            painter.drawLine(QPointF(x, 27 - height), QPointF(x, 27 + height))


class VolumeSlider(QSlider):
    def __init__(self, theme, value):
        super().__init__(Qt.Orientation.Horizontal)
        self.theme = theme
        self.setObjectName("volume-slider")
        self.setAccessibleName("기기와 앱 소리 크기")
        self.setRange(0, 100)
        self.setFixedHeight(theme.px(84))
        self.setValue(value)

    def _track(self):
        pad = self.theme.px(28)
        return pad, max(1, self.width() - 2 * pad)

    def move_to(self, x):
        start, span = self._track()
        self.setValue(self.minimum() + round((self.maximum() - self.minimum()) * (x - start) / span))

    def _move(self, event):
        self.move_to(event.position().x())

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setSliderDown(True)
            self._move(event)
            self.update()

    def mouseMoveEvent(self, event):
        if self.isSliderDown():
            self._move(event)

    def mouseReleaseEvent(self, event):
        if self.isSliderDown():
            self._move(event)
            self.setSliderDown(False)
            self.update()

    def paintEvent(self, event):
        p, colors = self.theme.px, self.theme.colors
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        start, span = self._track()
        center = self.height() / 2
        end = start + (self.value() - self.minimum()) * span / (self.maximum() - self.minimum())
        for x, ink in ((start + span, "track"), (end, BLUE)):
            pen = QPen(QColor(colors[ink]), p(18))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(QPointF(start, center), QPointF(x, center))
        radius = p(25 if self.isSliderDown() else 22)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 24, 65, 40))
        painter.drawEllipse(QPointF(end, center + p(3)), radius, radius)
        painter.setPen(QPen(QColor(colors[BLUE]), p(3)))
        painter.setBrush(QColor(colors["surface"]))
        painter.drawEllipse(QPointF(end, center), radius, radius)
        painter.setBrush(QColor(colors[BLUE]))
        painter.drawEllipse(QPointF(end, center), p(6), p(6))


class VolumePanel(QWidget):
    dismiss = pyqtSignal()
    level = pyqtSignal(int)

    def __init__(self, parent, theme, value):
        super().__init__(parent)
        self.setObjectName("volume-panel")
        self.theme = theme
        self.sent = value
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.flush)
        p = theme.px
        self.card = QFrame(self)
        self.card.setObjectName("panel")
        body = column(self.card, p(24), p(4))
        line = row(gap=p(12))
        line.addWidget(theme.glyph("voice", 38, BLUE))
        line.addWidget(theme.label("소리 크기", 30, INK, True, wrap=False), 1)
        self.percent = theme.label(f"{value}%", 32, BLUE, True, CENTER, False)
        self.percent.setFixedWidth(p(136))
        line.addWidget(self.percent)
        done = theme.button("완료", self.dismiss.emit, tone="soft", width=124,
                            height=68, size=26, name="volume-done")
        done.setFixedWidth(p(124))
        line.addWidget(done)
        body.addLayout(line)
        self.slider = VolumeSlider(theme, value)
        body.addWidget(self.slider)
        self.note = theme.label("", 22, SUBTLE, align=CENTER)
        body.addWidget(self.note)
        self.slider.valueChanged.connect(self._changed)
        self.slider.sliderReleased.connect(self.flush)

    def set_connected(self, connected):
        self.note.setText("기기와 앱 소리가 함께 바뀌어요." if connected else
                          "이어폰과 마이크 연결을 확인해 주세요.")

    def open_below(self, button):
        parent = self.parentWidget()
        p = self.theme.px
        top = button.mapTo(parent, button.rect().bottomLeft()).y() + p(6)
        self.setGeometry(0, top, parent.width(), parent.height() - top)
        self.card.setGeometry(p(32), p(12), self.width() - p(64), p(250))
        self.show()
        self.raise_()

    def _changed(self, value):
        self.percent.setText(f"{value}%")
        if not self.timer.isActive():
            self.timer.start()

    def flush(self):
        self.timer.stop()
        value = self.slider.value()
        if value != self.sent:
            self.sent = value
            self.level.emit(value)

    def mousePressEvent(self, event):
        if not self.card.geometry().contains(event.position().toPoint()):
            self.dismiss.emit()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 11, 30, 88))
