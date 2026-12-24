"""A touch-sized scroll bar that widens without reflowing the conversation."""

from PyQt6.QtCore import QEvent, QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QEventPoint, QPainter
from PyQt6.QtWidgets import QScrollBar


class TouchScrollBar(QScrollBar):
    def __init__(self, theme):
        super().__init__(Qt.Orientation.Vertical)
        self.theme = theme
        self.setObjectName("feed-scroll")
        self.setAccessibleName("위아래로 이동")
        self.setAccessibleDescription("길게 누른 뒤 위아래로 끌면 빠르게 이동해요.")
        self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents)
        self.expanded = False
        self._touch = None
        self.hold = QTimer(self)
        self.hold.setSingleShot(True)
        self.hold.setInterval(450)
        self.hold.timeout.connect(self._expand)

    def sizeHint(self):
        return QSize(self.theme.px(44), self.theme.px(80))

    def _thumb(self):
        span = self.maximum() - self.minimum()
        height = self.height()
        length = height * self.pageStep() / max(1, span + self.pageStep())
        length = min(max(self.theme.px(56), length), height * 0.8)
        top = (height - length) * (self.value() - self.minimum()) / max(1, span)
        return top, length

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        colors, px = self.theme.colors, self.theme.px
        painter.fillRect(self.rect(), QColor(colors["paper"]))

        def pill(top, height, width, color):
            painter.setBrush(QColor(colors[color]))
            box = QRectF((self.width() - width) / 2, top, width, height)
            radius = min(width, height) / 2
            painter.drawRoundedRect(box, radius, radius)

        top, length = self._thumb()
        pill(0, self.height(), px(18 if self.expanded else 6), "line")
        pill(top, length, px(32 if self.expanded else 12), "blue" if self.expanded else "subtle")
        if self.expanded:
            for dy in (-6, 0, 6):
                pill(top + length / 2 + dy * self.theme.scale - px(3) / 2, px(3), px(16), "paper")

    def _press(self, y):
        top, length = self._thumb()
        self._y = y
        self._track_tap = not top <= y <= top + length
        self._grip = 0.5 if self._track_tap else (y - top) / length
        self.setSliderDown(True)
        self.hold.start()

    def _expand(self):
        self.expanded = True
        if self._track_tap:
            self._drag(self._y)
        self.update()

    def _drag(self, y):
        self._y = y
        self._track_tap = False
        # 손잡이를 잡은 지점을 유지해서 길게 눌러도 읽던 줄이 튀지 않아요.
        _, length = self._thumb()
        ratio = (y - self._grip * length) / max(1, self.height() - length)
        self.setSliderPosition(self.minimum() + round(ratio * (self.maximum() - self.minimum())))

    def _finish(self, y=None):
        if y is not None and (self._track_tap or y != self._y):
            self._drag(y)
        self.hold.stop()
        self._touch = None
        self.expanded = False
        self.setSliderDown(False)
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press(event.position().y())

    def mouseMoveEvent(self, event):
        if self.isSliderDown():
            self._drag(event.position().y())

    def mouseReleaseEvent(self, event):
        if self.isSliderDown() and event.button() == Qt.MouseButton.LeftButton:
            self._finish(event.position().y())

    def event(self, event):
        kind = event.type()
        if kind in (QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchEnd):
            for point in event.points():
                y = self.mapFromGlobal(point.globalPosition()).y()
                if kind == QEvent.Type.TouchBegin and self._touch is None:
                    self._touch = point.id()
                    self._press(y)
                elif point.id() == self._touch:
                    if point.state() == QEventPoint.State.Released:
                        self._finish(y)
                    elif point.state() == QEventPoint.State.Updated:
                        self._drag(y)
            if kind == QEvent.Type.TouchEnd and self.isSliderDown():
                self._finish()
            event.accept()
            return True
        if kind in (QEvent.Type.TouchCancel, QEvent.Type.Hide, QEvent.Type.UngrabMouse,
                    QEvent.Type.WindowDeactivate) and self.isSliderDown():
            self._finish()
        return super().event(event)
