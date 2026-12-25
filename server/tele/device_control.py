"""One revocable app view per family call, shared by Qt and the RTC worker."""

import asyncio
import base64
import json
import time
from threading import Lock


def encode_frame(image):
    from PyQt6.QtCore import QBuffer, QIODevice, Qt

    # 작은 화면 한 장씩 보내서 통화 채널의 메모와 포인터가 밀리지 않게 해요.
    for width, quality in ((480, 76), (400, 59), (320, 45)):
        scaled = image.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)
        target = QBuffer()
        target.open(QIODevice.OpenModeFlag.WriteOnly)
        if scaled.save(target, "JPEG", quality) and target.size() < 45000:
            return base64.b64encode(target.data()).decode("ascii")
    return ""


class DeviceControl:
    def __init__(self):
        self.lock = Lock()
        self.state = "offline"
        self.version = 0
        self.picture = self.tap = None
        self.until = self.next_request = 0
        self.sent = None

    def _change(self, state):
        self.version += 1
        self.state = state
        self.picture = self.tap = None
        self.until = time.monotonic() + (30 if state == "pending" else 180)

    def connected(self, ready):
        with self.lock:
            if not ready and self.state != "offline":
                self._change("offline")
            elif ready and self.state == "offline":
                self._change("idle")

    def receive(self, cmd):
        with self.lock:
            now = time.monotonic()
            if cmd["type"] == "device-request" and self.state == "idle" and now >= self.next_request:
                self._change("pending")
                self.next_request = now + 6
            elif cmd["type"] == "device-stop" and self.state in ("active", "pending"):
                self._change("idle")
            elif (cmd["type"] in ("device-tap", "device-scroll") and self.state == "active" and now < self.until
                  and self.tap is None and cmd["version"] == self.version and self.sent == self.version):
                self.tap = (("scroll", cmd["direction"], now) if cmd["type"] == "device-scroll"
                            else (cmd["x"], cmd["y"], now))

    def allow(self):
        with self.lock:
            if self.state == "pending" and time.monotonic() < self.until:
                self._change("active")
                return True
            return False

    def stop(self):
        with self.lock:
            if self.state != "offline":
                self._change("idle")

    def poll(self):
        with self.lock:
            if self.state in ("pending", "active") and time.monotonic() >= self.until:
                self._change("idle")
            tap, self.tap = self.tap, None
            if tap and time.monotonic() - tap[2] < 1:
                self.until = time.monotonic() + 180
                self.version += 1
                return self.state, tap[:2]
            return self.state, None

    def capture(self, image, changed):
        with self.lock:
            if self.state == "active":
                if changed:
                    self.version += 1
                    self.tap = None
                self.picture = image

    async def transmit(self, channel):
        if channel.bufferedAmount > 12000:
            return
        with self.lock:
            state, version = self.state, self.version
            picture, self.picture = self.picture, None
            if picture is None and (state == "active" or self.sent == version):
                return
        packet = dict(type="device", state=state, version=version)
        if picture is not None:
            packet["image"] = await asyncio.to_thread(encode_frame, picture)
            if not packet["image"]:
                self.stop()
                return
        with self.lock:
            if self.version == version and channel.readyState == "open":
                channel.send(json.dumps(packet, separators=(",", ":")))
                self.sent = version
