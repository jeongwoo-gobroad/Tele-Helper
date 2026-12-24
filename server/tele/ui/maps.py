"""Temporary Chromium views for Kakao Map and user-selected sources."""

import re
from urllib.parse import quote

from PyQt6.QtCore import QTimer, Qt, QUrl
from PyQt6.QtWidgets import QWidget

from ..services.places import safe_map_query
from .widgets import BLUE, CENTER, INK, SUBTLE, TEAL, column, row


def search_url(place):
    query = safe_map_query(place)
    if not query:
        raise ValueError("공개 장소 이름을 확인해 주세요.")
    return QUrl("https://map.kakao.com/link/search/" + quote(query, safe=""))


def is_map_url(url):
    return (url.isValid() and url.scheme() == "https" and url.host() == "map.kakao.com"
            and url.port(443) == 443 and not url.userInfo())


def is_web_url(url):
    # 검색 결과와 이동 중 거치는 주소에 같은 규칙을 적용해요.
    if (not url.isValid() or url.scheme() != "https" or url.port(443) != 443
            or "@" in url.authority()):
        return False
    host = bytes(QUrl.toAce(url.host())).decode("ascii").lower().rstrip(".")
    labels = host.split(".")
    return (len(labels) >= 2 and labels[-1].isalpha() and len(labels[-1]) >= 2
            and labels[-1] not in {"localhost", "local", "lan", "internal", "home", "arpa", "onion"}
            and all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part) for part in labels))


# 카카오맵의 목록 접기 버튼이 있는 경우에만 지도를 넓혀요.
_FOLD = """
(() => {
  const tab = document.getElementById('shadow.toggle');
  if (tab?.classList.contains('toggle') && tab.getBoundingClientRect().left > 100)
    tab.click();
})()
"""
_TOGGLE = """
(() => {
  const tab = document.getElementById('shadow.toggle');
  if (tab?.classList.contains('toggle')) tab.click();
})()
"""


def create_browser(parent):
    from PyQt6.QtWebEngineCore import (
        QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor,
    )
    from PyQt6.QtWebEngineWidgets import QWebEngineView

    class Requests(QWebEngineUrlRequestInterceptor):
        def interceptRequest(self, info):
            url = info.requestUrl()
            if url.scheme() not in ("about", "blob", "data") and not is_web_url(url):
                info.block(True)

    allowed = parent.allowed

    class Page(QWebEnginePage):
        def acceptNavigationRequest(self, url, kind, main):
            return allowed(url) if main else url.scheme() in ("https", "about")

        def createWindow(self, kind):
            return None

        def javaScriptConsoleMessage(self, *args):
            pass

        def chooseFiles(self, *args):
            return []

        def javaScriptAlert(self, *args):
            pass

        def javaScriptConfirm(self, *args):
            return False

        def javaScriptPrompt(self, *args):
            return False, ""

    # 자식은 만든 순서대로 정리돼요. 브라우저가 닫힌 뒤 임시 프로필을 해제해요.
    view = QWebEngineView(parent)
    profile = QWebEngineProfile(parent)
    profile.setUrlRequestInterceptor(Requests(profile))
    profile.setHttpAcceptLanguage("ko-KR,ko;q=0.9")
    profile.downloadRequested.connect(lambda request: request.cancel())
    page = Page(profile, view)
    view.setPage(page)
    view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
    view.setAcceptDrops(False)
    page.setAudioMuted(True)
    page.permissionRequested.connect(lambda permission: permission.deny())
    page.authenticationRequired.connect(lambda _, auth: auth.setUser(""))
    attr = QWebEngineSettings.WebAttribute
    for flag in (attr.JavascriptCanOpenWindows, attr.JavascriptCanAccessClipboard,
                 attr.LocalContentCanAccessFileUrls, attr.FullScreenSupportEnabled,
                 attr.ScreenCaptureEnabled, attr.PluginsEnabled):
        page.settings().setAttribute(flag, False)
    return view


