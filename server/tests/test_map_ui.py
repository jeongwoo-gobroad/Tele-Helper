"""Exercise the real touch UI with no browser process, network or audio."""

import unittest
from unittest.mock import Mock, patch
from urllib.parse import quote

if __package__:
    from . import test_ui as ui
else:
    import test_ui as ui

from PyQt6.QtCore import QSize, Qt, QUrl, pyqtSignal
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QAbstractButton, QWidget

from tele.ui.maps import is_map_url, is_web_url, search_url
from tele.ui.widgets import ArticleButton, Bubble, SourceCard


class Browser(QWidget):
    loadFinished = pyqtSignal(bool)
    loadStarted = pyqtSignal()
    urlChanged = pyqtSignal(QUrl)
    renderProcessTerminated = pyqtSignal()

    def __init__(self, parent, *args, **kwargs):
        super().__init__(parent)
        self.visits = []
        self.stop = Mock()
        self.history = Mock()
        self.history.return_value.canGoBack.return_value = False
        self.runJavaScript = Mock()

    def page(self):
        return self

    def load(self, url):
        self.visits.append(QUrl(url))

    def url(self):
        return self.visits[-1]


def places(*names):
    reply = {"text": " / ".join(names), "map_candidates": list(names),
             "sources": [{"title": "관광 안내", "url": "https://example.org/guide"}]}
    if len(names) == 1:
        reply["map_query"] = names[0]
    return reply


class MapUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ui.WindowTest.setUpClass()

    def setUp(self):
        self.create = self.enterContext(patch("tele.ui.maps.create_browser", side_effect=Browser))
        screen = ui.WindowTest()
        screen.setUp()
        self.addCleanup(screen.tearDown)
        self.w, self.backend, self.app = screen.w, screen.backend, screen.app
        self.tap, self.record = screen.tap, screen.record
        self.emit = self.backend.changed.emit

    def panel(self, place):
        self.app.processEvents()
        panel = self.w.browser_panel
        self.assertTrue(panel.isVisible())
        self.assertFalse(self.w.content.isVisible())
        self.assertTrue(self.w.date.isVisible())
        self.assertEqual(self.w.size(), QSize(720, 1280))
        self.assertEqual(panel.browser.url(), search_url(place))
        return panel

    def test_each_candidate_opens_only_on_tap_and_back_retains_original_answer(self):
        names = ("서울 경복궁", "서울 창덕궁", "서울 덕수궁")
        self.emit("settings", {"font": 120, "theme": "dark"})
        self.tap("chat")
        self.record("서울에서 가 볼 만한 궁이 어디야?")
        self.tap("send")
        calls = self.backend.calls.copy()
        self.emit("reply", places(*names))
        self.app.processEvents()
        self.create.assert_not_called()
        for index, place in enumerate(names, 1):
            name = f"map-place-{index}"
            button = self.w.page.findChild(QAbstractButton, name)
            self.assertIn(place, button.accessibleName())
            self.tap(name)
            panel = self.panel(place)
            panel.browser.loadFinished.emit(True)
            self.assertTrue(panel.list_button.isVisible() and panel.list_button.isEnabled())
            QTest.mouseClick(panel.list_button, Qt.MouseButton.LeftButton)
            panel.browser.runJavaScript.assert_called_once()
            stop = panel.browser.stop
            if index == 2:
                QTest.mouseClick(panel.close_button, Qt.MouseButton.LeftButton)
                self.app.processEvents()
            else:
                self.tap("back" if index == 1 else "home")
            stop.assert_called_once()
            self.assertIsNone(self.w.browser_panel)
            self.assertTrue(self.w.content.isVisible())
            if index < len(names):
                self.assertEqual(self.w.mode, "chat")
                self.assertEqual(self.backend.calls, calls)
        self.assertEqual(self.w.mode, "home")
        self.assertEqual(self.backend.calls, calls + [("leave", {})])

    def test_single_place_auto_opens_in_live_chat_but_never_when_reading_history(self):
        place = "대구 수성못"
        data = places(place)
        self.tap("chat")
        self.emit("reply", data)
        self.panel(place)
        self.tap("back")
        self.tap("map-place-1")
        self.panel(place)
        self.tap("home")
        self.tap("history")
        message = dict(data, role="assistant", content=data["text"])
        del message["text"]
        item = {"id": 5, "mode": "chat", "title": "산책", "summary": "산책 장소", "messages": [message]}
        self.emit("history", {"items": [item]})
        QTest.mouseClick(self.w.page.findChild(ArticleButton), Qt.MouseButton.LeftButton)
        self.app.processEvents()
        self.assertIsNone(self.w.browser_panel)
        self.assertEqual(self.create.call_count, 2)
        self.tap("map-place-1")
        panel = self.panel(place)
        self.emit("history", {"items": [dict(item, summary="수성못 근처 산책")]})
        self.assertIs(self.w.browser_panel, panel)
        self.tap("back")
        self.assertEqual(self.w.step, "detail")
        self.tap("back")
        self.assertEqual(self.w.step, "list")

    def test_offline_unconfirmed_and_unsourced_places_never_open(self):
        self.tap("chat")
        reply = places("서울 경복궁")
        self.emit("reply", dict(reply, sources=[]))
        self.emit("reply", dict(reply, text="다른 곳을 확인해 주세요."))
        self.backend.offline = True
        self.emit("reply", reply)
        self.app.processEvents()
        self.assertIsNone(self.w.page.findChild(QAbstractButton, "map-place-1"))
        self.create.assert_not_called()

    def test_timeout_and_load_failure_allow_retry_without_resending_question(self):
        self.tap("chat")
        place = "서울 경복궁"
        self.emit("reply", places(place))
        panel = self.panel(place)
        browser = panel.browser
        self.assertTrue(panel.timeout.isActive())
        panel.timeout.timeout.emit()
        browser.loadFinished.emit(True)
        self.assertTrue(panel.state.isVisible())
        self.assertTrue(browser.isHidden())
        self.assertFalse(panel.timeout.isActive())
        self.tap("map-list")
        self.assertTrue(panel.timeout.isActive())
        browser.loadFinished.emit(False)
        self.assertTrue(panel.state.isVisible())
        self.tap("map-list")
        browser.loadFinished.emit(True)
        self.assertTrue(panel.state.isHidden())
        self.assertTrue(browser.isVisible())
        self.assertEqual(browser.visits, [search_url(place)] * 3)
        self.assertEqual(self.backend.calls, [("enter", {"mode": "chat"})])

    def test_map_url_allows_only_the_expected_https_origin(self):
        place = "서울 A&B"
        url = search_url(place)
        self.assertEqual(bytes(url.toEncoded()).decode(), "https://map.kakao.com/link/search/" + quote(place))
        self.assertTrue(is_map_url(url))
        for target in ("http://map.kakao.com", "https://map.kakao.com.example.org/",
                       "https://map.kakao.com:8443/", "https://user@map.kakao.com/",
                       "file:///tmp/index.html", "javascript:void(0)", "https://example.org/"):
            with self.subTest(target=target):
                self.assertFalse(is_map_url(QUrl(target)))
                with self.assertRaises(ValueError):
                    search_url(target)

    def test_sources_offer_web_below_qr_and_preserve_the_reading_position(self):
        self.emit("settings", {"font": 120, "theme": "dark"})
        self.tap("chat")
        raw = "https://shop.example.org/item?id=a%2Fb+2#price"
        self.emit("reply", {"text": "가격 비교 자료입니다. " * 80,
                            "sources": [{"url": raw, "title": "상품 보기"}]})
        QTest.qWait(100)
        card = self.w.feed.findChild(SourceCard)
        self.assertFalse(card.started)
        self.assertGreater(card.web.y(), card.toggle.geometry().bottom())
        self.assertEqual(card.web.accessibleName(), "웹에서 바로보기")
        bar = self.w.feed.verticalScrollBar()
        bar.setValue(bar.maximum())
        before = bar.value()
        calls = self.backend.calls.copy()
        self.tap("source-web")
        self.app.processEvents()
        panel = self.w.browser_panel
        self.assertEqual(bytes(panel.url.toEncoded()), card.code.payload)
        self.assertEqual(panel.title.text(), "shop.example.org")
        panel.browser.urlChanged.emit(QUrl("https://checkout.example.org"))
        self.assertEqual(panel.title.text(), "checkout.example.org")
        panel.browser.loadFinished.emit(True)
        self.assertFalse(panel.fold.isActive())
        self.assertFalse(panel.list_button.isEnabled())
        self.tap("close-web")
        self.assertIsNone(self.w.browser_panel)
        self.assertEqual(before, bar.value())
        self.assertFalse(card.started)
        self.assertEqual(self.backend.calls, calls)

    def test_web_in_guidance_and_history_requires_a_tap(self):
        source = {"url": "https://example.org/source"}
        self.tap("assist")
        self.emit("reply", {"text": "이 단계를 확인해 보세요.", "sources": [source]})
        QTest.qWait(70)
        self.create.assert_not_called()
        feed = self.w.feed
        self.tap("source-web")
        self.tap("back")
        self.assertIs(self.w.feed, feed)
        self.tap("home")
        self.tap("history")
        item = {"mode": "assist", "title": "자료", "summary": "도움말",
                "messages": [{"role": "assistant", "content": "자료", "sources": [source]}]}
        self.w._detail(item)
        self.app.processEvents()
        self.tap("source-web")
        self.tap("back")
        self.assertEqual(self.w.step, "detail")
        self.assertEqual(self.create.call_count, 2)

    def test_no_direct_browser_for_offline_or_non_public_sources(self):
        for raw in ("https://user@example.org", "https://localhost", "https://router.local",
                    "https://127.0.0.1/", "https://[::1]/", "https://10.0.0.1", "https://0x7f000001",
                    "https://example.org:8080", "http://shop.example.org", "intent://app", "file:///tmp"):
            with self.subTest(raw=raw):
                self.assertFalse(is_web_url(QUrl(raw)))
        self.backend.offline = True
        self.tap("chat")
        self.emit("reply", places("대구 수성못"))
        self.assertIsNone(self.w.feed.findChild(SourceCard).web)
        self.create.assert_not_called()

    def test_redirect_outside_map_does_not_run_page_scripts(self):
        self.tap("chat")
        self.emit("reply", places("서울 창덕궁"))
        panel = self.panel("서울 창덕궁")
        panel.browser.visits.append(QUrl("https://example.org/"))
        panel.browser.loadFinished.emit(True)
        self.assertTrue(panel.state.isVisible())
        self.assertTrue(panel.browser.isHidden())
        self.assertFalse(panel.fold.isActive())
        panel.browser.runJavaScript.assert_not_called()

    def test_missing_webengine_preserves_navigation_and_chat(self):
        self.create.side_effect = ImportError()
        self.tap("chat")
        self.emit("reply", places("서울 경복궁"))
        self.app.processEvents()
        self.assertIsNone(self.w.browser_panel.browser)
        self.assertTrue(self.w.browser_panel.state.isVisible())
        self.assertFalse(self.w.browser_panel.timeout.isActive())
        self.tap("close-map")
        self.assertTrue(self.w.record.isVisible() and self.w.record.isEnabled())
        self.assertEqual(self.backend.calls, [("enter", {"mode": "chat"})])

    def test_review_receives_its_own_speech_hint(self):
        for name in ("learn", "conversation", "영어", "초급"):
            self.tap(name)
        self.emit("reply", {"text": "Hello!"})
        self.record("Good morning.")
        self.tap("send")
        self.emit("reply", {"text": "Good morning!", "_speech_id": 5})
        self.tap("review")
        self.emit("review", {"text": "인사를 잘하셨어요.", "_speech_id": 6})
        self.emit("speech_ready", {"_speech_id": 5})
        self.app.processEvents()
        label = self.w.speech_labels[6]
        self.assertTrue(label.isVisible())
        self.assertEqual(label.parent().message.text(), "인사를 잘하셨어요.")
        self.emit("speech_ready", {"_speech_id": 6})
        self.assertFalse(self.w.speech_timer.isActive())

    def test_speech_progress_matches_its_bubble_and_map_until_that_turn_is_ready(self):
        self.tap("chat")
        self.emit("reply", {"text": "공원도 좋아요.", "_speech_id": 41})
        first = self.w.speech_labels[41]
        self.assertIsInstance(first.parent(), Bubble)
        self.assertEqual(first.parent().message.text(), "공원도 좋아요.")
        self.emit("reply", dict(places("대구 수성못"), _speech_id=42))
        panel = self.panel("대구 수성못")
        self.assertTrue(self.w.speech_timer.isActive())
        self.assertTrue(panel.speech.isVisible())
        self.emit("speech_ready", {"_speech_id": 41})
        self.assertNotIn(41, self.w.speech_labels)
        for dots in (1, 2, 3, 2, 1):
            text = "음성으로 합성 중" + "." * dots
            self.assertEqual(self.w.speech_labels[42].text(), text)
            self.assertEqual(panel.speech.text(), text)
            self.w.speech_timer.timeout.emit()
        self.emit("speech_ready", {"_speech_id": 42})
        self.assertTrue(panel.speech.isHidden())
        self.assertFalse(self.w.speech_timer.isActive())
        self.tap("back")
        self.emit("reply", {"text": "산책하세요.", "_speech_id": 43})
        self.tap("home")
        self.assertFalse(self.w.speech_labels)
        self.assertFalse(self.w.speech_timer.isActive())
        self.tap("chat")
        self.emit("reply", {"text": "다른 대화", "_speech_id": 44})
        self.emit("speech_ready", {"_speech_id": 43})
        self.assertTrue(self.w.speech_timer.isActive())
        self.assertEqual(list(self.w.speech_labels), [44])
