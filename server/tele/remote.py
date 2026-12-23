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
    if kind == "note":
        if isinstance(cmd.get("text"), str) and cmd["text"].strip():
            return {"type": kind, "text": cmd["text"].strip()[:140]}
    elif kind == "clear":
        return {"type": kind}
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
        return {"type": kind, **{k: cmd[k] for k in keys}}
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
        self.monitor = None if services.mock else getattr(services, "usb_audio", None)
        # 통화 도중 새로 꽂은 마이크로는 녹음을 시작하지 않아요.
        self.initial = self.monitor.current if self.monitor is not None else None
        self.failed = set()
        self.processes = {}

    def changed(self, side):
        if self.monitor is None:
            return False
        target = getattr(self.initial, side)
        return type(target) is not int or target <= 0 or getattr(self.monitor.current, side) != target

    def warning(self):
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
        self.start = None

    async def recv(self):
        if self.stopped.is_set():
            raise MediaStreamError
        if self.start is None:
            self.start = time.monotonic()
        if not self.mock:
            try:
                process = await self.audio.open("source")
                pcm = await asyncio.wait_for(process.stdout.readexactly(640), 2)
                if self.stopped.is_set():
                    raise MediaStreamError
                if "source" in self.audio.failed or self.audio.changed("source"):
                    raise OSError
                self.log.feed("user", pcm)
            except (OSError, asyncio.IncompleteReadError, ServiceError):
                if self.stopped.is_set():
                    raise MediaStreamError from None
                self.mock = True
                await self.audio.fail("source", self.notice)
        if self.mock:
            await asyncio.sleep(
                max(0.001, self.start + self.pts / 16000 - time.monotonic())
            )
            pcm = bytes(640)
        frame = AudioFrame(format="s16", layout="mono", samples=320)
        frame.planes[0].update(pcm)
        frame.sample_rate = 16000
        frame.time_base = Fraction(1, 16000)
        frame.pts = self.pts
        self.pts += 320
        return frame


async def listen(track, log, notice):
    audio = getattr(log, "audio", None) or CallAudio(log.services)
    sampler = AudioResampler(format="s16", layout="mono", rate=16000)
    silent = log.services.mock
    try:
        while True:
            frame = await track.recv()
            for part in sampler.resample(frame):
                pcm = part.to_ndarray().tobytes()
                log.feed("assistant", pcm)
                if not silent:
                    try:
                        process = await audio.open("sink")
                        process.stdin.write(pcm)
                        await process.stdin.drain()
                    except (OSError, ServiceError):
                        silent = True
                        await audio.fail("sink", notice)
    except MediaStreamError:
        pass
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
        if kind == "note":
            self.note(command["text"])
            self.record(time.time(), "assistant", "메모 · " + command["text"])
            channel.send("note-ok")
        else:
            self.camera.mark = None if kind == "clear" else command

    def record(self, timestamp, role, text):
        self.events.append((timestamp, {"role": role, "content": text}))

    async def call(self, offer):
        pc = RTCPeerConnection(
            RTCConfiguration(iceServers=[RTCIceServer("stun:stun.l.google.com:19302")])
        )
        log = Transcripts(self.services, self.record)
        mic = Microphone(log, self.notice, self.stopped)
        tasks = []
        loop = asyncio.get_running_loop()
        current = asyncio.current_task()
        self.interrupt = lambda: loop.call_soon_threadsafe(current.cancel)

        @pc.on("datachannel")
        def on_channel(channel):
            if channel.label != "guide":
                channel.close()
                return
            self.connected = True
            self.guide = channel
            self.notice(log.audio.warning() or f"{with_particle(self.helper_name, '과/와')} 연결됐어요.")
            channel.on("message", lambda raw: self.receive(channel, raw))
            channel.on("close", self.stopped.set)

        @pc.on("track")
        def on_track(track):
            if track.kind == "audio":
                tasks.append(asyncio.create_task(listen(track, log, self.notice)))

        try:
            await pc.setRemoteDescription(
                RTCSessionDescription(sdp=offer["sdp"], type="offer")
            )
            pc.addTrack(Screen(self.camera))
            pc.addTrack(mic)
            await pc.setLocalDescription(await pc.createAnswer())
            if self.stopped.is_set():
                return
            await asyncio.to_thread(
                self.request, "answer", id=offer["id"], sdp=pc.localDescription.sdp
            )
            start = time.monotonic()
            last_grid, next_grid = None, start
            while not self.stopped.is_set():
                if pc.connectionState in ("failed", "closed") or (
                    not self.connected and time.monotonic() - start > 22
                ):
                    break
                await log.audio.check(self.notice)
                if self.guide and self.guide.readyState == "open" and time.monotonic() >= next_grid:
                    next_grid = time.monotonic() + 0.45
                    view = self.camera.view
                    grid = view.geometry() if view is not None else {"type": "grid", "missing": True}
                    if grid != last_grid:
                        self.guide.send(json.dumps(grid))
                        last_grid = grid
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
            self.stopped.set()
            for task in tasks:
                task.cancel()
            await log.audio.stop("source")
            await asyncio.gather(*tasks, return_exceptions=True)
            await pc.close()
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
            self.camera.close()
            self.finish(
                [message for _, message in sorted(self.events, key=lambda e: e[0])],
                self.connected,
            )

    def close(self):
        self.stopped.set()
        interrupt = self.interrupt
        if interrupt:
            try:
                interrupt()
            except RuntimeError:
                pass
