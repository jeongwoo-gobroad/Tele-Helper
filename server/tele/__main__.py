import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication

from .controller import Controller
from .ui import Window


def main():
    os.umask(0o077)
    root = Path(__file__).resolve().parents[1]
    load_dotenv(root / ".env", interpolate=False)
    app = QApplication(sys.argv)
    app.setFont(QFont("Noto Sans CJK KR"))
    store = root / "state" / "sessions.sqlite3"
    backend = Controller(store)
    window = Window(backend)
    if os.environ.get("TELE_WINDOWED") == "1":
        window.show()
    else:
        window.showFullScreen()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
