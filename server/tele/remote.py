"""One authenticated WebRTC call per consent. The rendezvous never receives media."""

import asyncio
import io
import json
import threading
import time
import wave
from fractions import Fraction

import numpy as np
import requests
from aiortc import (
    AudioStreamTrack,
    RTCConfiguration,
    RTCIceServer,
    RTCPeerConnection,
    RTCSessionDescription,
    VideoStreamTrack,
)
from aiortc.mediastreams import MediaStreamError
from av import AudioFrame, AudioResampler, VideoFrame

from .audio_locale import prepare_audio_locale
from .device_control import DeviceControl
from .helper import helper_name, with_particle
from .services import ServiceError
from .services.usb_audio import audio_command
from .vision import HEIGHT, WIDTH


def parse_command(raw):
    if not isinstance(raw, str) or len(raw) > 1200:
        return None
    try:
        cmd = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    if not isinstance(cmd, dict):
        return None
    kind = cmd.get("type")
    if kind in ("device-request", "device-stop") and len(cmd) == 1:
        return cmd
    if kind == "device-scroll":
        if (set(cmd) == {"type", "version", "direction"} and type(cmd["version"]) is int
                and 0 < cmd["version"] < 2**53 and type(cmd["direction"]) is int
                and cmd["direction"] in (-1, 1)):
            return cmd
        return None
    if kind == "device-tap":
        if (set(cmd) == {"type", "version", "x", "y"} and type(cmd["version"]) is int
                and 0 < cmd["version"] < 2**53
                and all(type(cmd[k]) in (int, float) and 0 <= cmd[k] < 1 for k in ("x", "y"))):
            return cmd
        return None
    version = {}
    if "revision" in cmd and kind in ("point", "box", "clear"):
        if type(cmd["revision"]) is not int or not 0 <= cmd["revision"] < 2**53:
            return None
        version["revision"] = cmd["revision"]
    if kind == "note":
        if isinstance(cmd.get("text"), str) and cmd["text"].strip():
            return {"type": kind, "text": cmd["text"].strip()[:140]}
    elif kind == "clear":
        return {"type": kind, **version}
    elif kind in ("box", "point"):
        keys = "xywh" if kind == "box" else "xy"
        if not all(type(cmd.get(k)) in (float, int) and 0 <= cmd[k] <= 1 for k in keys):
            return None
        if kind == "box" and (
            cmd["w"] <= 0
            or cmd["h"] <= 0
            or cmd["x"] + cmd["w"] > 1
            or cmd["y"] + cmd["h"] > 1
        ):
            return None
        return {"type": kind, **{k: cmd[k] for k in keys}, **version}
    return None


class Screen(VideoStreamTrack):
    def __init__(self, camera):
        super().__init__()
        self.camera = camera
        self.start = None

    async def recv(self):
        if self.camera.closed.is_set():
            raise MediaStreamError
        await asyncio.sleep(1 / 15)
        frame = self.camera.latest
        if frame is None:
            frame = np.full((HEIGHT, WIDTH, 3), 35, np.uint8)
        image = VideoFrame.from_ndarray(frame, format="bgr24")
        if not self.start:
            self.start = time.monotonic()
        image.pts = int(90000 * (time.monotonic() - self.start))
        image.time_base = Fraction(1, 90000)
        return image


class Transcripts:
    def __init__(self, services, record):
        prepare_audio_locale()
        self.services = services
        self.audio = CallAudio(services)
        self.record = record
        self.buffers = {"user": bytearray(), "assistant": bytearray()}
        self.tasks = set()

    def feed(self, role, pcm):
        if self.services.mock:
            return
        self.buffers[role].extend(pcm)
        if len(self.buffers[role]) >= 32000 * 15:
            self.flush(role)

    def flush(self, role):
        pcm = self.buffers[role]
        self.buffers[role] = bytearray()
        if (
            len(pcm) < 6400
            or np.max(np.abs(np.frombuffer(pcm, dtype="<i2").astype(float))) < 350
        ):
            return
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            wav.writeframes(pcm)

        async def decode(timestamp):
            try:
                text = await asyncio.to_thread(self.services.transcribe, buf.getvalue())
                self.record(timestamp, role, text)
            except ServiceError:
                self.record(timestamp, role, "[전사하지 못한 구간]")

        job = asyncio.create_task(decode(time.time()))
        self.tasks.add(job)
        job.add_done_callback(self.tasks.discard)

    async def finish(self):
        for role in self.buffers:
            self.flush(role)
        await asyncio.gather(*self.tasks, return_exceptions=True)