class BrowserPanel(QWidget):
    def __init__(self, theme, url, back, *, place=""):
        super().__init__()
        self.map = bool(place)
        self.allowed = is_map_url if self.map else is_web_url
        if not self.allowed(url):
            raise ValueError("열 수 없는 주소입니다.")
        self.setObjectName("map-panel" if self.map else "source-browser")
        self.speech_id = None
        self.url = url
        self.browser = None
        self.stopped = False
        p = theme.px
        body = column(self, p(18), p(12))
        top = row(gap=p(12))
        top.addWidget(theme.glyph("map" if self.map else "web", 42, BLUE))
        self.title = theme.label("", 30, INK, True, wrap=False)
        self.parent_width = p(475)
        self._title(place or url.host())
        top.addWidget(self.title, 1)
        top.addWidget(theme.label("카카오맵" if self.map else "웹 출처", 23, SUBTLE, True, CENTER, False))
        body.addLayout(top)
        self.speech = theme.label("", 20, TEAL, True, CENTER)
        self.speech.hide()
        body.addWidget(self.speech)
        self.loading = ("지도" if self.map else "웹페이지") + "를 불러오고 있어요…"
        self.state = theme.label(self.loading, 26, SUBTLE, True, CENTER)
        body.addWidget(self.state)
        self.canvas = column()
        body.addLayout(self.canvas, 1)
        controls = row(gap=p(12))
        self.action = "목록 열기·접기" if self.map else "이전 웹페이지"
        self.list_button = theme.button(self.action, self._navigate, name="map-list" if self.map else "web-back",
                                        tone="soft", width=322, size=26)
        self.close_button = theme.button("지도 닫기" if self.map else "웹 닫기", back,
                                         name="close-map" if self.map else "close-web",
                                         tone="primary", width=322, size=27)
        controls.addWidget(self.list_button, 1)
        controls.addWidget(self.close_button, 1)
        body.addLayout(controls)
        self.list_button.setEnabled(False)
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self._failed)
        self.fold = QTimer(self)
        self.fold.setSingleShot(True)
        self.fold.timeout.connect(lambda: self._run(_FOLD))
        self.start = QTimer(self)
        self.start.setSingleShot(True)
        self.start.timeout.connect(self._load)
        self.start.start(0)

    def _title(self, name):
        self.title.setAccessibleName(name)
        self.title.setText(self.title.fontMetrics().elidedText(name, Qt.TextElideMode.ElideMiddle,
                                                               self.parent_width))

    def show_speech(self, text):
        self.speech.setText(text)
        self.speech.setVisible(bool(text))

    def _load(self):
        if self.stopped:
            return
        if self.browser is None:
            try:
                self.browser = create_browser(self)
            except (ImportError, RuntimeError, AttributeError):
                self.state.setText("웹 화면을 열 수 없어요. 가족에게 앱 업데이트를 부탁해 주세요.")
                return
            self.canvas.addWidget(self.browser, 1)
            self.browser.loadFinished.connect(self._loaded)
            self.browser.page().renderProcessTerminated.connect(self._failed)
            if not self.map:
                self.browser.urlChanged.connect(self._url_changed)
                self.browser.loadStarted.connect(self._starting)
        self._starting()
        self.browser.show()
        self.browser.load(self.url)

    def _url_changed(self, url):
        if not self.stopped and is_web_url(url):
            self._title(url.host())

    def _starting(self):
        if self.stopped:
            return
        self.list_button.setEnabled(False)
        self.state.setText(self.loading)
        self.state.show()
        self.timeout.start(25000)

    def _loaded(self, ok):
        if self.stopped or not self.timeout.isActive():
            return
        if not ok or not self.allowed(self.browser.url()):
            self._failed()
            return
        self.timeout.stop()
        self.state.hide()
        self.list_button.setText(self.action)
        self.list_button.setEnabled(self.map or self.browser.history().canGoBack())
        if self.map:
            self.fold.start(1200)

    def _failed(self, *_):
        if self.stopped:
            return
        self.timeout.stop()
        self.fold.stop()
        self.browser.stop()
        self.browser.hide()
        self.state.setText("지도를 열지 못했어요. 인터넷 연결을 확인하고 다시 눌러 주세요."
                           if self.map else "웹페이지를 열지 못했어요. 닫고 QR코드로도 보실 수 있어요.")
        self.state.show()
        self.list_button.setText("다시 열기")
        self.list_button.setEnabled(True)

    def _run(self, script):
        if not self.stopped and self.browser and is_map_url(self.browser.url()):
            self.browser.page().runJavaScript(script)

    def _navigate(self):
        if self.browser.isHidden():
            self._load()
        elif not self.map:
            self.browser.back()
        else:
            self.fold.stop()
            self._run(_TOGGLE)

    def stop(self):
        self.stopped = True
        self.start.stop()
        self.timeout.stop()
        self.fold.stop()
        if self.browser:
            self.browser.stop()


class MapPanel(BrowserPanel):
    def __init__(self, theme, place, back):
        super().__init__(theme, search_url(place), back, place=place)
