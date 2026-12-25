"""Touch controls shared by all pages."""

from datetime import datetime

import qrcode
from PyQt6.QtCore import QObject, QRectF, QSize, Qt, QThreadPool, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import (
    QColor, QFont, QFontDatabase, QFontMetrics, QImage, QPainter, QPen, QPixmap,
)
from PyQt6.QtWidgets import (
    QAbstractButton, QCheckBox, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from ..markdown import MarkdownLabel
from .icons import icon
from .ruby import RubyLabel
from .scroll import FeedDrag, TouchScrollBar

INK = "ink"
SUBTLE = "subtle"
BLUE = "blue"
RED = "red"
GREEN = "green"
TEAL = "teal"

# 같은 의미의 색을 라이트와 다크 순서로 묶는다.
COLORS = {
    INK: ("#192438", "#f1f6ff"),
    SUBTLE: ("#465c75", "#b7c7db"),
    BLUE: ("#0759bd", "#93c7ff"),
    RED: ("#b72d3c", "#ff9ca9"),
    GREEN: ("#087537", "#64e28e"),
    TEAL: ("#087364", "#75decb"),
    "purple": ("#6a49b0", "#cdb3ff"),
    "amber": ("#924c10", "#ffc985"),
    "steel": ("#425b80", "#b6c9ed"),
    "paper": ("#f2f6fb", "#0e1522"),
    "surface": ("#ffffff", "#1a2639"),
    "line": ("#d6e0ed", "#35455c"),
    "preview": ("#dfe9f5", "#101c2e"),
    "track": ("#e8eef6", "#314460"),
    "scroll": ("#8499b1", "#667d9b"),
    "pale": ("#e3efff", "#213c5e"),
    "mint": ("#def5ee", "#153f41"),
    "lilac": ("#f0eaff", "#3a3057"),
    "sand": ("#fff0d9", "#4b3627"),
    "silver": ("#e7edf7", "#2c3b53"),
    "primary": ("#075fc8", "#195eb9"),
    "primaryDown": ("#034893", "#134987"),
    "danger": ("#b72d3c", "#ac3147"),
    "dangerDown": ("#891828", "#85253a"),
    "pressed": ("#dbe8f6", "#32465f"),
    "disabled": ("#52647a", "#a2b2c9"),
    "disabledBg": ("#e5ebf2", "#2b394e"),
    "white": ("#ffffff", "#ffffff"),
}
CENTER = Qt.AlignmentFlag.AlignCenter
LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
STRETCH = QSizePolicy.Policy.Expanding
COMPACT = QSizePolicy.Policy.Fixed


def menu_for(helper_name):
    return {
        "remote": (f"{helper_name}한테", "지원받기", BLUE, "pale"),
        "reserve": (f"{helper_name}한테", "지원예약", BLUE, "pale"),
        "assist": ("AI한테", "지원받기", TEAL, "mint"),
        "chat": ("AI와", "대화하기", "purple", "lilac"),
        "learn": ("AI와", "외국어 학습하기", "amber", "sand"),
        "history": ("지원", "이력 보기", "steel", "silver"),
        "settings": ("", "설정", SUBTLE, "paper"),
        "shutdown": ("", "종료", RED, "paper"),
    }


MENU = menu_for("가족")

BUTTONS = {
    "primary": ("white", "primary", "primaryDown"),
    "danger": ("white", "danger", "dangerDown"),
    "white": (INK, "surface", "pressed"),
    "soft": (BLUE, "pale", "pressed"),
    "plain": (INK, "surface", "pale"),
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
        self.dark = None
        families = QFontDatabase.families()
        self.family = next((name for name in (
            "Noto Sans CJK KR", "Noto Sans KR", "Malgun Gothic", "NanumGothic"
        ) if name in families), "Sans Serif")

    def apply(self, window, dark):
        if self.dark == dark:
            return
        self.dark = dark
        c = self.colors = {name: pair[int(dark)] for name, pair in COLORS.items()}
        rules = f"""
            QWidget#tele, QScrollArea, QWidget#feed {{ background:{c['paper']}; border:0; }}
            QFrame#footer {{ background:{c['surface']}; border-top:1px solid {c['line']}; }}
            QFrame#divider {{ background:{c['scroll']}; }}
            QFrame#panel {{ background:{c['surface']}; border-radius:{self.px(24)}px; }}
            QFrame#panel[own="true"] {{ background:{c['pale']}; }}
            QLabel {{ color:{c[INK]}; background:transparent; border:0; }}
            QLabel#preview {{ background:{c['preview']}; border-radius:{self.px(28)}px; }}
            QPushButton {{ border-radius:{self.px(21)}px; padding:0; }}
        """
        for ink in (SUBTLE, BLUE, RED, TEAL):
            rules += f'QLabel[ink="{ink}"] {{color:{c[ink]};}}'
        for tone, (fg, bg, pressed) in BUTTONS.items():
            edge = "line" if tone == "white" else bg
            selector = f'QPushButton[tone="{tone}"]'
            rules += f"""
                {selector} {{ color:{c[fg]}; background:{c[bg]}; border:1px solid {c[edge]}; }}
                {selector}:pressed {{ background:{c[pressed]}; }}
                {selector}:disabled {{ color:{c['disabled']}; background:{c['disabledBg']};
                                       border-color:{c['disabledBg']}; }}
            """
        rules += f"""
            QPushButton[choice="true"]:checked {{
                background:{c['pale']}; border:{self.px(3)}px solid {c[BLUE]};
            }}
        """
        # 일몰에 통화와 작성 중인 문장이 끊기지 않도록 기존 화면에 색만 입힌다.
        window.setStyleSheet(rules)
        for widget in window.findChildren(QWidget):
            if widget.property("art"):
                self.draw_icon(widget, widget.property("art"))
        window.update()

    def draw_icon(self, widget, name):
        widget.setProperty("art", name)
        if isinstance(widget, QLabel):
            side = widget.width()
            image = icon(name, self.colors[widget.property("tint")], side)
            widget.setPixmap(image.pixmap(side, side))
        else:
            color = self.colors[BUTTONS[widget.property("tone")][0]]
            widget.setIcon(icon(name, color, self.px(34)))

    def px(self, value: int) -> int:
        return max(1, round(value * self.scale))

    def font(self, size: int, bold=False, text="", width=0):
        font = QFont(self.family)
        font.setBold(bold)
        pixels = self.px(size * self.font_percent / 100)
        font.setPixelSize(pixels)
        if width and text:
            # 글꼴마다 한 글자씩 반올림하므로 줄인 뒤의 폭도 확인한다.
            while pixels > self.px(17):
                metrics = QFontMetrics(font)
                span = max(metrics.horizontalAdvance(s) for s in text.splitlines())
                if span <= width:
                    break
                pixels = max(self.px(17), int(pixels * width / span))
                font.setPixelSize(pixels)
        return font

    def label(self, text, size=28, color=INK, bold=False, align=LEFT, wrap=True, *, furigana=False):
        label = RubyLabel(self) if furigana else QLabel()
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setFont(self.font(size, bold))
        label.setAlignment(align)
        label.setWordWrap(wrap)
        label.setText(text)
        label.setProperty("ink", color)
        label.setSizePolicy(QSizePolicy.Policy.Ignored if wrap else STRETCH,
                            QSizePolicy.Policy.Preferred)
        return label

    def glyph(self, name, size, color=BLUE):
        label = QLabel()
        side = self.px(size)
        label.setFixedSize(side, side)
        label.setProperty("tint", color)
        self.draw_icon(label, name)
        return label

    def button(self, text, callback, *, tone="white", image="", height=84,
               size=29, width=0, name=""):
        button = QPushButton((" " if image and text else "") + text)
        button.setProperty("tone", tone)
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
            self.draw_icon(button, image)
            button.setIconSize(QSize(side, side))
        button.clicked.connect(lambda _checked=False: callback())
        return button

    def panel(self, own=False):
        frame = QFrame()
        frame.setObjectName("panel")
        frame.setProperty("own", own)
        return frame


def practice_button(style, name, title, hint, selected, callback):
    button = style.button("", callback, height=150, name=name)
    button.setProperty("choice", True)
    button.setCheckable(True)
    button.setAutoExclusive(True)
    button.setAccessibleName(title)
    button.setAccessibleDescription(hint)
    body = column(button, style.px(16), style.px(4))
    heading = row(gap=style.px(12))
    heading.addWidget(style.label(title, 31, INK, True), 1)
    check = style.glyph("check", 36)
    heading.addWidget(check)
    body.addLayout(heading)
    body.addWidget(style.label(hint, 24, SUBTLE))
    for child in button.findChildren(QWidget):
        child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    check.hide()
    button.toggled.connect(check.setVisible)
    button.setChecked(selected)
    return button


class ReplyOption(QCheckBox):
    OPTIONS = {
        "debugging": ("디버깅", "SSH 업데이트 중에는 카메라와 소리를 모의 처리해요. 끄면 실제 장치를 써요."),
        "web-reference": ("웹 참고", "선택하면 인터넷에서 찾아보고 답해요."),
        "deep": ("깊은 사고", "선택하면 더 깊이 생각해요. 답을 받는 데 시간이 더 걸릴 수 있어요."),
    }

    def __init__(self, theme, name, width):
        caption, hint = self.OPTIONS[name]
        super().__init__(caption)
        self.theme = theme
        self.setObjectName(name)
        self.setAccessibleName(self.text())
        self.setAccessibleDescription(hint)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedWidth(theme.px(width))
        self.setFont(theme.font(27, True, self.text(), theme.px(width - 68)))

    def hitButton(self, pos):
        # 작은 네모 밖의 글자와 여백을 눌러도 선택되게 해요.
        return self.rect().contains(pos)

    def paintEvent(self, _event):
        p, c = self.theme.px, self.theme.colors
        checked = self.isChecked()
        ink = c[BLUE if checked else INK] if self.isEnabled() else c["disabled"]
        fill = c["pale" if checked else "surface"] if self.isEnabled() else c["disabledBg"]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor(c["pressed"] if self.isDown() else fill))
        painter.setPen(QPen(QColor(ink if checked else c["line"]), p(2)))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), p(21), p(21))

        side, gap = p(34), p(10)
        width = self.fontMetrics().horizontalAdvance(self.text())
        x = (self.width() - side - gap - width) // 2
        y = (self.height() - side) // 2
        box = c["primary"] if checked else c[SUBTLE]
        if not self.isEnabled():
            box = c["disabled"]
        painter.setPen(QPen(QColor(box), p(3)))
        painter.setBrush(QColor(box if checked else c["surface"]))
        painter.drawRoundedRect(x, y, side, side, p(8), p(8))
        if checked:
            icon("check", c["white"], side).paint(painter, x, y, side, side)
        painter.setPen(QColor(ink))
        painter.drawText(self.rect().adjusted(x + side + gap, 0, 0, 0), LEFT, self.text())


