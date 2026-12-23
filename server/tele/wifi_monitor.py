"""Keep desktop network operations separate from calls, speech and the UI thread."""

from PyQt6 import sip
from PyQt6.QtCore import QObject, QThreadPool, QTimer, pyqtSignal

from .wifi import UNAVAILABLE, Status, WifiError


class WifiMonitor(QObject):
    changed = pyqtSignal(object)
    finished = pyqtSignal(str, object, str)
    _result = pyqtSignal(str, object, object, str)

    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.service = service
        self.current = Status("checking")
        self.busy = ""
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self._result.connect(self._finish)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(5000)
        self.startup_error = ""
        self._run("startup", service.startup)

    @property
    def preferred(self):
        return self.service.preferred

    def forget(self):
        return self._run("forget", self.service.forget)

    def refresh(self):
        if not self.busy and not self.pool.activeThreadCount():
            self._run("status", None)

    def scan(self):
        return self._run("scan", self.service.scan)

    def enable(self):
        return self._run("enable", self.service.enable)

    def join(self, network, password):
        return self._run("join", lambda: self.service.connect(network, password))

    def _run(self, job, operation):
        if self.busy:
            return False
        if operation:
            self.busy = job

        def worker():
            value, error = None, ""
            try:
                if operation:
                    value = operation()
            except WifiError as exc:
                error = str(exc)
            except Exception:  # noqa: BLE001 - Qt 작업 경계에서 예외 내용에 든 연결 정보를 숨겨요.
                error = UNAVAILABLE
            # 연결 실패 뒤에는 이전 망으로 돌아갔는지 기기에 다시 물어봐요.
            try:
                state = value if isinstance(value, Status) else self.service.status()
            except Exception:  # noqa: BLE001 - 상태 조회가 실패해도 다음 갱신은 계속 받아요.
                state = Status("unavailable")
            # 업데이트로 앱을 다시 열 때 기존 화면이 먼저 닫힐 수 있어요.
            if not sip.isdeleted(self):
                self._result.emit(job, state, value, error)

        self.pool.start(worker)
        return True

    def _finish(self, job, state, value, error):
        if job == "startup":
            self.startup_error = error
        elif job in ("join", "forget") and not error:
            self.startup_error = ""
        if self.current != state:
            self.current = state
            self.changed.emit(state)
        if job != "status":
            self.busy = ""
            self.finished.emit(job, value, error)
