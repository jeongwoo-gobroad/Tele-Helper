import logging
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from PyQt6 import sip
from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtGui import QImage

from .helper import helper_name, with_particle
from .framing import Framing
from .markdown import ChatDocument
from .services import Services, ServiceError
from .services import lesson
from .services.usb_audio import alsa_duplex_present
from .store import Store
from .vision import Camera, annotated, guidance_images, guidance_mark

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
    audio_checked = pyqtSignal()

    def __init__(self, db_path, services=None):
        super().__init__()
        self.services = services or Services()
        self.helper_name = helper_name(self.services.env)
        self.assist_search = self.services.env.get("TELE_OFFLINE") != "1"
        self.db = Store(db_path, default_voice=self.services.env.get("TELE_VOICE"))
        self.preferences = self.db.preferences()
        self.offline = self.services.env.get("TELE_OFFLINE") == "1"
        self.mode = ""
        self.generation = 0
        self.power_job = None
        self.messages = []
        self.lesson = {}
        self.lesson_state = "ready"
        self.lesson_deep = False
        self.retries = 0
        self.suggested_deep = False
        self.camera = self.remote = None
        self.work = ThreadPoolExecutor(max_workers=4)
        self.audio = ThreadPoolExecutor(max_workers=1)
        self.sample_job = None
        self._speech_serial = 0
        self._pending_speech = set()
        self.queued.connect(self._result)
        self.saved.connect(self._refresh_history)
        self.timer = QTimer(self)
        self.timer.setInterval(66)
        self.timer.timeout.connect(self._preview)
        self.usb_timer = QTimer(self)
        self.usb_timer.setInterval(2000)
        self.usb_timer.timeout.connect(self._poll_usb)
        self.usb_job = None
        self.audio_checked.connect(self._finish_audio_check)
        self._configure_devices()

    def _configure_devices(self):
        self.usb_timer.stop()
        self._audio_pending = False
        choice = self.preferences["debugging"]
        if choice is not None:
            flag = "1" if choice or self.offline else "0"
            env = dict(self.services.env, TELE_MOCK_CAMERA=flag, TELE_MOCK_AUDIO=flag)
            env.setdefault("TELE_AUDIO_DEVICE", "usb")
            self.services = Services(env)
        self.mock_camera = self.services.env.get("TELE_MOCK_CAMERA", "1") == "1"
        self.mock = self.mock_camera or self.services.mock
        self.usb = getattr(self.services, "usb_audio", None)
        self._alsa_connected = False
        self._prepare_voice()
        if self.usb or not self.mock:
            self.usb_timer.start()
            self._poll_usb()
        if not self.usb and not self.services.mock:
            self.audio.submit(audio_settings, self.preferences)

    @property
    def audio_connected(self):
        return self.usb.current.connected if self.usb else self._alsa_connected

    def _poll_usb(self):
        usb = self.usb
        services = self.services
        if not usb and self.mock:
            return
        if self.usb_job and not self.usb_job.done():
            self._audio_pending = True
            return
        self._audio_pending = False
        values = self.preferences.copy()

        def refresh():
            if usb:
                previous = usb.current, usb.status
                usb.refresh(values)
                changed = previous != (usb.current, usb.status)
            else:
                connected = alsa_duplex_present()
                if self.services is not services:
                    return
                changed = self._alsa_connected != connected
                self._alsa_connected = connected
            if self.services is services and changed and not sip.isdeleted(self):
                self.changed.emit("usb", {})

        self.usb_job = self.work.submit(refresh)
        self.usb_job.add_done_callback(self._notify_audio_check)

    def _notify_audio_check(self, _job):
        if not sip.isdeleted(self):
            self.audio_checked.emit()

    def _finish_audio_check(self):
        # 장치를 확인하는 도중 움직인 슬라이더는 마지막 값만 바로 반영해요.
        if self._audio_pending:
            self._poll_usb()

    def _prepare_voice(self):
        # 낭독과 같은 작업 큐를 써서 첫 문장이 바로 와도 모델은 한 번만 열어요.
        if self.preferences["tts_engine"] == "local" and self.services.local_synthesis_enabled:
            self.audio.submit(self.services.preload_local)

    @property
    def camera_full_frame(self):
        view = self.camera.view if self.camera else None
        return bool(view and view.full_frame)

    def _preview(self):
        if not self.camera:
            return
        view = self.camera.view
        if view is None:
            self.frame.emit(None)
            return
        # 편집할 때는 바깥 여백을 빼서 가로로 돌린 화면도 크게 보여 줘요.
        if self._editing_camera():
            frame = view.phone.copy()
        else:
            frame = annotated(view.frame, self.camera.mark)
        height, width = frame.shape[:2]
        self.frame.emit(QImage(frame.data, width, height, frame.strides[0], QImage.Format.Format_BGR888).copy())

    def _editing_camera(self):
        return self.mode == "settings" or (self.mode == "remote" and getattr(self.remote, "device", None) is not None)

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

        return (pool or self.work).submit(worker)

    def _result(self, generation, event, data):
        if generation != self.generation or not self.mode:
            return
        if event == "speech_ready":
            speech_id = data["_speech_id"]
            if speech_id not in self._pending_speech:
                return
            self._pending_speech.remove(speech_id)
        spoken = ""
        if self.mode == "learn":
            if event == "review":
                if self.lesson_state != "reviewing":
                    return
                self.lesson_state = "finished"
                self.messages.append({"role": "assistant", "content": data["text"], "review": True})
                spoken = data["text"]
            elif event in ("reply", "transcript", "error"):
                self.lesson_state = "ready"
        if event == "reply":
            if self.camera:
                mark = guidance_mark(data, data.pop("grid"), data.pop("bounds"))
                revision = data.pop("revision")
                if not self.camera.apply_mark(mark, revision) and mark:
                    # 영상 크기가 바뀌면 지난 위치는 이력에도 남기지 않아요.
                    data.update(mode="none", cell="", vertex="", color="", opacity=0)
                    data["text"] += "\n화면이 바뀌어 위치 표시는 지웠어요."
            message = {"role": "assistant", "content": data["text"]}
            if self.mode == "learn" and data.get("sources"):
                message["sources"] = data["sources"]
            if self.mode in ("chat", "assist"):
                fields = (("mode", "cell", "vertex", "color", "opacity", "sources")
                          if self.mode == "assist" else ("chart", "unit", "sources", "map_query", "map_candidates"))
                for key in fields:
                    if data.get(key):
                        message[key] = data[key]
            self.messages.append(message)
            spoken = ChatDocument(data["text"]).toPlainText() if self.mode == "chat" else data["text"]
        if spoken.strip():
            speech_id = self._speak(spoken)
            if speech_id is not None:
                # 말풍선에만 붙이는 번호라 대화 기록과 다음 질문에 남지 않아요.
                data = dict(data, _speech_id=speech_id)
        self.changed.emit(event, data)
        if (event == "reply" and self.mode == "assist" and not self.suggested_deep
                and 0 < self.preferences["deep_after"] <= self.retries):
            self.suggested_deep = True
            self.changed.emit("suggest_deep", {})

    def _speak(self, text, *, sample=False):
        generation = self.generation
        services = self.services
        options = {key: self.preferences[key] for key in ("tts_engine", "ai_voice", "ai_speed", "ai_volume")}
        speech_id = None
        notified = False

        def ready():
            nonlocal notified
            if not notified:
                notified = True
                self.queued.emit(generation, "speech_ready", {"_speech_id": speech_id})

        def play():
            if self.generation != generation:
                return
            if speech_id is not None:
                if speech_id not in self._pending_speech:
                    return
                try:
                    services.speak(text, **options, on_playback=ready)
                finally:
                    # 재생 전에 합성이 실패하거나 중단돼도 준비 표시를 내려요.
                    ready()
                return
            services.speak(text, **options)
            if sample:
                message = "모의 입력 중이라 소리가 나지 않아요." if services.mock else "미리 듣기를 마쳤어요."
                if services.mock and options["tts_engine"] == "local" and services.local_synthesis_enabled:
                    message = "목소리를 만들었어요. 모의 모드라 소리는 나지 않아요."
                return {"text": message, "busy": False}

        if sample:
            if self.sample_job and not self.sample_job.done():
                return
            if not self.preferences["volume"] or not options["ai_volume"]:
                self.changed.emit("status", {"text": "소리 크기를 올린 뒤 들어 보세요.", "busy": False})
                return
            self.changed.emit("status", {"text": "AI 목소리를 준비하고 있어요.", "busy": True})
            self.sample_job = self._run("status", play, self.audio)
        elif self.preferences["volume"] and options["ai_volume"]:
            if not services.mock or (options["tts_engine"] == "local" and services.local_synthesis_enabled):
                self._speech_serial += 1
                speech_id = self._speech_serial
                self._pending_speech.add(speech_id)
            self._run("spoken", play, self.audio)
            return speech_id

    def _cancel_pending_speech(self):
        for speech_id in tuple(self._pending_speech):
            self.queued.emit(self.generation, "speech_ready", {"_speech_id": speech_id})

    def _refresh_history(self):
        if self.mode == "history":
            try:
                self.changed.emit("history", {"items": self.db.history()})
            except Exception:
                self.changed.emit("error", {"text": "저장된 이력을 읽지 못했어요."})

    def _store(self, mode, messages, connected=False):
        if not messages:
            if connected:
                title = f"{with_particle(self.helper_name, '과/와')} 연결"
                self.db.save(mode, title, "저장된 대화나 메모가 없어요.", [])
                self.saved.emit()
            return
        if mode == "learn" and len(messages) == 1 and messages[0].get("practice"):
            return
        title = messages[0]["content"][:26]
        if mode == "learn" and messages[-1].get("review"):
            # 끝낸 회화에는 한국어 리뷰가 있어 요약을 다시 요청하지 않아요.
            self.db.save(mode, title, messages[-1]["content"], messages)
            self.saved.emit()
            return
        fallback = "대화 내용을 아래에 남겼어요. 요약이 준비되지 않았어요."
        if mode == "remote" and self.services.mock:
            self.db.save(mode, f"{self.helper_name}의 메모", messages[-1]["content"][:180], messages)
            self.saved.emit()
            return
        key = self.db.save(mode, title, fallback, messages)
        self.saved.emit()

        def summarize():
            try:
                result = self.services.summary(mode, messages)
                if mode == "learn":
                    result["title"] = title
                self.db.summarize(key, **result)
                self.saved.emit()
            except Exception as exc:
                logger.warning("Summary unavailable (%s)", type(exc).__name__)

        self.work.submit(summarize)

    def _enter(self, mode, device=False):
        self.mode = mode
        self.retries = 0
        self.suggested_deep = False
        self.generation += 1
        generation = self.generation

        def emit(event, text):
            self.queued.emit(generation, event, {"text": text})

        if mode == "history":
            self._refresh_history()
        if mode == "assist" or (mode == "remote" and not device):
            self.camera = Camera(self.mock_camera, lambda msg: emit("notice", msg), self.preferences["framing"])
            self.timer.start()
        if mode == "remote":
            from .remote import Remote

            self.remote = Remote(
                None if device else self.camera,
                self.services,
                lambda msg: emit("status", msg),
                lambda msg: emit("note", msg),
                lambda msgs, connected: self._store("remote", msgs, connected),
            )

    def _leave(self):
        self.generation += 1
        self._pending_speech.clear()
        self.sample_job = None
        # 저장에 실패해도 이전 대화가 새 요청에 섞이지 않게 먼저 분리해요.
        mode, messages = self.mode, self.messages
        self.mode, self.messages, self.lesson = "", [], {}
        self.lesson_state = "ready"
        self.lesson_deep = False
        self.timer.stop()
        if self.remote:
            self.remote.close()
            self.remote = None
        if self.camera:
            self.camera.close()
            self.camera = None
        self.services.stop_speaking()
        if self.usb:
            self.work.submit(self.services.end_capture(discard=True))
        else:
            self.services.cancel_recording()
        if mode in ("assist", "learn", "chat") and messages:
            self._store(mode, messages)

    def _ask(self, text, *, web_required=False, deep=False, retry=False):
        mode = self.mode
        if mode not in ("chat", "assist", "learn") or not text:
            return
        options = dict(self.lesson, deep=deep)
        if mode in ("chat", "learn"):
            options["web_required"] = web_required
        if mode == "learn":
            if not self.lesson or self.lesson_state != "ready":
                return
            self.lesson_state = "asking"
            self.lesson_deep = deep
        view = None
        if mode == "assist" and self.camera:
            view = self.camera.snapshot()
            self.camera.mark = None
        # 같은 단계의 버튼 입력만 세요. 새 질문이나 진행, 모델 변경은 새로 시작해요.
        repeated = mode == "assist" and retry and not deep and text == "잘 안돼요"
        self.retries = self.retries + 1 if repeated else 0
        if not repeated:
            self.suggested_deep = False
        self._cancel_pending_speech()
        self.services.stop_speaking()
        message = {"role": "user", "content": text}
        if mode == "learn" and not self.messages:
            message["practice"] = self.lesson["practice"]
            message["language"] = self.lesson["language"]
        self.messages.append(message)
        history = self.messages.copy()
        self.changed.emit("status", {"text": "답변을 준비하고 있어요…", "busy": True})
        generation = self.generation

        def progress(text):
            if generation != self.generation:
                raise ServiceError("대화가 끝났어요.")
            self.queued.emit(generation, "partial", {"text": text})

        def generate():
            if generation != self.generation:
                return
            if view is not None:
                options.update(guidance_images(view.phone, view.original))
                if view.full_frame:
                    options["full_frame"] = True
            answer = self.services.ask(mode, history, on_text=progress, **options)
            if view is not None:
                answer["grid"] = options["grid"]
                answer["bounds"] = view.bounds
                answer["revision"] = view.revision
            return answer

        self._run("reply", generate)

    def _start_lesson(self, data):
        if self.lesson:
            return
        options = {key: data.get(key) for key in ("language", "level", "situation")}
        options["practice"] = data.get("practice", "study")
        conversation = options["practice"] == "conversation"
        if conversation:
            # 이전 화면에서 고른 학습 상황이 새 회화의 주제가 되지 않게 해요.
            options["situation"] = ""
        lesson.validate(**options)
        self.lesson = options
        kind = "실제 회화 · 프리토킹" if conversation else f"학습 · {options['situation']}"
        title = f"{options['language']} {kind} · {options['level']}"
        self._ask(title, web_required=data.get("web_required") is True, deep=data.get("deep") is True)

    def _review(self):
        if self.lesson.get("practice") != "conversation" or self.lesson_state != "ready":
            return
        # 첫 요청은 연습을 시작할 때 자동으로 보낸 문구예요.
        if not any(item["role"] == "user" and reply["role"] == "assistant"
                   for item, reply in zip(self.messages[1:], self.messages[2:])):
            raise ServiceError("먼저 한 번 말씀하시고 답변을 들어 보세요.")
        self._cancel_pending_speech()
        self.services.stop_speaking()
        generation = self.generation
        history = self.messages.copy()
        options = {key: self.lesson[key] for key in ("language", "level", "situation")}
        options["deep"] = self.lesson_deep
        self.lesson_state = "reviewing"
        self.changed.emit("status", {"text": "한국어로 회화를 돌아보고 있어요…", "busy": True})

        def review():
            if generation == self.generation:
                return self.services.review(history, **options)

        self._run("review", review)

    def _book(self, data):
        start = datetime.fromisoformat(data["slot"])
        now = datetime.now(timezone(timedelta(hours=9))).replace(tzinfo=None)
        if start <= now or start.minute not in (0, 30):
            raise ServiceError("지금보다 늦은 시간을 골라 주세요.")
        slot = start.strftime("%Y년 %m월 %d일 %H시 %M분")
        topic = data["topic"].strip()
        self.changed.emit("status", {"text": "메일을 보내고 있어요.", "busy": True})

        services = self.services

        def send():
            services.reserve(topic, slot)
            try:
                self.db.save(
                    "reserve",
                    topic[:32],
                    f"{slot}에 도움을 요청했어요. {self.helper_name}의 답장을 기다려 주세요.",
                    [],
                )
                self.saved.emit()
            except Exception:
                return {
                    "text": "메일은 보냈어요. 이력에 저장하지 못했지만 다시 보내지 않으셔도 돼요."
                }
            return {
                "text": f"{slot}에 도와달라고 메일을 보냈어요. {self.helper_name}의 답장을 기다려 주세요."
            }

        self._run("reserved", send)

    def _power(self, action):
        if self.services.env.get("TELE_ALLOW_SHUTDOWN") != "1":
            raise ServiceError("이 기기에서는 전원을 끄거나 다시 시작할 수 없어요.")
        if self.power_job and not self.power_job.done():
            return
        generation = self.generation
        verb = {"shutdown": "poweroff", "reboot": "reboot"}[action]

        def run():
            # 작업을 기다리다 전원 화면을 나갔다면 실행하지 않아요.
            if generation != self.generation:
                return
            try:
                subprocess.run(["sudo", "-n", "/usr/bin/systemctl", verb], check=True, timeout=8)
            except (subprocess.SubprocessError, OSError):
                raise ServiceError(f"전원 설정을 확인해 주세요. {self.helper_name}에게 도움을 요청해 보세요.") from None

        text = "전원을 끄고 있어요." if action == "shutdown" else "다시 시작하고 있어요."
        self.changed.emit("status", {"text": text, "busy": True})
        self.power_job = self._run("status", run)

    def action(self, name, data=None):
        data = data or {}
        try:
            if name == "enter":
                self._enter(data["mode"], data.get("device") is True)
            elif name == "leave":
                self._leave()
            elif name == "learn" and self.mode == "learn":
                self._start_lesson(data)
            elif name == "review" and self.mode == "learn":
                self._review()
            elif name == "record":
                if self.mode == "learn" and (not self.lesson or self.lesson_state != "ready"):
                    return
                self._cancel_pending_speech()
                self.services.start_recording()
                if self.mode == "learn":
                    self.lesson_state = "recording"
                self.changed.emit(
                    "status",
                    {
                        "text": "듣고 있어요. 다 말하면 끝내기를 눌러 주세요.",
                        "busy": False,
                    },
                )
            elif name == "stop":
                if self.mode == "learn":
                    if self.lesson_state != "recording":
                        return
                    self.lesson_state = "ready"
                services, generation = self.services, self.generation
                collect = services.end_capture() if self.usb else None
                wav = None if collect else services.stop_recording()
                lang = self.lesson.get("language", "ko")
                mode = self.mode
                if mode == "learn":
                    self.lesson_state = "transcribing"

                def transcribe():
                    recording = collect() if collect else wav
                    if generation != self.generation:
                        return
                    text = services.transcribe(recording, lang, scenario=mode)
                    return {"text": text}

                self.changed.emit(
                    "status", {"text": "말씀을 글로 바꾸고 있어요.", "busy": True}
                )
                self._run("transcript", transcribe)
            elif name == "send":
                self._ask(
                    data["text"].strip(), web_required=data.get("web_required") is True,
                    deep=data.get("deep") is True, retry=data.get("retry") is True,
                )
            elif name == "reserve" and self.mode == "reserve":
                self._book(data)
            elif name == "voice_sample" and self.mode == "settings":
                samples = {"ja": "こんにちは。一緒に日本語で話しましょう。",
                           "en": "Hello! Let's practice English together."}
                self._speak(samples.get(data.get("language"), "안녕하세요. 이 목소리로 안내해 드릴게요."), sample=True)
            elif name == "camera-open" and self._editing_camera() and not self.camera:
                generation = self.generation
                self.camera = Camera(self.mock_camera,
                                     lambda msg: self.queued.emit(generation, "notice", {"text": msg}),
                                     self.preferences["framing"])
                self.timer.start()
            elif name == "camera-preview" and self._editing_camera() and self.camera:
                if framing := Framing.read(data.get("framing")):
                    self.camera.configure(framing)
            elif name == "camera-close" and self.camera:
                if self._editing_camera():
                    self.timer.stop()
                    self.camera.close()
                    self.camera = None
            elif name == "settings":
                before = self.preferences
                if "debugging" in data:
                    if self.mode != "settings" or self.offline or type(data["debugging"]) is not bool:
                        self.changed.emit("settings", before)
                        return
                    self.services.stop_speaking()
                    self.generation += 1
                    self.sample_job = None
                if "tts_engine" in data and (self.mode != "settings" or
                        (self.sample_job and not self.sample_job.done())):
                    return
                self.preferences = self.db.update(data)
                if "framing" in data and self.camera:
                    self.camera.configure(self.preferences["framing"])
                if before["debugging"] != self.preferences["debugging"]:
                    self._configure_devices()
                elif before["tts_engine"] != self.preferences["tts_engine"]:
                    self._prepare_voice()
                self.changed.emit("settings", self.preferences)
                if not self.services.mock and any(
                    before[key] != self.preferences[key] for key in ("volume", "gain")
                ):
                    if self.usb:
                        self._poll_usb()
                    else:
                        values = self.preferences.copy()
                        self._run("volume", lambda: audio_settings(values), self.audio)
            elif self.mode == "shutdown" and name in ("shutdown", "reboot"):
                self._power(name)
        except ServiceError as e:
            self.changed.emit("error", {"text": str(e)})
        except Exception as exc:
            logger.warning("Action %s failed (%s)", name, type(exc).__name__)
            self.changed.emit(
                "error", {"text": f"실행할 수 없어요. {self.helper_name}에게 알려 주세요."}
            )
