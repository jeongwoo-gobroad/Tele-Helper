"""Touch controls shared by all pages."""

from datetime import datetime

from PyQt6.QtCore import QRectF, QSize, Qt, QTimer, QUrl
from PyQt6.QtGui import (
    QColor, QDesktopServices, QFont, QFontDatabase, QFontMetrics, QPainter, QPen,
)
from PyQt6.QtWidgets import (
    QAbstractButton, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QScroller, QSizePolicy, QVBoxLayout, QWidget,
)

from .icons import icon

INK = "#192438"
SUBTLE = "#465c75"
BLUE = "#075fc8"
WHITE = "#ffffff"
RED = "#b72d3c"
PAPER = "#f2f6fb"
PALE = "#e3efff"
LINE = "#d6e0ed"
TEAL = "#087364"
CENTER = Qt.AlignmentFlag.AlignCenter
LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
STRETCH = QSizePolicy.Policy.Expanding
COMPACT = QSizePolicy.Policy.Fixed

# 버튼의 이름과 두 줄로 보일 내용을 함께 둔다.
MENU = {
    "remote": ("정우한테", "지원받기", BLUE, PALE),
    "reserve": ("정우한테", "지원예약", BLUE, PALE),
    "assist": ("AI한테", "지원받기", TEAL, "#def5ee"),
    "chat": ("AI와", "대화하기", "#6a49b0", "#f0eaff"),
    "learn": ("AI와", "외국어 학습하기", "#924c10", "#fff0d9"),
    "history": ("지원", "이력 보기", "#425b80", "#e7edf7"),
    "settings": ("", "설정", SUBTLE, PAPER),
    "shutdown": ("", "종료", RED, PAPER),
}


def korean_date(date: datetime) -> str:
    return f"{date.month}월 {date.day}일 ({'월화수목금토일'[date.weekday()]})"


def column(parent=None, pad=0, gap=0):
    layout = QVBoxLayout(parent)
    layout.setContentsMargins(pad, pad, pad, pad)
    layout.setSpacing(gap)
    return layout


def row(parent=None, gap=0):
    layout = QHBoxLayout(parent)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(gap)
    return layout


class Style:
    def __init__(self, size: QSize, font_percent: int):
        self.scale = min(size.width() / 720, size.height() / 1280)
        self.font_percent = font_percent
        families = QFontDatabase.families()
        self.family = next((name for name in (
            "Noto Sans CJK KR", "Noto Sans KR", "Malgun Gothic", "NanumGothic"
        ) if name in families), "Sans Serif")

    def px(self, value: int) -> int:
        return max(1, round(value * self.scale))

    def font(self, size: int, bold=False, text="", width=0):
        font = QFont(self.family)
        font.setBold(bold)
        pixels = self.px(size * self.font_percent / 100)
        font.setPixelSize(pixels)
        if width and text:
            # 긴 버튼 이름만 줄이고 나머지 글자는 설정한 크기를 유지한다.
            span = max(QFontMetrics(font).horizontalAdvance(s) for s in text.splitlines())
            if span > width:
                font.setPixelSize(max(self.px(17), int(pixels * width / span)))
        return font

    def label(self, text, size=28, color=INK, bold=False, align=LEFT, wrap=True):
        label = QLabel()
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setText(text)
        label.setFont(self.font(size, bold))
        label.setAlignment(align)
        label.setWordWrap(wrap)
        label.setStyleSheet(f"color:{color};background:transparent;border:0;")
        label.setSizePolicy(QSizePolicy.Policy.Ignored if wrap else STRETCH,
                            QSizePolicy.Policy.Preferred)
        return label

    def glyph(self, name, size, color=BLUE):
        label = QLabel()
        side = self.px(size)
        label.setPixmap(icon(name, color, side).pixmap(side, side))
        label.setFixedSize(side, side)
        label.setStyleSheet("background:transparent;border:0;")
        return label

    def button(self, text, callback, *, tone="white", image="", height=84,
               size=29, width=0, name=""):
        fg, bg, pressed = {
            "primary": (WHITE, BLUE, "#034893"),
            "danger": (WHITE, RED, "#891828"),
            "white": (INK, WHITE, "#dbe8f6"),
            "soft": (BLUE, PALE, "#c6dfff"),
            "plain": (INK, WHITE, PALE),
        }[tone]
        edge = LINE if tone == "white" else bg
        button = QPushButton((" " if image and text else "") + text)
        button.setAccessibleName(text)
        button.setObjectName(name)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setSizePolicy(STRETCH, COMPACT)
        button.setMinimumWidth(0)
        remaining = self.px(width - 20 - (44 if image else 0)) if width else 0
        font = self.font(size, True, text=text, width=remaining)
        button.setFont(font)
        lines = text.count("\n") + 1
        button.setFixedHeight(max(self.px(height), QFontMetrics(font).height() * lines + self.px(12)))
        if image:
            side = self.px(34)
            button.setIcon(icon(image, fg, side))
            button.setIconSize(QSize(side, side))
        button.setStyleSheet(f"""
            QPushButton {{ color:{fg}; background:{bg}; border:1px solid {edge};
                           border-radius:{self.px(21)}px; padding:0; }}
            QPushButton:pressed {{ background:{pressed}; }}
            QPushButton:disabled {{ color:#607087; background:#e5ebf2; border-color:#e5ebf2; }}
        """)
        button.clicked.connect(lambda _checked=False: callback())
        return button

    def panel(self, color=WHITE):
        frame = QFrame()
        frame.setObjectName("panel")
        frame.setStyleSheet(f"QFrame#panel {{background:{color};border-radius:{self.px(24)}px;}}")
        return frame


