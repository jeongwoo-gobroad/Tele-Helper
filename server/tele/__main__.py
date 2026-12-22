import locale
import os
import signal
import sys
from pathlib import Path

from dotenv import load_dotenv
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication

from .controller import Controller
from .display import IdleDimmer
from .ui import Window
from .wifi import Wifi
from .wifi_monitor import WifiMonitor
from .wifi_saved import SavedWifi, WifiStore


def prepare_audio_locale():
    # Qt 초기화 뒤 PyAV가 FFmpeg의 한국어 오류 메시지를 ASCII로 읽다 멈추는 걸 막아요.
    if hasattr(locale, "LC_MESSAGES"):
        locale.setlocale(locale.LC_MESSAGES, "C")


def main():
    os.umask(0o077)
    root = Path(__file__).resolve().parents[1]
    load_dotenv(root / ".env", interpolate=False)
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
