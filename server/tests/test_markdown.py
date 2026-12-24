"""Exercise chat formatting with synthetic replies and a temporary history."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QFont, QFontDatabase, QTextCursor
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
from tele.controller import Controller
from tele.markdown import ChatDocument, MarkdownLabel
from tele.services import Services, assistant
from tele.store import Store
from tele.ui import Window
from tele.ui.widgets import Bubble, SourceCard, Style

SIZE = QSize(720, 1280)
REPLY = "## 사진 찾기\n\n1. **사진**을 여세요.\n2. *어제*를 골라요."


class MarkdownTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if os.name == "nt":
            for weight in ("Regular", "Bold"):
                path = Path(os.environ["WINDIR"]) / "Fonts" / f"NotoSansKR-{weight}.ttf"
                if path.exists():
                    QFontDatabase.addApplicationFont(str(path))

    def test_chat_prompt_and_code_preserve_function_calls_and_indentation(self):
        text = "아래 예시예요. ([참고](https://example.org/x))\n\n```py\nif ready():\n    start()\n```"
        payload = json.dumps({"text": text, "chart": [], "unit": ""})
        part = {"type": "output_text", "text": payload}
        with patch.object(assistant, "openai") as post:
            post.return_value = {"status": "completed", "output": [{"type": "message", "content": [part]}]}
            result = assistant.ask({}, "chat", [{"role": "user", "content": "예시를 보여 주세요."}])
        instructions = post.call_args.kwargs["json"]["instructions"]
        self.assertIn("마크다운", instructions)
        self.assertNotIn("마크다운은 쓰지 마세요", instructions)
        self.assertNotIn("https", result["text"])
        self.assertIn("if ready():\n    start()", result["text"])
        self.assertNotIn("```", ChatDocument(result["text"]).toPlainText())

    def test_only_chat_ai_bubbles_render_markup_and_speech_is_plain(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        path = Path(folder) / "test.db"
        Store(path).update({"font": 120, "theme": "dark"})
        ctrl = Controller(path, Services({"TELE_OFFLINE": "1"}))
        window = Window(ctrl, SIZE)

        def close():
            window.close()
            ctrl.audio.shutdown()
            ctrl.work.shutdown()
            window.deleteLater()
            ctrl.deleteLater()
            self.app.processEvents()

        self.addCleanup(close)
        window.show()
        window._enter("chat")
        ctrl.messages.append({"role": "user", "content": "**그대로**"})
        window._begin_reply()
        bubble = window.pending
        for text in ("## 사진 찾기\n\n1. **사", REPLY):
            ctrl.changed.emit("partial", {"text": text})
            self.app.processEvents()
            self.assertIs(window.pending, bubble)
            self.assertEqual(bubble.message.document.firstBlock().blockFormat().headingLevel(), 2)
        data = {"text": REPLY, "sources": [{"title": "참고 자료", "url": "https://example.org"}]}
        with patch.object(ctrl, "_speak") as speak:
            ctrl._result(ctrl.generation, "reply", data)
        self.assertEqual(bubble.message.text(), "사진 찾기\n사진을 여세요.\n어제를 골라요.")
        self.assertEqual(bubble.message.accessibleName(), bubble.message.text())
        speak.assert_called_once_with(bubble.message.text())
        window._enter("history")
        record = ctrl.db.history()[0]
        self.assertEqual(record["messages"][-1]["content"], REPLY)
        window._detail(record)
        self.app.processEvents()
        self.assertEqual(len(window.feed.findChildren(MarkdownLabel)), 1)
        self.assertIn("**그대로**", [b.message.text() for b in window.feed.findChildren(Bubble)])
        self.assertEqual(len(window.feed.findChildren(SourceCard)), 1)
        doc = window.feed.findChild(MarkdownLabel).document
        self.assertIsNotNone(doc.lastBlock().textList())
        self.assertTrue(doc.find("어제").charFormat().fontItalic())
        self.assertGreaterEqual(doc.find("사진", doc.firstBlock().length()).charFormat().fontWeight(),
                                QFont.Weight.Bold)
        self.assertEqual(window.size(), SIZE)

    def test_no_html_or_clickable_media_and_no_image_reads(self):
        style = Style(SIZE, 120)
        source = ('<b>그대로</b> [이름](file:///example) ![사진](https://example.org/image) '
                  '![로컬](file:///image) [전화](tel:000)')
        with patch.object(ChatDocument, "loadResource", autospec=True) as load:
            label = MarkdownLabel(style, source)
            label.resize(540, label.heightForWidth(540))
            label.grab()
            load.assert_not_called()
        self.assertEqual(label.text(), "<b>그대로</b> 이름 사진 로컬 전화")
        self.assertEqual(label.textInteractionFlags(), Qt.TextInteractionFlag.NoTextInteraction)
        cursor = QTextCursor(label.document)
        while cursor.movePosition(QTextCursor.MoveOperation.NextCharacter):
            self.assertFalse(cursor.charFormat().isAnchor() or cursor.charFormat().isImageFormat())

    def test_large_text_wraps_long_code_lists_and_quotes(self):
        label = MarkdownLabel(Style(SIZE, 120), "")
        label.show()
        for source in (
            "```\n" + "abcdefgh" * 50 + "\n```",
            "\n".join("  " * n + "- 글" for n in range(16)),
            ">" * 20 + " " + "길게 이어진 인용문입니다. " * 12,
        ):
            label.setText(source)
            label.resize(530, label.heightForWidth(530))
            QTest.qWait(10)
            self.assertLessEqual(label.document.size().width(), label.width())
            self.assertLessEqual(label.document.size().height(), label.height())
        label.close()
