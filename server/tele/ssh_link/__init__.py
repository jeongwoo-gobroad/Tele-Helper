"""One ordered WebRTC stream for an existing OpenSSH connection."""

import asyncio
import re
from hashlib import sha256

import requests
from aiortc.exceptions import InvalidStateError

LABEL = "tele-ssh-v1"
MAX_BYTES = 512 * 1024


def proof(ticket, stamp, sdp):
    if not isinstance(ticket, str) or not re.fullmatch("[a-f0-9]{32}", ticket):
        raise ValueError("ticket")
    if not isinstance(sdp, str) or len(sdp) > 44000 or type(stamp) is not int:
        raise ValueError("offer")
    check_sdp(sdp)
    digest = sha256(sdp.encode()).hexdigest()
    return f"{LABEL}\n{ticket}\n{stamp}\n{digest}".encode("ascii")


def check_sdp(sdp):
    media = [line for line in sdp.splitlines() if line.startswith("m=")]
    if len(media) != 1 or not re.fullmatch(
        r"m=application \d{1,5} UDP/DTLS/SCTP webrtc-datachannel", media[0]
    ):
        raise ValueError("only a data channel is supported")


def request(site, token, action, **body):
    if not site.startswith("https://"):
        raise ValueError("HTTPS required")
    response = requests.post(
        site.rstrip("/") + "/api/link",
        headers={"Authorization": "Bearer " + token},
        json={"action": action, **body}, timeout=(4, 9), allow_redirects=False,
    )
    if response.status_code != 200:
        raise ConnectionError(f"{action} HTTP {response.status_code}")
    return response.json()


def stream_ready(peer):
    ready = asyncio.get_running_loop().create_future()

    @peer.on("connectionstatechange")
    def changed():
        # 주소가 바뀌어 ICE가 실패하면 채널 종료 알림이 늦어져도 이전 소켓을 놓아줘요.
        if peer.connectionState not in ("failed", "closed") or ready.cancelled():
            return
        if not ready.done():
            ready.set_result(None)
        elif (stream := ready.result()) is not None:
            stream.ended.set()

    return ready


class Stream:
    def __init__(self, channel):
        self.channel = channel
        self.incoming = asyncio.Queue(maxsize=512)
        self.buffered = 0
        self.ended = asyncio.Event()
        self.drain = asyncio.Event()
        channel.bufferedAmountLowThreshold = MAX_BYTES // 2
        channel.on("message", self.receive)
        channel.on("bufferedamountlow", self.drain.set)
        channel.on("close", self.ended.set)

    def receive(self, data):
        if (not isinstance(data, bytes) or not 0 < len(data) <= 16384
                or self.incoming.full() or self.buffered + len(data) > 4 * MAX_BYTES):
            self.ended.set()
            return
        self.buffered += len(data)
        self.incoming.put_nowait(data)

    async def write_tcp(self, writer):
        while True:
            data = await self.incoming.get()
            self.buffered -= len(data)
            writer.write(data)
            await writer.drain()

    async def read_tcp(self, reader):
        while data := await reader.read(16384):
            # SCP로 큰 파일을 보내도 메모리에 계속 쌓이지 않게 기다려요.
            if self.channel.bufferedAmount > MAX_BYTES:
                self.drain.clear()
                await asyncio.wait_for(self.drain.wait(), 30)
            if self.channel.readyState != "open":
                return
            self.channel.send(data)

    async def run(self, reader, writer):
        tasks = [asyncio.create_task(task) for task in (
            self.write_tcp(writer), self.read_tcp(reader), self.ended.wait()
        )]
        try:
            done, _ = await asyncio.wait(tasks, timeout=3600, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                try:
                    task.result()
                except (BrokenPipeError, ConnectionResetError):
                    # Windows OpenSSH는 정상 종료 때도 로컬 소켓을 바로 닫을 수 있어요.
                    pass
                except InvalidStateError:
                    if self.channel.readyState not in ("closing", "closed"):
                        raise
        finally:
            for task in tasks:
                task.cancel()
            writer.close()
            await asyncio.gather(*tasks, return_exceptions=True)
            self.channel.close()
