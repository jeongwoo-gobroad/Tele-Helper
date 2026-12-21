import logging
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtGui import QImage

from .services import Services, ServiceError
from .store import Store
from .vision import Camera, WIDTH, HEIGHT, annotated, cell_mark

logger = logging.getLogger(__name__)


def audio_settings(values):
    for name, key in (("SINK", "volume"), ("SOURCE", "gain")):
        try:
            subprocess.run(
                [
                    "wpctl",
                    "set-volume",
                    f"@DEFAULT_AUDIO_{name}@",
                    str(values[key] / 100),
                ],
                timeout=3,
                check=True,
                capture_output=True,
            )
        except (subprocess.SubprocessError, OSError):
            raise ServiceError("소리 장치를 연결하면 저장한 설정이 적용돼요.") from None


class Controller(QObject):
    changed = pyqtSignal(str, dict)
    frame = pyqtSignal(object)
    queued = pyqtSignal(int, str, object)
    saved = pyqtSignal()

    def __init__(self, db_path, services=None):
        super().__init__()
        self.db = Store(db_path)
        self.services = services or Services()
        self.mock_camera = self.services.env.get("TELE_MOCK_CAMERA", "1") == "1"
        self.mock = self.mock_camera or self.services.mock
        self.preferences = self.db.preferences()
        self.mode = ""
        self.generation = 0
        self.messages = []
        self.lesson = {}
        self.camera = self.remote = None
        self.work = ThreadPoolExecutor(max_workers=4)
        self.audio = ThreadPoolExecutor(max_workers=1)
        self.queued.connect(self._result)
        self.saved.connect(self._refresh_history)
        self.timer = QTimer(self)
        self.timer.setInterval(66)
        self.timer.timeout.connect(self._preview)
        if not self.services.mock:
            self.audio.submit(audio_settings, self.preferences)

    def _preview(self):
        if not self.camera:
            return
        frame = self.camera.latest
        if frame is None:
            self.frame.emit(None)
            return
        frame = annotated(frame, self.camera.mark)
        self.frame.emit(
            QImage(
                frame.data, WIDTH, HEIGHT, frame.strides[0], QImage.Format.Format_BGR888
            ).copy()
        )

    def _run(self, event, fn, pool=None):
        generation = self.generation
        failure = "notice" if event == "spoken" else "error"

        def worker():
            try:
                value = fn()
            except ServiceError as exc:
                self.queued.emit(generation, failure, dict(text=str(exc)))
            except Exception as exc:
                logger.warning("%s failed (%s)", event, type(exc).__name__)
                self.queued.emit(
                    generation,
                    failure,
                    dict(text="처리하지 못했어요. 잠시 뒤 다시 시도해 주세요."),
                )
            else:
                if value is not None:
                    self.queued.emit(generation, event, value)

        (pool or self.work).submit(worker)

    def _result(self, generation, event, data):
        if generation != self.generation or not self.mode:
            return
        if event == "reply":
            if self.camera:
                self.camera.mark = cell_mark(data.get("cell"), data.pop("grid"))
            self.messages.append({"role": "assistant", "content": data["text"]})
            text = data["text"]

            def speak():
                if self.generation == generation:
                    self.services.speak(text)

            self._run("spoken", speak, self.audio)
        self.changed.emit(event, data)

    def _refresh_history(self):
        if self.mode == "history":
            try:
                self.changed.emit("history", {"items": self.db.history()})
            except Exception:
                self.changed.emit("error", {"text": "저장된 이력을 읽지 못했어요."})

    def _store(self, mode, messages, connected=False):
        if not messages:
            if connected:
                self.db.save(mode, "정우와 연결", "저장된 대화나 메모가 없어요.", [])
                self.saved.emit()
            return
        title = messages[0]["content"][:26]
        fallback = "대화 내용을 아래에 남겼어요. 요약이 준비되지 않았어요."
        if mode == "remote" and self.services.mock:
            self.db.save(mode, "정우의 메모", messages[-1]["content"][:180], messages)
            self.saved.emit()
            return
        key = self.db.save(mode, title, fallback, messages)
        self.saved.emit()

        def summarize():
            try:
                result = self.services.summary(mode, messages)
                self.db.summarize(key, **result)
                self.saved.emit()
            except Exception as exc:
                logger.warning("Summary unavailable (%s)", type(exc).__name__)

        self.work.submit(summarize)

    def _enter(self, mode):
        self.mode = mode
        self.generation += 1
        generation = self.generation

        def emit(event, text):
            self.queued.emit(generation, event, {"text": text})

        if mode == "history":
            self._refresh_history()
        if mode in ("assist", "remote"):
            self.camera = Camera(self.mock_camera, lambda msg: emit("notice", msg))
            self.timer.start()
            if mode == "remote":
                from .remote import Remote

                self.remote = Remote(
                    self.camera,
                    self.services,
                    lambda msg: emit("status", msg),
                    lambda msg: emit("note", msg),
                    lambda msgs, connected: self._store("remote", msgs, connected),
                )

    def _leave(self):
        self.generation += 1
        # 저장에 실패해도 이전 대화가 새 요청에 섞이지 않게 먼저 분리해요.
        mode, messages = self.mode, self.messages
        self.mode, self.messages, self.lesson = "", [], {}
        self.timer.stop()
        if self.remote:
            self.remote.close()
            self.remote = None
        if self.camera:
            self.camera.close()
            self.camera = None
        self.services.stop_speaking()
        self.services.cancel_recording()
        if mode in ("assist", "learn", "chat") and messages:
            self._store(mode, messages)

    def _ask(self, text):
        mode = self.mode
        if mode not in ("chat", "assist", "learn") or not text:
            return
        options = self.lesson.copy()
        if self.camera:
            options["image"], options["grid"] = self.camera.snapshot()
            self.camera.mark = None
        self.services.stop_speaking()
        self.messages.append({"role": "user", "content": text})
        history = self.messages.copy()
        self.changed.emit("status", {"text": "답변을 준비하고 있어요.", "busy": True})

        def generate():
            answer = self.services.ask(mode, history, **options)
            if mode == "assist":
                answer["grid"] = options["grid"]
            return answer

        self._run("reply", generate)

    def _book(self, data):
        start = datetime.fromisoformat(data["slot"])
        now = datetime.now(timezone(timedelta(hours=9))).replace(tzinfo=None)
        if start <= now or start.minute not in (0, 30):
            raise ServiceError("지금보다 늦은 시간을 골라 주세요.")
        slot = start.strftime("%Y년 %m월 %d일 %H시 %M분")
        topic = data["topic"].strip()
        self.changed.emit("status", {"text": "메일을 보내고 있어요.", "busy": True})

        def send():
            self.services.reserve(topic, slot)
            try:
                self.db.save(
                    "reserve",
                    topic[:32],
                    f"{slot}에 도움을 요청했어요. 정우의 답장을 기다려 주세요.",
                    [],
                )
                self.saved.emit()
            except Exception:
                return {
                    "text": "메일은 보냈어요. 이력에 저장하지 못했지만 다시 보내지 않으셔도 돼요."
                }
            return {
                "text": f"{slot}에 도와달라고 메일을 보냈어요. 정우의 답장을 기다려 주세요."
            }

        self._run("reserved", send)

    def action(self, name, data=None):
        data = data or {}
        try:
            if name == "enter":
                self._enter(data["mode"])
            elif name == "leave":
                self._leave()
            elif name == "learn":
                self.lesson = data.copy()
                self._ask(data["situation"] + " 연습을 시작해 주세요.")
            elif name == "record":
                self.services.start_recording()
                self.changed.emit(
                    "status",
                    {
                        "text": "듣고 있어요. 다 말하면 끝내기를 눌러 주세요.",
                        "busy": False,
                    },
                )
            elif name == "stop":
                wav = self.services.stop_recording()
                lang = self.lesson.get("language", "ko")
                mode = self.mode

                def transcribe():
                    text = self.services.transcribe(wav, lang)
                    if (
                        mode == "chat"
                        and self.services.mock
                        and not self.services.env.get("TELE_MOCK_TRANSCRIPT")
                    ):
                        text = "사과 두 개와 배 세 개를 그림으로 비교해 주세요."
                    return {"text": text}

                self.changed.emit(
                    "status", {"text": "말씀을 글로 바꾸고 있어요.", "busy": True}
                )
                self._run("transcript", transcribe)
            elif name == "send":
                self._ask(data["text"].strip())
            elif name == "reserve" and self.mode == "reserve":
                self._book(data)
            elif name == "settings":
                self.preferences = self.db.update(data)
                self.changed.emit("settings", self.preferences)
                if not self.services.mock:
                    values = self.preferences.copy()
                    self._run("volume", lambda: audio_settings(values), self.audio)
            elif name == "shutdown":
                if self.services.env.get("TELE_ALLOW_SHUTDOWN") != "1":
                    raise ServiceError("시험 모드에서는 전원이 꺼지지 않아요.")
                subprocess.run(
                    ["sudo", "-n", "/usr/bin/systemctl", "poweroff"],
                    check=True,
                    timeout=8,
                )
        except ServiceError as e:
            self.changed.emit("error", {"text": str(e)})
        except Exception as exc:
            logger.warning("Action %s failed (%s)", name, type(exc).__name__)
            self.changed.emit(
                "error", {"text": "실행할 수 없어요. 정우에게 알려 주세요."}
            )