async def alsa(program, serial=None):
    if serial is None:
        command = [program, "-q", "-t", "raw", "-f", "S16_LE", "-r", "16000", "-c", "1"]
    else:
        command = audio_command(program, 16000, serial)
    return await asyncio.create_subprocess_exec(
        *command,
        stdin=asyncio.subprocess.PIPE
        if program == "aplay"
        else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE
        if program == "arecord"
        else asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
    )


async def terminate(process):
    if process is not None and process.returncode is None:
        try:
            process.terminate()
            await asyncio.wait_for(process.wait(), 1)
        except TimeoutError:
            process.kill()
            await process.wait()
        except ProcessLookupError:
            pass


class CallAudio:
    def __init__(self, services):
        self.mock = services.mock
        self.monitor = None if services.mock else getattr(services, "usb_audio", None)
        # 통화 도중 새로 꽂은 마이크로는 녹음을 시작하지 않아요.
        self.initial = self.monitor.current if self.monitor is not None else None
        self.failed = set()
        self.processes = {}
        self.last_frame = {}
        self.last_sound = {}
        self.reopened = set()

    def transferred(self, side, pcm):
        now = time.monotonic()
        self.last_frame[side] = now
        # 무음 패킷도 도착할 수 있어, 최근 소리와 입출력 동작을 구분해요.
        if np.std(np.frombuffer(pcm, dtype="<i2")) > 80:
            self.last_sound[side] = now

    def status(self, connected_at):
        now = time.monotonic()

        def state(side):
            if self.mock:
                return "mock"
            if side in self.failed or self.changed(side):
                return "unavailable"
            if side not in self.last_frame:
                return "waiting" if now - connected_at < 5 else "missing"
            if now - self.last_frame[side] > 3:
                return "missing"
            if now - self.last_sound.get(side, -10) < 1.5:
                return "active"
            return "quiet"

        return {"type": "audio", "source": state("source"), "sink": state("sink")}

    async def recover(self, side, notice):
        # 실제로 사용하던 USB 장치가 그대로인 경우에만 끊긴 프로세스를 한 번 다시 열어요.
        if (self.monitor is not None and side in self.last_frame and side not in self.reopened
                and side not in self.failed and not self.changed(side)
                and getattr(self.monitor.current, side) == getattr(self.initial, side)):
            self.reopened.add(side)
            await self.stop(side)
            if side not in self.failed and not self.changed(side):
                return True
        await self.fail(side, notice)
        return False

    @staticmethod
    async def wait_for_devices(services, stopped):
        monitor = None if services.mock else getattr(services, "usb_audio", None)
        # 첫 검색이나 양방향 프로필 전환 중 빈 목록을 통화가 끝날 때까지 고정하지 않아요.
        deadline = time.monotonic() + 3
        while getattr(monitor, "discovering", False) and not stopped.is_set() and time.monotonic() < deadline:
            await asyncio.sleep(0.05)

    def changed(self, side):
        if self.monitor is None:
            return False
        target = getattr(self.initial, side)
        if type(target) is not int or target <= 0:
            return True
        current = getattr(self.monitor.current, side)
        if current is not None:
            return current != target
        # 목록 조회 실패와 실제 분리를 구분해요. 이미 고정한 스트림만 다음 확인까지 유지해요.
        failed_at = getattr(self.monitor, "probe_failed_at", None)
        process = self.processes.get(side)
        return (failed_at is None or time.monotonic() - failed_at >= 5
                or process is None or process.returncode is not None)

    def warning(self):
        if self.mock:
            return "연습 모드라 서로 소리가 들리지 않아요. 화면과 메모로 안내받을 수 있어요."
        if self.monitor is None:
            return ""
        missing = [label for side, label in (("source", "마이크"), ("sink", "이어폰"))
                   if side in self.failed or self.changed(side)]
        if not missing:
            return ""
        target = with_particle("와 ".join(missing), "을/를")
        return f"{target} 쓸 수 없어요. 이어폰을 연결한 뒤 통화를 다시 시작해 주세요."

    async def open(self, side):
        if side in self.failed or self.changed(side):
            raise OSError
        if side not in self.processes:
            program = "arecord" if side == "source" else "aplay"
            if self.monitor is None:
                self.processes[side] = await alsa(program)
            else:
                self.processes[side] = await alsa(program, getattr(self.initial, side))
                if side in self.failed or self.changed(side):
                    raise OSError
        return self.processes[side]

    async def stop(self, side):
        await terminate(self.processes.pop(side, None))

    async def fail(self, side, notice):
        if side not in self.failed:
            self.failed.add(side)
            if self.monitor is not None:
                notice(self.warning())
            elif side == "source":
                notice("마이크가 연결되지 않았어요. 화면을 보며 안내받을 수 있어요.")
            else:
                notice("스피커가 연결되지 않았어요. 아래 메모를 확인해 주세요.")
        await self.stop(side)

    async def check(self, notice):
        # 상대가 말하지 않아 재생 작업이 대기 중일 때도 분리된 장치를 닫아요.
        for side in ("source", "sink"):
            if side not in self.failed and self.changed(side):
                await self.fail(side, notice)


