"""Keep the DSI panel readable on wake without activating a hidden control."""

import logging
import os
from pathlib import Path

from PyQt6.QtCore import QEvent, QObject, Qt, QTimer

logger = logging.getLogger(__name__)
Event = QEvent.Type
WAKE = {Event.TouchBegin, Event.MouseButtonPress, Event.MouseButtonDblClick,
        Event.TabletPress, Event.Wheel, Event.KeyPress}
ACTIVITY = WAKE | {Event.TouchUpdate, Event.TouchEnd, Event.MouseButtonRelease,
                   Event.MouseMove, Event.TabletMove, Event.TabletRelease, Event.KeyRelease}


class Backlight:
    def __init__(self, path, marker=None):
        self.path = path
        self.marker = marker
        self.previous = None
        # 서비스가 어두운 상태에서 중단됐다면 같은 로그인 세션에서만 복원해요.
        if path and marker and marker.is_file():
            try:
                self.previous = int(marker.read_text())
                self.restore()
            except (ValueError, OSError):
                self.previous = None

    @classmethod
    def detect(cls):
        panels = sorted(Path("/sys/class/backlight").glob("*/brightness"))
        dsi = [p for p in panels if p.parent.name.startswith("panel_backlight")]
        runtime = os.environ.get("XDG_RUNTIME_DIR")
        marker = Path(runtime) / "tele-helper.brightness" if runtime else None
        paths = dsi or panels
        return cls(paths[0] if len(paths) == 1 else None, marker)

    def dim(self):
        if self.previous is not None or self.path is None:
            return
        try:
            current = int(self.path.read_text())
            if current <= 1:
                return
            if self.marker:
                self.marker.write_text(str(current))
            # 밝기 0은 패널에 따라 완전히 꺼지므로 1을 사용해요.
            self.path.write_text("1")
            self.previous = current
        except (OSError, ValueError):
            logger.warning("Cannot lower panel brightness")

    def restore(self):
        if self.previous is None:
            return
        try:
            if int(self.path.read_text()) == 1 and self.previous > 1:
                self.path.write_text(str(self.previous))
            self.previous = None
            if self.marker:
                self.marker.unlink(missing_ok=True)
        except (OSError, ValueError):
            logger.warning("Cannot restore panel brightness")


class IdleDimmer(QObject):
    def __init__(self, app, backend, panel=None):
        super().__init__(app)
        self.backend = backend
        self.panel = panel or Backlight.detect()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._idle)
        self.wake_touch = False
        self.minutes = backend.preferences["idle_minutes"]
        self.restart()
        app.installEventFilter(self)
        backend.changed.connect(self._update)
        app.aboutToQuit.connect(self.panel.restore)

    def _update(self, kind, data):
        if kind == "settings":
            self.minutes = data["idle_minutes"]
        if kind in ("settings", "reply", "note", "status", "error", "transcript", "reserved"):
            self.restart()

    def restart(self):
        self.panel.restore()
        if self.minutes and self.panel.path:
            self.timer.start(self.minutes * 60_000)
        else:
            self.timer.stop()

    def _idle(self):
        remote = self.backend.remote
        if ((remote and remote.connected and not remote.stopped.is_set())
                or self.backend.services.audio_active):
            self.restart()
        elif self.minutes:
            self.panel.dim()

    def eventFilter(self, target, event):
        kind = event.type()
        if self.wake_touch and kind in (Event.TouchUpdate, Event.TouchEnd, Event.TouchCancel):
            self.wake_touch = kind == Event.TouchUpdate
            event.accept()
            return True
        if kind in ACTIVITY:
            dimmed = self.panel.previous is not None
            if dimmed and kind not in WAKE:
                return False
            self.restart()
            if dimmed:
                self.wake_touch = kind == Event.TouchBegin
                event.accept()
                return True
        return False
