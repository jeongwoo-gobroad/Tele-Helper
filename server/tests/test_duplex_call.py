"""Exercise the call's real audio codecs with isolated loopback and in-memory PCM."""

import asyncio
import locale
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import numpy as np
from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription
from tele.remote import Microphone, Remote
from tele.services.usb_audio import Headset


def signal(seed):
    samples = np.random.default_rng(seed).integers(-2500, 2500, 80, dtype="<i2")
    return np.repeat(samples, 4).tobytes()


class HelperTrack(Microphone):
    async def recv(self):
        frame = await super().recv()
        frame.planes[0].update(signal(2))
        return frame


class DuplexCallTests(unittest.IsolatedAsyncioTestCase):
    async def test_late_helper_microphone_and_pinned_device_audio(self):
        # 창을 연 후 언어 설정이 다시 바뀌어도 통화 자체가 복구해야 해요.
        if hasattr(locale, "LC_MESSAGES"):
            self.addCleanup(locale.setlocale, locale.LC_MESSAGES, locale.setlocale(locale.LC_MESSAGES))
            try:
                locale.setlocale(locale.LC_MESSAGES, "ko_KR.UTF-8")
            except locale.Error:
                pass

        def peer():
            return RTCPeerConnection(RTCConfiguration(iceServers=[]))

        self.enterContext(patch("aioice.ice.get_host_addresses", return_value=["127.0.0.1"]))
        self.enterContext(patch("tele.remote.RTCPeerConnection", side_effect=lambda _: peer()))
        helper = peer()
        self.addAsyncCleanup(helper.close)
        tracks = []
        helper.on("track", tracks.append)
        helper.addTransceiver("video", direction="recvonly")
        voice = helper.addTransceiver("audio", direction="sendrecv")
        helper.createDataChannel("guide")
        await helper.setLocalDescription(await helper.createOffer())

        usb = SimpleNamespace(current=Headset(101, 102))
        services = SimpleNamespace(env={}, mock=False, usb_audio=usb, transcribe=Mock(return_value=""))
        camera = SimpleNamespace(closed=threading.Event(), latest=None, view=None, close=Mock())
        with patch("tele.remote.threading.Thread.start"):
            remote = Remote(camera, services, Mock(), Mock(), Mock())
        loop = asyncio.get_running_loop()
        answer = loop.create_future()
        remote.request = lambda action, **fields: loop.call_soon_threadsafe(answer.set_result, fields["sdp"])
        recorder = Mock(returncode=None, wait=AsyncMock())
        player = Mock(returncode=None, wait=AsyncMock())
        player.stdin.drain = AsyncMock()
        heard = asyncio.Event()

        async def capture(count):
            self.assertEqual(count, 640)
            await asyncio.sleep(0.02)
            return signal(1)

        def playback(pcm):
            if np.std(np.frombuffer(pcm, dtype="<i2")) > 100:
                heard.set()

        recorder.stdout.readexactly = capture
        player.stdin.write.side_effect = playback
        spawn = self.enterContext(patch("tele.remote.asyncio.create_subprocess_exec"))
        spawn.side_effect = lambda exe, *args, **kwargs: {"pw-record": recorder, "pw-play": player}[exe]
        job = asyncio.create_task(remote.call({"id": "test", "sdp": helper.localDescription.sdp}))
        try:
            response = await asyncio.wait_for(answer, 5)
            await helper.setRemoteDescription(RTCSessionDescription(sdp=response, type="answer"))
            self.assertEqual(voice.currentDirection, "sendrecv")
            receiver = next(track for track in tracks if track.kind == "audio")
            received = [await asyncio.wait_for(receiver.recv(), 5) for _ in range(4)]
            self.assertGreater(max(np.std(frame.to_ndarray()) for frame in received), 100)
            player.stdin.write.assert_not_called()
            # 헬퍼가 통화 도중에 마이크 사용을 허용해도 기존 연결에서 소리가 와야 해요.
            fake = SimpleNamespace(services=SimpleNamespace(mock=True))
            voice.sender.replaceTrack(HelperTrack(fake, None, threading.Event()))
            await asyncio.wait_for(heard.wait(), 5)
            self.assertCountEqual(
                [(c.args[0], c.args[c.args.index("--target") + 1]) for c in spawn.await_args_list],
                [("pw-record", "101"), ("pw-play", "102")],
            )
        finally:
            remote.stopped.set()
            await asyncio.wait_for(job, 5)
        recorder.terminate.assert_called_once()
        player.terminate.assert_called_once()
