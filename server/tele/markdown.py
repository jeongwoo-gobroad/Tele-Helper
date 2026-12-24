"""Read-only Markdown for chat replies. The saved message is the original source."""

import math

from PyQt6.QtCore import QByteArray, QSize, Qt
from PyQt6.QtGui import (
    QAbstractTextDocumentLayout,
    QColor,
    QFont,
    QPainter,
    QPalette,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextFormat,
    QTextOption,
)
from PyQt6.QtWidgets import QLabel, QSizePolicy


class ChatDocument(QTextDocument):
    def __init__(self, source, font=None):
        super().__init__()
        self.setUndoRedoEnabled(False)
        self.setDocumentMargin(0)
        if font is not None:
            self.setDefaultFont(font)
        self.setMarkdown(source, QTextDocument.MarkdownFeature.MarkdownNoHTML)
        if "[" in source or "<" in source:
            self._remove_media()

    def loadResource(self, kind, url):
        # 파일, 네트워크, 인라인 이미지 어느 쪽도 읽지 않아요.
        return QByteArray()

    def _remove_media(self):
        # 링크는 이름만 남겨요. 검증된 주소는 기존 출처 카드에서 QR로 열어요.
        spans = []
        block = self.begin()
        while block.isValid():
            it = block.begin()
            while not it.atEnd():
                fragment = it.fragment()
                fmt = fragment.charFormat()
                if fmt.isImageFormat() or fmt.isAnchor():
                    text = fragment.text()
                    if fmt.isImageFormat():
                        text = fmt.property(QTextFormat.Property.ImageAltText) or ""
                    spans.append((fragment.position(), fragment.length(), text))
                it += 1
            block = block.next()
        cursor = QTextCursor(self)
        for start, length, text in reversed(spans):
            cursor.setPosition(start)
            cursor.setPosition(start + length, QTextCursor.MoveMode.KeepAnchor)
            cursor.insertText(text, QTextCharFormat())

    def fit_bubble(self):
        option = self.defaultTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setDefaultTextOption(option)
        em = self.defaultFont().pixelSize()
        self.setIndentWidth(em * 1.55)
        cursor = QTextCursor(self)
        cursor.beginEditBlock()
        block = self.begin()
        while block.isValid():
            cursor.setPosition(block.position())
            fmt = block.blockFormat()
            if fmt.nonBreakableLines():
                fmt.setBackground(QColor(90, 147, 228, 36))
                fmt.setNonBreakableLines(False)
            if fmt.property(QTextFormat.Property.BlockQuoteLevel):
                fmt.setLeftMargin(em * .65)
                fmt.setRightMargin(0)
            if (items := block.textList()) and items.format().indent() > 3:
                indent = items.format()
                indent.setIndent(3)
                items.setFormat(indent)
            if block.position():
                fmt.setTopMargin(em * (.15 if block.textList() else .4))
            cursor.setBlockFormat(fmt)
            if level := fmt.headingLevel():
                # 기본 제목 크기는 본문의 두 배라 큰 글자 화면에서 너무 자주 줄이 바뀌어요.
                heading = QTextCharFormat()
                heading.setProperty(QTextFormat.Property.FontSizeAdjustment, 1 if level <= 2 else 0)
                heading.setFontWeight(QFont.Weight.Bold)
                cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
                cursor.mergeCharFormat(heading)
            block = block.next()
        cursor.endEditBlock()


class MarkdownLabel(QLabel):
    def __init__(self, style, source):
        super().__init__()
        self.setFont(style.font(29))
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setText(source)

    def setText(self, text):
        self.document = ChatDocument(text, self.font())
        self.document.fit_bubble()
        plain = self.document.toPlainText()
        super().setText(plain)
        self.setAccessibleName(plain)
        self.natural = self.document.size().toSize()
        self.updateGeometry()
        self.update()

    def sizeHint(self):
        return self.natural

    def minimumSizeHint(self):
        return QSize(0, self.natural.height())

    def heightForWidth(self, width):
        self.document.setTextWidth(max(1, width))
        return math.ceil(self.document.size().height())

    def paintEvent(self, event):
        self.document.setTextWidth(self.width())
        context = QAbstractTextDocumentLayout.PaintContext()
        context.palette = self.palette()
        context.palette.setColor(QPalette.ColorRole.Text, self.palette().windowText().color())
        painter = QPainter(self)
        self.document.documentLayout().draw(painter, context)