class Tile(QAbstractButton):
    def __init__(self, style, name, callback, menu=MENU):
        super().__init__()
        self.theme = style
        self.setObjectName(name)
        self.caption, self.title, self.fg, self.tint = menu[name]
        self.setText(f"{self.caption} {self.title}".strip())
        self.setAccessibleName(self.text())
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setSizePolicy(STRETCH, STRETCH)
        self.clicked.connect(lambda: callback(name))

    def paintEvent(self, _event):
        theme = self.theme
        c = theme.colors
        p = theme.px
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = self.rect().adjusted(1, 1, -1, -1)
        selected = self.objectName() == "remote"
        fill = c["primary" if selected else "surface"]
        if self.isDown():
            fill = c["primaryDown" if selected else "pressed"]
        painter.setPen(QPen(QColor(fill if selected else c["line"]), 1))
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(bounds, p(28), p(28))
        if not self.caption:
            f = theme.font(31, True)
            painter.setFont(f)
            gap, side = p(16), p(39)
            x = (self.width() - QFontMetrics(f).horizontalAdvance(self.title) - side - gap) // 2
            icon(self.objectName(), c[self.fg], side).paint(
                painter, x, (self.height() - side) // 2, side, side)
            painter.setPen(QColor(c[INK]))
            painter.drawText(bounds.adjusted(x + side + gap, 0, 0, 0), LEFT, self.title)
            return

        pad, inset, side = p(28), p(14), p(48)
        top = p(25)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#2978d7" if selected else c[self.tint]))
        badge = side + inset * 2
        painter.drawRoundedRect(QRectF(pad, top, badge, badge), p(22), p(22))
        icon(self.objectName(), c["white" if selected else self.fg], side).paint(
            painter, pad + inset, top + inset, side, side)
        available = self.width() - pad * 2
        title = theme.font(37, True, text=self.title, width=available)
        subtitle = theme.font(27, True, text=self.caption, width=available)
        bottom = self.height() - p(27)
        baselines = QFontMetrics(title).height()
        painter.setPen(QColor(c["white" if selected else INK]))
        painter.setFont(title)
        painter.drawText(pad, bottom - baselines, available, baselines, LEFT, self.title)
        painter.setPen(QColor("#eff7ff" if selected else c[SUBTLE]))
        painter.setFont(subtitle)
        painter.drawText(pad, top + badge, available, bottom - baselines - top - badge,
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, self.caption)


class Bubble(QFrame):
    def __init__(self, style, author, text, own=False, *, furigana=False, markdown=False):
        super().__init__()
        self.setObjectName("panel")
        self.setProperty("own", own)
        body = column(self, style.px(21), style.px(6))
        self.author = style.label(author, 23, BLUE if own else TEAL, True)
        self.message = MarkdownLabel(style, text) if markdown else style.label(text, 29, furigana=furigana)
        body.addWidget(self.author)
        body.addWidget(self.message)


class Feed(QScrollArea):
    def __init__(self, style, open_source=None, open_web=None):
        super().__init__()
        self.open_source = open_source
        self.open_web = open_web
        p = style.px
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBar(TouchScrollBar(style))
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        body = QWidget()
        body.setObjectName("feed")
        self.items = column(body, gap=p(14))
        self.items.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.setWidget(body)
        self.jump = QTimer(self)
        self.target = None
        self.at_bottom = True
        self.jump.setSingleShot(True)
        self.jump.timeout.connect(self._reveal)
        self.verticalScrollBar().actionTriggered.connect(self._detach)
        self.verticalScrollBar().sliderPressed.connect(self._detach)
        self.verticalScrollBar().valueChanged.connect(self._position_changed)
        self.verticalScrollBar().rangeChanged.connect(self._schedule)
        self.drag = FeedDrag(self)

    def _position_changed(self, value):
        self.at_bottom = value == self.verticalScrollBar().maximum()
        if not self.at_bottom:
            self._detach()

    def _detach(self):
        self.at_bottom = False
        self.target = None
        self.jump.stop()

    def _schedule(self):
        if self.target and not self.jump.isActive():
            self.jump.start(20)

    def _reveal(self):
        bar = self.verticalScrollBar()
        if not self.target or not self.target.isVisible() or bar.isSliderDown() or self.drag.dragging:
            return
        # 마지막에 붙는 출처 카드가 짧은 안내를 화면 밖으로 밀지 않게 해요.
        end = self.target.geometry().bottom() + 1
        bar.setValue(min(bar.maximum(), end - self.viewport().height()))

    def append(self, widget, scroll=True):
        self.items.addWidget(widget)
        self.drag.watch(widget)
        if scroll:
            # 직접 보낸 새 질문은 보여 주되 이후의 본문 갱신은 읽던 위치를 존중해요.
            self.target = widget
            self._schedule()

    def follow(self, widget):
        # 줄이 늘어나기 전에 바닥이었는지 봐요. 읽던 곳으로 올라가면 예약한 이동도 취소해요.
        bar = self.verticalScrollBar()
        if bar.isSliderDown() or self.drag.dragging:
            return
        if self.at_bottom or bar.value() == bar.maximum():
            self.target = widget
            self._schedule()

    def discard(self, widget):
        if getattr(self, "target", None) is widget:
            self.jump.stop()
            self.target = None
        self.items.removeWidget(widget)
        widget.hide()
        widget.deleteLater()


def stepper(style, name, callback, caption=""):
    layout = row(gap=style.px(12))
    value = style.label("", 30 if caption else 32, INK, True, CENTER)
    for delta, glyph in ((-1, "minus"), (1, "plus")):
        if delta == 1:
            layout.addWidget(value, 1)
        button = style.button("", lambda d=delta: callback(d), image=glyph, height=80,
                              name=f"{name}-{glyph}", tone="soft")
        button.setFixedWidth(style.px(88 if caption else 104))
        button.setAccessibleName((caption or name) + (" 낮추기" if delta < 0 else " 높이기"))
        if name == "idle_minutes":
            button.setAutoRepeat(True)
            button.setAutoRepeatDelay(550)
            button.setAutoRepeatInterval(180)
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
    button.setProperty("tone", "white")
    body = column(button, style.px(22), style.px(6))
    for label in (style.label(heading, 22, BLUE, True), style.label(text, 28, INK, True)):
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        body.addWidget(label)
    button.clicked.connect(lambda: callback())
    return button


class Bar(QWidget):
    def __init__(self, style, value, low, high):
        super().__init__()
        self.theme = style
        self.setFixedHeight(style.px(17))
        total = high - low or 1
        self.origin = -low / total
        self.end = (value - low) / total

    def paintEvent(self, _event):
        painter = QPainter(self)
        c = self.theme.colors
        painter.fillRect(self.rect(), QColor(c["track"]))
        start = round(self.width() * self.origin)
        end = round(self.width() * self.end)
        painter.fillRect(min(start, end), 0, abs(end - start), self.height(),
                         QColor(c[BLUE if start <= end else RED]))


def add_chart(style, body, chart, unit):
    values = [item["value"] for item in chart]
    low, high = min(0, *values), max(0, *values)
    for item in chart:
        value = item["value"]
        body.addWidget(style.label(f"{item['label']}    {value:,}{unit}", 24, INK, True))
        body.addWidget(Bar(style, value, low, high))


class SourceCode(QObject):
    ready = pyqtSignal(QImage)

    def __init__(self, payload):
        super().__init__()
        self.payload = payload

    def generate(self):
        # 긴 주소를 인코딩하는 동안에도 스크롤과 뒤로 가기는 계속 동작한다.
        image = QImage()
        try:
            qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=4)
            qr.add_data(self.payload, optimize=0)
            matrix = qr.get_matrix()
            side = len(matrix)
            pixels = bytes(0 if bit else 255 for line in matrix for bit in line)
            image = QImage(pixels, side, side, side, QImage.Format.Format_Grayscale8).copy()
        except (qrcode.exceptions.DataOverflowError, ValueError, OverflowError):
            pass
        self.ready.emit(image)


