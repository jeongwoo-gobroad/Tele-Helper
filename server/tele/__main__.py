import os
import signal
import sys
from pathlib import Path

from dotenv import load_dotenv
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication

from .audio_locale import prepare_audio_locale
from .controller import Controller
from .display import IdleDimmer
from .ui import Window
from .wifi import Wifi
from .wifi_monitor import WifiMonitor
from .wifi_saved import SavedWifi, WifiStore


def main():
    os.umask(0o077)
    root = Path(__file__).resolve().parents[1]
    load_dotenv(root / ".env", interpolate=False)
    # 화면 언어와 날짜는 유지하고 라이브러리가 로케일을 다시 읽는 경우도 대비해요.
    os.environ["LC_MESSAGES"] = "C"
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv)
    prepare_audio_locale()
    app.setFont(QFont("Noto Sans CJK KR"))
    store = root / "state" / "sessions.sqlite3"
    backend = Controller(store)
    wifi = SavedWifi(Wifi(), WifiStore(store.parent, Path.home() / ".config" / "tele-helper"))
    window = Window(backend, wifi=WifiMonitor(wifi, app))
    IdleDimmer(app, backend)
    signal.signal(signal.SIGTERM, lambda *_: app.quit())
    if os.environ.get("TELE_WINDOWED") == "1":
        window.show()
    else:
        window.showFullScreen()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
