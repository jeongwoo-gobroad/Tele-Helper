"""Display-only Japanese readings, including partial replies and mixed-language reviews."""

import os
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSize
from PyQt6.QtGui import QColor, QFontDatabase
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QWidget
from tele.ui.ruby import _IPADIC, RubyLabel, _align, readings
from tele.ui.widgets import Bubble, Feed, Style, column


class ReadingTests(unittest.TestCase):
    def test_kana_between_kanji_stays_on_baseline(self):
        self.assertEqual(_align("乗り換え", "のりかえ", 7), [(7, 8, "の"), (9, 10, "か")])
        self.assertEqual(_align("お茶", "おちゃ", 0), [(1, 2, "ちゃ")])
        self.assertEqual(_align("食べ", "たべ", 0), [(0, 1, "た")])
        self.assertEqual(_align("食べ", "たま", 0), [])
        self.assertEqual(_align("駅", "*", 0), [])

    @patch("tele.ui.ruby._tagger")
    def test_preserve_offsets_and_ignore_unknown_words(self, tagger):
        tagger.return_value.parse.return_value = (
            "東京\t名詞,固有名詞,地域,一般,*,*,東京,トウキョウ,トーキョー\n"
            "謎\t名詞,一般,*,*,*,*,*\n"
            "東京\t名詞,固有名詞,地域,一般,*,*,東京,トウキョウ,トーキョー\nEOS\n"
        )
        text = "도쿄\n東京 謎  東京"
        self.assertEqual(readings(text), [(3, 5, "とうきょう"), (9, 11, "とうきょう")])
        tagger.side_effect = RuntimeError("dictionary unavailable")
        self.assertEqual(readings(text), [])

    @unittest.skipUnless(_IPADIC.is_dir() or (find_spec("MeCab") and find_spec("ipadic")),
                         "MeCab with UTF-8 IPADIC not installed")
    def test_installed_dictionary(self):
        text = "明日東京で食べます。\n내일 도쿄에서 먹어요."
        self.assertEqual([(text[i:j], kana) for i, j, kana in readings(text)],
                         [("明日", "あした"), ("東京", "とうきょう"), ("食", "た")])
        self.assertEqual(readings("日本語"), [(0, 3, "にほんご")])


class RubyLabelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if os.name == "nt":
            font = Path(os.environ["WINDIR"]) / "Fonts" / "NotoSansKR-Regular.ttf"
            if font.exists():
                QFontDatabase.addApplicationFont(str(font))

    def setUp(self):
        self.window = QWidget()
        self.window.setObjectName("tele")
        self.window.resize(720, 1280)
        self.theme = Style(self.window.size(), 120)
        self.theme.apply(self.window, False)
        self.feed = Feed(self.theme)
        column(self.window, 32).addWidget(self.feed)
        self.window.show()
        self.addCleanup(self.window.close)

    def settle(self, label):
        for _ in range(100):
            QTest.qWait(10)
            if label._job is None:
                self.app.processEvents()
                return
        self.fail("reading lookup did not finish")

    @patch("tele.ui.ruby.readings")
    def test_streaming_replacement_and_plain_text(self, lookup):
        lookup.side_effect = lambda text: [(0, 1, "えき")] if text.startswith("駅") else [(0, 1, "みず")]
        message = Bubble(self.theme, "AI", "…", furigana=True)
        self.feed.append(message)
        label = message.message
        self.assertIsInstance(label, RubyLabel)
        label.setText("駅")
        label.setText("水をください。")
        self.settle(label)
        self.assertEqual(label._spans, [(0, 1, "みず")])
        text = "水をください。\n물을 주세요."
        label.setText(text)
        self.assertEqual(label._spans, [(0, 1, "みず")])
        self.settle(label)
        self.assertEqual(label.text(), text)
        label.setText("다시 말씀해 주세요.")
        self.assertFalse(label._spans)
        self.assertNotIsInstance(Bubble(self.theme, "AI", text).message, RubyLabel)

    @patch("tele.ui.ruby.readings")
    def test_readings_above_kanji_and_wrapped_review(self, lookup):
        lookup.return_value = [(0, 3, "にほんご")]
        bubble = Bubble(self.theme, "AI", "日本語", furigana=True)
        self.feed.append(bubble, scroll=False)
        label = bubble.message
        self.settle(label)
        for dark in (False, True):
            self.theme.apply(self.window, dark)
            self.app.processEvents()
            image = label.grab().toImage()
            self.assertTrue(label._spans)
            rows = {}
            for key in ("blue", "ink"):
                color = QColor(self.theme.colors[key]).rgb()
                rows[key] = [y for y in range(image.height())
                             if any(image.pixel(x, y) == color for x in range(min(140, image.width())))]
                self.assertTrue(rows[key], key)
            self.assertLess(max(rows["blue"]), min(rows["ink"]))
            self.assertLess(max(rows["ink"]), image.height() - 1)

        text = "자연스럽게 잘 말씀하셨어요.\n" + "東京駅まで歩きます。" * 6 + "\n도쿄역까지 걸어요."
        lookup.return_value = [(i, i + 2, "とうきょう") for i in range(len(text)) if text.startswith("東京", i)]
        label.setText(text)
        self.settle(label)
        self.assertEqual(self.window.size(), QSize(720, 1280))
        self.assertGreater(label.heightForWidth(label.width()), label.sizeHint().height())
        self.assertGreaterEqual(label.height(), label.heightForWidth(label.width()))
        self.assertEqual(label.text(), text)