class SourceCard(QFrame):
    def __init__(self, style, feed, title, domain, payload):
        super().__init__()
        self.setObjectName("panel")
        self.theme, self.feed = style, feed
        self.domain, self.title = domain, title
        self.code = SourceCode(payload)
        self.code.ready.connect(self._render)
        self.started = False
        p = style.px
        stack = column(self)
        self.toggle = ArticleButton()
        self.toggle.setObjectName("source-qr")
        self.toggle.setCheckable(True)
        self.toggle.setProperty("tone", "plain")
        self.toggle.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.toggle.setSizePolicy(STRETCH, QSizePolicy.Policy.Preferred)
        self.toggle.setAccessibleDescription(f"{domain} · {title}")
        header = column(self.toggle, p(21), p(8))
        line = row(gap=p(8))
        site = style.label(domain, 23, SUBTLE, True)
        if site.fontMetrics().horizontalAdvance(domain) > p(280):
            site.setText("\u200b".join(domain))
            site.setAccessibleName(domain)
        line.addWidget(site, 1)
        line.addWidget(style.glyph("qr", 30))
        self.caption = style.label("", 25, BLUE, True, wrap=False)
        line.addWidget(self.caption)
        self.arrow = style.glyph("expand", 30)
        line.addWidget(self.arrow)
        header.addLayout(line)
        if title and title != domain:
            heading = style.label(title, 27, INK, True)
            metrics = heading.fontMetrics()
            if any(metrics.horizontalAdvance(word) > p(580) for word in title.split()):
                heading.setText("\u200b".join(title))
                heading.setAccessibleName(title)
            header.addWidget(heading)
        for label in self.toggle.findChildren(QLabel):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        stack.addWidget(self.toggle)

        self.detail = QWidget()
        body = column(self.detail, gap=p(12))
        body.setContentsMargins(p(18), 0, p(18), p(20))
        self.image = QLabel()
        self.image.setAccessibleName(f"{domain} QR코드")
        self.image.hide()
        body.addWidget(self.image, 0, CENTER)
        self.hint = style.label("QR코드를 만들고 있어요…", 23, SUBTLE, align=CENTER)
        body.addWidget(self.hint)
        stack.addWidget(self.detail)
        self.web = None
        if feed.open_web:
            from .maps import is_web_url

            url = QUrl.fromEncoded(payload, QUrl.ParsingMode.StrictMode)
            if is_web_url(url):
                self.web = style.button("웹에서 바로보기", lambda: feed.open_web(url),
                                        image="web", height=74, size=25, name="source-web", tone="soft")
                self.web.setAccessibleDescription(domain)
                stack.addWidget(self.web)
        self.reveal = QTimer(self)
        self.reveal.setSingleShot(True)
        self.reveal.timeout.connect(self._reveal)
        self.toggle.toggled.connect(self._expand)
        self._expand(False)

    def _expand(self, show):
        self.caption.setText("QR코드 접기" if show else "QR코드 표시하기")
        self.toggle.setAccessibleName(self.caption.text())
        self.theme.draw_icon(self.arrow, "collapse" if show else "expand")
        self.reveal.stop()
        if show:
            self.feed.jump.stop()
            if self.feed.open_source:
                self.feed.open_source(self)
            else:
                self.reveal.start(20)
            if not self.started:
                self.started = True
                QThreadPool.globalInstance().start(self.code.generate)
        self.detail.setVisible(show)

    def _render(self, image):
        if image.isNull():
            self.hint.setText("주소가 너무 길어 QR코드를 만들 수 없어요. 다른 출처를 골라 주세요.")
        else:
            # 흰 여백까지 정수 배율로 키워 검은 칸의 경계가 흐려지지 않게 한다.
            unit = max(1, self.theme.px(560) // image.width())
            side = unit * image.width()
            self.image.setFixedSize(side, side)
            self.image.setPixmap(QPixmap.fromImage(image.scaled(side, side)))
            self.image.show()
            self.hint.setText("휴대전화 카메라로 QR코드를 비춰 주세요.")
        if not self.feed.open_source and self.toggle.isChecked() and not self.visibleRegion().isEmpty():
            self.reveal.start(20)

    def _reveal(self):
        if self.detail.isVisible():
            available = self.feed.viewport().height()
            target = self if self.height() <= available else self.detail
            if target.height() > available and self.image.isVisible():
                target = self.image
            self.feed.ensureWidgetVisible(target, 0, 0)


def add_sources(style, feed, sources):
    for source in sources or []:
        raw = source.get("url") if isinstance(source, dict) else None
        if not isinstance(raw, str):
            continue
        url = QUrl(raw, QUrl.ParsingMode.StrictMode)
        if (not url.isValid() or url.scheme() != "https" or not url.host()
                or "@" in url.authority() or url.port() == 0):
            continue
        title = " ".join(str(source.get("title") or "").split())
        if title.lower().startswith(("https://", "http://")):
            title = ""
        payload = raw.encode("ascii") if raw.isascii() else bytes(url.toEncoded())
        feed.append(SourceCard(style, feed, title, url.authority(), payload), scroll=False)