class Microphone(AudioStreamTrack):
    def __init__(self, log, notice, stopped):
        super().__init__()
        self.stopped = stopped
        self.pts = 0
        self.audio = getattr(log, "audio", None) or CallAudio(log.services)
        self.log = log
        self.notice = notice
        self.mock = log.services.mock
        self.next_frame = None
        self.reading = None

    def _discard_read(self):
        task, self.reading = self.reading, None
        if task and not task.cancel() and not task.cancelled():
            task.exception()

    def stop(self):
        self._discard_read()
        super().stop()

    async def _read(self, process):
        # 장치가 깨어날 때는 같은 읽기 작업을 기다리되 통화에는 20ms마다 무음을 보내요.
        if self.stopped.is_set() or self.readyState == "ended":
            await self.audio.stop("source")
            raise MediaStreamError
        if self.reading is None:
            self.reading = asyncio.create_task(process.stdout.readexactly(640))
            self.read_until = time.monotonic() + 5
        task = self.reading
        finished, _ = await asyncio.wait([task], timeout=max(0, self.next_frame - time.monotonic()))
        if not finished:
            if time.monotonic() >= self.read_until:
                raise TimeoutError
            return None
        self.reading = None
        if task.cancelled():
            raise MediaStreamError
        return task.result()

    async def recv(self):
        if self.stopped.is_set() or self.readyState == "ended":
            raise MediaStreamError
        if self.next_frame is None:
            self.next_frame = time.monotonic() + 0.02
        pcm = None
        if not self.mock:
            try:
                process = await self.audio.open("source")
                pcm = await self._read(process)
            except (OSError, asyncio.IncompleteReadError, ServiceError):
                self._discard_read()
                if self.stopped.is_set():
                    raise MediaStreamError from None
                self.mock = not await self.audio.recover("source", self.notice)
        await asyncio.sleep(max(0, self.next_frame - time.monotonic()))
        self.next_frame = max(self.next_frame + 0.02, time.monotonic())
        if self.stopped.is_set() or self.readyState == "ended":
            raise MediaStreamError
        if pcm is not None:
            if "source" in self.audio.failed or self.audio.changed("source"):
                self.mock = True
                await self.audio.fail("source", self.notice)
                pcm = None
            else:
                self.audio.transferred("source", pcm)
                self.log.feed("user", pcm)
        frame = AudioFrame(format="s16", layout="mono", samples=320)
        frame.planes[0].update(pcm if pcm is not None else bytes(640))
        frame.sample_rate = 16000
        frame.time_base = Fraction(1, 16000)
        frame.pts = self.pts
        self.pts += 320
        return frame


