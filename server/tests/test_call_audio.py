import locale
import threading
import unittest
from types import SimpleNamespace

import numpy as np
from aiortc import RTCConfiguration, RTCPeerConnection
from av import AudioResampler

from tele.__main__ import prepare_audio_locale
from tele.remote import Microphone


@unittest.skipUnless(hasattr(locale, "LC_MESSAGES"), "Requires POSIX message locale")
class CallAudioTests(unittest.IsolatedAsyncioTestCase):
    async def test_opus_roundtrip_after_korean_qt_startup(self):
        old = locale.setlocale(locale.LC_MESSAGES)
        self.addCleanup(locale.setlocale, locale.LC_MESSAGES, old)
        try:
            locale.setlocale(locale.LC_MESSAGES, "ko_KR.UTF-8")
        except locale.Error:
            self.skipTest("Requires ko_KR.UTF-8")
        prepare_audio_locale()
        self.assertEqual(locale.setlocale(locale.LC_MESSAGES), "C")
        peers = [RTCPeerConnection(RTCConfiguration(iceServers=[])) for _ in range(2)]
        for peer in peers:
            self.addAsyncCleanup(peer.close)

        class Tone(Microphone):
            async def recv(self):
                frame = await super().recv()
                t = np.arange(frame.samples) + frame.pts
                sine = 6000 * np.sin(2 * np.pi * 440 * t / frame.sample_rate)
                frame.planes[0].update(sine.astype("<i2").tobytes())
                return frame

        from asyncio import wait_for

        tracks = []
        log = SimpleNamespace(services=SimpleNamespace(mock=True))
        for peer in peers:
            peer.on("track", tracks.append)
            peer.addTrack(Tone(log, None, threading.Event()))
        a, b = peers
        await a.setLocalDescription(await a.createOffer())
        await b.setRemoteDescription(a.localDescription)
        await b.setLocalDescription(await b.createAnswer())
        await a.setRemoteDescription(b.localDescription)
        self.assertEqual(len(tracks), 2)
        for track in tracks:
            sampler = AudioResampler(format="s16", layout="mono", rate=16000)
            samples = []
            for _ in range(5):
                frame = await wait_for(track.recv(), timeout=4)
                samples.extend(chunk.to_ndarray() for chunk in sampler.resample(frame))
            self.assertGreater(np.std(samples[-1]), 500)