class Tile(QAbstractButton):
    def __init__(self, style, name, callback):
        super().__init__()
        self.theme = style
        self.setObjectName(name)
        self.caption, self.title, self.fg, self.tint = MENU[name]
        self.setText(f"{self.caption} {self.title}".strip())
        self.setAccessibleName(self.text())
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setSizePolicy(STRETCH, STRETCH)
        self.clicked.connect(lambda: callback(name))

    def paintEvent(self, _event):
        theme = self.theme
        p = theme.px
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = self.rect().adjusted(1, 1, -1, -1)
        selected = self.objectName() == "remote"
        fill = (BLUE if selected else WHITE) if not self.isDown() else (
            "#034893" if selected else "#deeafa")
        painter.setPen(QPen(QColor(fill if selected else LINE), 1))
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(bounds, p(28), p(28))
        if not self.caption:
            f = theme.font(31, True)
            painter.setFont(f)
            gap, side = p(16), p(39)
            x = (self.width() - QFontMetrics(f).horizontalAdvance(self.title) - side - gap) // 2
            icon(self.objectName(), self.fg, side).paint(
                painter, x, (self.height() - side) // 2, side, side)
            painter.setPen(QColor(INK))
            painter.drawText(bounds.adjusted(x + side + gap, 0, 0, 0), LEFT, self.title)
            return

        pad, inset, side = p(28), p(14), p(48)
        top = p(25)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#2978d7" if selected else self.tint))
        badge = side + inset * 2
        painter.drawRoundedRect(QRectF(pad, top, badge, badge), p(22), p(22))
        icon(self.objectName(), WHITE if selected else self.fg, side).paint(
            painter, pad + inset, top + inset, side, side)
        available = self.width() - pad * 2
        title = theme.font(37, True, text=self.title, width=available)
        subtitle = theme.font(27, True)
        bottom = self.height() - p(27)
        baselines = QFontMetrics(title).height()
        painter.setPen(QColor(WHITE if selected else INK))
        painter.setFont(title)
        painter.drawText(pad, bottom - baselines, available, baselines, LEFT, self.title)
        painter.setPen(QColor("#eff7ff" if selected else SUBTLE))
        painter.setFont(subtitle)
        painter.drawText(pad, top + badge, available, bottom - baselines - top - badge,
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, self.caption)


class Feed(QScrollArea):
    def __init__(self, style):
        super().__init__()
        p = style.px
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet(
            f"QScrollArea,QWidget#feed {{background:{PAPER};border:0;}}"
            "QScrollBar:vertical {width:8px;background:transparent;}"
            "QScrollBar::handle:vertical {min-height:30px;background:#a6b8ce;border-radius:4px;}"
            "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}"
        )
        QScroller.grabGesture(self.viewport(), QScroller.ScrollerGestureType.TouchGesture)
        body = QWidget()
        body.setObjectName("feed")
        self.items = column(body, gap=p(14))
        self.items.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.setWidget(body)
        self.jump = QTimer(self)
        self.jump.setSingleShot(True)
        self.jump.timeout.connect(self._reveal)

    def _reveal(self):
        bar = self.verticalScrollBar()
        # 긴 답변이 오면 첫 문장부터 보인다. 아래의 출처가 본문을 밀어내지 않게 한다.
        if self.target and self.target.isVisible():
            bar.setValue(min(self.target.y(), bar.maximum()))

    def append(self, widget, scroll=True):
        self.items.addWidget(widget)
        if scroll:
            self.target = widget
            self.jump.start(20)

    def discard(self, widget):
        if getattr(self, "target", None) is widget:
            self.jump.stop()
            self.target = None
        self.items.removeWidget(widget)
        widget.hide()
        widget.deleteLater()


def stepper(style, name, callback):
    layout = row(gap=style.px(12))
    value = style.label("", 32, INK, True, CENTER)
    for delta, glyph in ((-1, "minus"), (1, "plus")):
        if delta == 1:
            layout.addWidget(value, 1)
        button = style.button("", lambda d=delta: callback(d), image=glyph, height=80,
                              name=f"{name}-{glyph}", tone="soft")
        button.setFixedWidth(style.px(104))
        button.setAccessibleName(name + (" 낮추기" if delta < 0 else " 높이기"))
        layout.addWidget(button)
    return layout, value


class ArticleButton(QPushButton):
    def sizeHint(self):
        return self.layout().sizeHint()

    def minimumSizeHint(self):
        return self.layout().minimumSize()

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self.layout().heightForWidth(width)


def article(style, heading, text, callback):
    """Clickable text that can wrap to several lines without clipping."""
    button = ArticleButton()
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    button.setAccessibleName(f"{heading} {text}")
    button.setSizePolicy(STRETCH, QSizePolicy.Policy.Preferred)
    button.setStyleSheet(f"""
        QPushButton {{ background:{WHITE}; border:1px solid {LINE};
                       border-radius:{style.px(20)}px; }}
        QPushButton:pressed {{background:{PALE};}}
    """)
    body = column(button, style.px(22), style.px(6))
    for label in (style.label(heading, 22, BLUE, True), style.label(text, 28, INK, True)):
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        body.addWidget(label)
    button.clicked.connect(lambda: callback())
    return button


class Bar(QWidget):
    def __init__(self, value, low, high, height):
        super().__init__()
        self.setFixedHeight(height)
        total = high - low or 1
        self.origin = -low / total
        self.end = (value - low) / total

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#e8eef6"))
        start = round(self.width() * self.origin)
        end = round(self.width() * self.end)
        painter.fillRect(min(start, end), 0, abs(end - start), self.height(),
                         QColor(BLUE if start <= end else RED))


def add_chart(style, body, chart, unit):
    values = [item["value"] for item in chart]
    low, high = min(0, *values), max(0, *values)
    for item in chart:
        value = item["value"]
        body.addWidget(style.label(f"{item['label']}    {value:,}{unit}", 24, INK, True))
        body.addWidget(Bar(value, low, high, style.px(17)))


def add_sources(style, feed, sources):
    for source in sources:
        url = QUrl(source["url"])
        if url.scheme() != "https" or not url.isValid() or not url.host() or url.userInfo():
            continue
        link = article(style, f"출처 열기  ·  {url.host()}", source["title"],
                       lambda u=url: QDesktopServices.openUrl(u))
        feed.append(link, scroll=False)