async def listen(track, log, notice):
    audio = getattr(log, "audio", None) or CallAudio(log.services)
    previous = None
    silent = log.services.mock
    try:
        while True:
            frame = await track.recv()
            # 마이크나 코덱이 바뀌면 PyAV는 이전 형식의 변환기를 그대로 쓸 수 없어요.
            signature = frame.format.name, frame.layout.name, frame.sample_rate
            if signature != previous:
                sampler = AudioResampler(format="s16", layout="mono", rate=16000)
                previous = signature
            for part in sampler.resample(frame):
                pcm = part.to_ndarray().tobytes()
                log.feed("assistant", pcm)
                if not silent:
                    try:
                        process = await audio.open("sink")
                        process.stdin.write(pcm)
                        await asyncio.wait_for(process.stdin.drain(), 5)
                        audio.transferred("sink", pcm)
                    except (OSError, ServiceError):
                        silent = not await audio.recover("sink", notice)
    except MediaStreamError:
        pass
    except (ValueError, OSError, RuntimeError):
        await audio.fail("sink", notice)
    finally:
        await audio.stop("sink")


class Remote:
    def __init__(self, camera, services, notice, note, finish):
        self.camera = camera
        self.services = services
        self.helper_name = helper_name(services.env)
        self.notice = notice
        self.note = note
        self.finish = finish
        self.events = []
        self.stopped = threading.Event()
        self.interrupt = None
        self.connected = False
        self.guide = None
        self.device = DeviceControl() if camera is None else None
        self.guide_revision = None
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def request(self, action, **fields):
        base = self.services.env.get("TELE_SITE", "").rstrip("/")
        key = self.services.env.get("TELE_DEVICE_TOKEN", "")
        if not base.startswith("https://") or not key:
            raise ServiceError(f"{self.helper_name}의 연결 설정이 필요해요.")
        result = requests.post(
            base + "/api/link",
            json={"action": action, **fields},
            headers={"Authorization": "Bearer " + key},
            timeout=(4, 8),
            allow_redirects=False,
        )
        if action == "claim" and result.status_code in (502, 503, 504):
            raise requests.ConnectionError("Rendezvous temporarily unavailable")
        if result.status_code != 200:
            raise ServiceError("연결을 확인할 수 없어요. 잠시 뒤 다시 시도해 주세요.")
        return result.json()

    def receive(self, channel, raw):
        command = parse_command(raw)
        if not command or self.stopped.is_set():
            return
        kind = command["type"]
        if kind.startswith("device-"):
            if self.device and channel is self.guide:
                self.device.receive(command)
        elif kind == "note":
            self.note(command["text"])
            self.record(time.time(), "assistant", "메모 · " + command["text"])
            channel.send("note-ok")
        elif self.camera is not None:
            revision = command.pop("revision", self.guide_revision)
            if revision is not None and revision == self.guide_revision:
                self.camera.apply_mark(None if kind == "clear" else command, revision)

    def send_grid(self, last_grid):
        view = self.camera.view
        missing = {"type": "grid", "missing": True}
        if view is None:
            grid = missing
            self.guide_revision = None
        else:
            if self.guide_revision is not None and self.guide_revision != view.revision:
                # 이전 헬퍼도 확대 상태가 바뀌면 지난 표시를 지워요.
                self.guide.send(json.dumps(missing))
            self.guide_revision = view.revision
            grid = {**view.geometry(), "revision": view.revision, "fullFrame": view.full_frame}
        if grid != last_grid:
            self.guide.send(json.dumps(grid))
        return grid

    def record(self, timestamp, role, text):
        self.events.append((timestamp, {"role": role, "content": text}))

    async def call(self, offer):
        await CallAudio.wait_for_devices(self.services, self.stopped)
        if self.stopped.is_set():
            return
        pc = RTCPeerConnection(
            RTCConfiguration(iceServers=[RTCIceServer("stun:stun.l.google.com:19302")])
        )
        log = Transcripts(self.services, self.record)
        mic = Microphone(log, self.notice, self.stopped)
        connected_at = None
        tasks = []
        loop = asyncio.get_running_loop()
        current = asyncio.current_task()
        self.interrupt = lambda: loop.call_soon_threadsafe(current.cancel)

        @pc.on("connectionstatechange")
        def connection_changed():
            if self.device and pc.connectionState != "connected":
                self.device.connected(False)

        @pc.on("datachannel")
        def on_channel(channel):
            nonlocal connected_at
            if channel.label != "guide" or self.guide is not None:
                channel.close()
                return
            self.connected = True
            connected_at = time.monotonic()
            self.guide = channel
            self.notice(log.audio.warning() or f"{with_particle(self.helper_name, '과/와')} 연결됐어요.")
            channel.on("message", lambda raw: self.receive(channel, raw))

            @channel.on("close")
            def closed():
                if self.device:
                    self.device.connected(False)
                self.stopped.set()

        @pc.on("track")
        def on_track(track):
            if track.kind == "audio":
                tasks.append(asyncio.create_task(listen(track, log, self.notice)))

        try:
            await pc.setRemoteDescription(
                RTCSessionDescription(sdp=offer["sdp"], type="offer")
            )
            if self.camera is not None:
                pc.addTrack(Screen(self.camera))
            pc.addTrack(mic)
            await pc.setLocalDescription(await pc.createAnswer())
            if self.stopped.is_set():
                return
            await asyncio.to_thread(
                self.request, "answer", id=offer["id"], sdp=pc.localDescription.sdp
            )
            start = time.monotonic()
            last_grid, last_audio, next_grid = None, None, start
            while not self.stopped.is_set():
                if pc.connectionState in ("failed", "closed") or (
                    not self.connected and time.monotonic() - start > 22
                ):
                    break
                await log.audio.check(self.notice)
                if self.device and self.guide and self.guide.readyState == "open":
                    self.device.connected(pc.connectionState == "connected")
                    await self.device.transmit(self.guide)
                if self.guide and self.guide.readyState == "open" and time.monotonic() >= next_grid:
                    next_grid = time.monotonic() + 0.45
                    if self.camera is not None:
                        last_grid = self.send_grid(last_grid)
                    status = log.audio.status(connected_at)
                    if status != last_audio:
                        self.guide.send(json.dumps(status))
                        last_audio = status
                await asyncio.sleep(0.1)
            self.notice(
                "연결이 끝났어요. 홈으로 돌아가 주세요."
                if self.connected
                else "직접 연결하지 못했어요. 인터넷을 확인해 주세요."
            )
        except asyncio.CancelledError:
            pass
        finally:
            self.interrupt = None
            if self.device:
                self.device.connected(False)
            self.stopped.set()
            mic.stop()
            for task in tasks:
                task.cancel()
            await log.audio.stop("source")
            await asyncio.gather(*tasks, return_exceptions=True)
            await pc.close()
            if self.camera is not None:
                self.camera.close()
            await log.finish()

    def wait_offer(self):
        waiting = f"{with_particle(self.helper_name, '이/가')} 연결할 때까지 기다려 주세요."
        self.notice(waiting)
        deadline = time.monotonic() + 300
        retry = 0
        while not self.stopped.is_set() and time.monotonic() < deadline:
            try:
                result = self.request("claim")
            except requests.exceptions.SSLError:
                raise
            except (requests.ConnectionError, requests.Timeout):
                # 와이파이가 바뀌어도 처음 동의한 5분 안에서만 새 요청을 기다려요.
                if not retry:
                    self.notice("인터넷 연결을 기다리고 있어요. 그만하려면 홈을 눌러 주세요.")
                retry = min(8, 2 * (retry or 1))
            else:
                if self.stopped.is_set() or time.monotonic() >= deadline:
                    break
                if result.get("sdp"):
                    return result
                if retry:
                    self.notice(waiting)
                    retry = 0
            self.stopped.wait(min(retry or 2, max(0, deadline - time.monotonic())))
        if not self.stopped.is_set():
            self.notice("기다리는 시간이 지났어요. 다시 시작해 주세요.")

    def run(self):
        try:
            offer = self.wait_offer()
            if offer and not self.stopped.is_set():
                self.notice(f"{with_particle(self.helper_name, '과/와')} 연결하고 있어요.")
                asyncio.run(self.call(offer))
        except ServiceError as error:
            self.notice(str(error))
        except Exception:  # noqa: BLE001 - 통화 경계에서 오류에 담긴 연결 정보를 감춰요.
            self.notice("연결이 끊겼어요. 홈에서 다시 시작해 주세요.")
        finally:
            if self.camera is not None:
                self.camera.close()
            self.finish(
                [message for _, message in sorted(self.events, key=lambda e: e[0])],
                self.connected,
            )

    def close(self):
        if self.device:
            self.device.connected(False)
        self.stopped.set()
        interrupt = self.interrupt
        if interrupt:
            try:
                interrupt()
            except RuntimeError:
                pass
