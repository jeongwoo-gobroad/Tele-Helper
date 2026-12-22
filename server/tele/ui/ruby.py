"""Local Japanese readings for the display. Speech and stored text stay unchanged."""

import math
import re
from functools import lru_cache
from pathlib import Path
from threading import Lock

from PyQt6.QtCore import QObject, QSize, QSizeF, QThreadPool, pyqtSignal
from PyQt6.QtGui import (
    QAbstractTextDocumentLayout,
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextFormat,
    QTextObjectInterface,
)
from PyQt6.QtWidgets import QLabel

_KANJI = re.compile(r"[々〇㐀-䶿一-鿿豈-﫿]+")
_KANA = str.maketrans({n: n - 0x60 for n in range(ord("ァ"), ord("ヶ") + 1)})
_IPADIC = Path("/var/lib/mecab/dic/ipadic-utf8")
_LOCK = Lock()


@lru_cache(maxsize=1)
def _tagger():
    import MeCab

    if _IPADIC.is_dir():
        return MeCab.Tagger(f"-d {_IPADIC}")
    import ipadic

    return MeCab.Tagger(ipadic.MECAB_ARGS)


def _align(surface, reading, start):
    # ‘乗り換え’에서 ‘り’와 ‘え’는 그대로 두고 乗과 換 위에만 읽는 법을 얹어요.
    runs = list(_KANJI.finditer(surface))
    if not runs or not re.fullmatch(r"[ぁ-ゖー]+", reading):
        return []
    prefix = surface[:runs[0].start()].translate(_KANA)
    if not reading.startswith(prefix):
        return []
    pos = len(prefix)
    result = []
    for i, run in enumerate(runs):
        last = i == len(runs) - 1
        stop = len(surface) if last else runs[i + 1].start()
        kana = surface[run.end():stop].translate(_KANA)
        end = len(reading) - len(kana) if last else reading.find(kana, pos + 1)
        if end <= pos or not reading.startswith(kana, end):
            return []
        result.append((start + run.start(), start + run.end(), reading[pos:end]))
        pos = end + len(kana)
    return result


def readings(text):
    result = []
    try:
        # MeCab의 분석 버퍼는 공유하므로 한 번에 한 문장씩 처리해요.
        with _LOCK:
            rows = _tagger().parse(text).splitlines()
        offset = 0
        for row in rows:
            surface, tab, features = row.partition("\t")
            if not tab or not surface:
                continue
            start = text.find(surface, offset)
            if start < 0:
                break
            offset = start + len(surface)
            fields = features.split(",")
            if len(fields) > 7 and _KANJI.search(surface):
                # IPADIC의 8번째 필드는 발음(トーキョー)이 아닌 표기(トウキョウ)예요.
                result.extend(_align(surface, fields[7].translate(_KANA), start))
    except (ImportError, RuntimeError, OSError, ValueError, AttributeError):
        return []
    return result


class _Lookup(QObject):
    ready = pyqtSignal(str, object)

    def __init__(self, text):
        super().__init__()
        self.text = text

    def run(self):
        self.ready.emit(self.text, readings(self.text))


_OBJECT = QTextFormat.ObjectTypes.UserObject.value + 1
_BASE = QTextFormat.Property.UserProperty.value + 1
_RUBY = _BASE + 1


class RubyLabel(QLabel, QTextObjectInterface):
    """Keep QLabel.text() plain and lay out each kanji and reading as one inline object."""

    def __init__(self, style):
        super().__init__()
        self.theme = style
        self._job = None
        self._spans = []
        self._doc = QTextDocument(self)
        self._doc.setDocumentMargin(0)
        self._doc.setUndoRedoEnabled(False)
        self._doc.documentLayout().registerHandler(_OBJECT, self)

    def setText(self, text):
        old = self.text()
        if text == old:
            return
        super().setText(text)
        if self._spans:
            # 스트리밍 중에는 이미 표시한 앞부분을 유지하고 새 문맥으로 다시 읽어요.
            self._render(self._spans if text.startswith(old) else [])
        self._request()

    def _request(self):
        if self._job is None and _KANJI.search(self.text()):
            self._job = _Lookup(self.text())
            self._job.ready.connect(self._complete)
            QThreadPool.globalInstance().start(self._job.run)

    def _complete(self, text, spans):
        self._job = None
        if self.text().startswith(text):
            self._render(spans)
        if text != self.text():
            self._request()

    def _render(self, spans):
        self._spans = spans
        doc = self._doc
        doc.clear()
        if spans:
            self._ruby_font = QFont(self.font())
            self._ruby_font.setPixelSize(round(self.font().pixelSize() * 0.6))
            self._ruby_metrics = QFontMetrics(self._ruby_font)
            doc.setDefaultFont(self.font())
            cursor = QTextCursor(doc)
            # 말풍선을 갱신할 때 단어마다 줄바꿈을 다시 계산하지 않게 해요.
            cursor.beginEditBlock()
            plain = QTextCharFormat()
            text = self.text()
            offset = 0
            for start, end, reading in spans:
                cursor.insertText(text[offset:start], plain)
                group = QTextCharFormat()
                group.setObjectType(_OBJECT)
                group.setProperty(_BASE, text[start:end])
                group.setProperty(_RUBY, reading)
                cursor.insertText("\ufffc", group)
                # 한자만 있는 줄에도 글자의 기준선 아래 공간을 확보해요.
                cursor.insertText("\u200b", plain)
                offset = end
            cursor.insertText(text[offset:], plain)
            doc.setTextWidth(-1)
            cursor.endEditBlock()
            self._natural = doc.size().toSize()
        self.updateGeometry()
        self.update()

    def intrinsicSize(self, doc, pos, fmt):
        body = self.fontMetrics().horizontalAdvance(fmt.property(_BASE))
        ruby = self._ruby_metrics.horizontalAdvance(fmt.property(_RUBY))
        return QSizeF(max(body, ruby + self.theme.px(4)),
                      self.fontMetrics().ascent() + self._ruby_font.pixelSize())

    def drawObject(self, painter, rect, doc, pos, fmt):
        painter.save()
        x, y = round(rect.center().x()), round(rect.bottom())
        base, ruby = fmt.property(_BASE), fmt.property(_RUBY)
        metrics = self.fontMetrics()
        painter.setFont(self.font())
        painter.setPen(self.palette().windowText().color())
        painter.drawText(x - metrics.horizontalAdvance(base) // 2, y, base)
        painter.setFont(self._ruby_font)
        painter.setPen(QColor(self.theme.colors["blue"]))
        painter.drawText(x - self._ruby_metrics.horizontalAdvance(ruby) // 2,
                         y - metrics.ascent(), ruby)
        painter.restore()

    def sizeHint(self):
        return self._natural if self._spans else super().sizeHint()

    def minimumSizeHint(self):
        if not self._spans:
            return super().minimumSizeHint()
        return QSize(0, self._natural.height()) if self.wordWrap() else self._natural

    def heightForWidth(self, width):
        if not self._spans:
            return super().heightForWidth(width)
        self._doc.setTextWidth(width if self.wordWrap() else -1)
        return math.ceil(self._doc.size().height())

    def paintEvent(self, event):
        if not self._spans:
            return super().paintEvent(event)
        painter = QPainter(self)
        height = self.heightForWidth(self.width())
        painter.translate(0, max(0, (self.height() - height) // 2))
        context = QAbstractTextDocumentLayout.PaintContext()
        context.palette = self.palette()
        self._doc.documentLayout().draw(painter, context)
