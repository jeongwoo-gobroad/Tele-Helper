"""Exercise both call directions without an audio device or network connection."""

import asyncio
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call, patch

from aiortc.mediastreams import MediaStreamError
from av import AudioFrame
from tele.remote import Microphone, Transcripts, listen
from tele.services.usb_audio import Headset, audio_command

PCM = b"\x01\x00" * 320


def incoming():
    frame = AudioFrame(format="s16", layout="mono", samples=320)
    frame.sample_rate = 16000
    frame.planes[0].update(PCM)
    return SimpleNamespace(recv=AsyncMock(side_effect=[frame, MediaStreamError()]))


class RemoteAudioTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.notice = Mock()
        self.monitor = SimpleNamespace(current=Headset(40, 41))
        self.services = SimpleNamespace(mock=False, usb_audio=self.monitor)
        self.spawn = self.enterContext(patch("tele.remote.asyncio.create_subprocess_exec"))
        self.recorder = Mock(returncode=None, wait=AsyncMock())
        self.recorder.stdout.readexactly = AsyncMock(return_value=PCM)
        self.player = Mock(returncode=None, wait=AsyncMock())
        self.player.stdin.drain = AsyncMock()
        self.spawn.side_effect = lambda exe, *a, **kw: (
            self.recorder if exe in ("pw-record", "arecord") else self.player
        )
        self.command = self.enterContext(patch("tele.remote.audio_command", wraps=audio_command))

    def begin(self):
        self.log = Transcripts(self.services, Mock())
        self.mic = Microphone(self.log, self.notice, threading.Event())
        self.addAsyncCleanup(self.log.audio.stop, "source")

    async def test_duplex_uses_call_targets_and_not_the_camera_mode(self):
        self.services.env = {"TELE_MOCK_CAMERA": "1"}
        self.begin()
        samples = await self.mic.recv()
        self.assertEqual(samples.to_ndarray().tobytes(), PCM)
        await listen(incoming(), self.log, self.notice)
        self.assertEqual(self.command.call_args_list, [call("arecord", 16000, 40), call("aplay", 16000, 41)])
        self.assertEqual([c.args[0] for c in self.spawn.await_args_list], ["pw-record", "pw-play"])
        self.assertEqual([c.args[c.args.index("--target") + 1] for c in self.spawn.await_args_list], ["40", "41"])
        self.player.stdin.write.assert_called_once_with(PCM)
        self.player.terminate.assert_called_once()
        self.assertEqual(self.log.buffers, {"user": PCM, "assistant": PCM})
        self.notice.assert_not_called()

    async def test_mock_never_opens_usb_or_system_audio(self):
        self.services.mock = True
        self.services.usb_audio = object()
        self.begin()
        self.assertFalse((await self.mic.recv()).to_ndarray().any())
        await listen(incoming(), self.log, self.notice)
        self.spawn.assert_not_awaited()
        self.command.assert_not_called()
        self.notice.assert_not_called()
        self.assertFalse(any(self.log.buffers.values()))

    async def test_legacy_mode_still_uses_alsa(self):
        del self.services.usb_audio
        self.begin()
        await self.mic.recv()
        await listen(incoming(), self.log, self.notice)
        self.assertEqual([c.args[0] for c in self.spawn.await_args_list], ["arecord", "aplay"])
        self.command.assert_not_called()

    async def test_missing_input_stays_silent_until_new_call(self):
        self.monitor.current = Headset(None, 41)
        self.begin()
        self.monitor.current = Headset(42, 41)
        self.assertFalse((await self.mic.recv()).to_ndarray().any())
        self.assertIn("마이크", self.notice.call_args.args[0])
        await listen(incoming(), self.log, self.notice)
        self.command.assert_called_once_with("aplay", 16000, 41)
        self.begin()
        self.assertTrue((await self.mic.recv()).to_ndarray().any())
        self.command.assert_called_with("arecord", 16000, 42)

    async def test_missing_output_does_not_disable_input(self):
        self.monitor.current = Headset(40, None)
        self.begin()
        await listen(incoming(), self.log, self.notice)
        self.assertIn("이어폰", self.notice.call_args.args[0])
        self.assertTrue((await self.mic.recv()).to_ndarray().any())
        self.command.assert_called_once_with("arecord", 16000, 40)
        self.spawn.assert_awaited_once()

    async def test_switch_during_read_discards_input_and_never_resumes(self):
        self.begin()

        async def switch(size):
            self.monitor.current = Headset(55, 41)
            return PCM

        self.recorder.stdout.readexactly.side_effect = switch
        self.assertFalse((await self.mic.recv()).to_ndarray().any())
        self.recorder.terminate.assert_called_once()
        self.monitor.current = Headset(40, 41)
        self.assertFalse((await self.mic.recv()).to_ndarray().any())
        self.assertFalse(self.log.buffers["user"])
        self.spawn.assert_awaited_once()
        self.assertIn("통화를 다시", self.notice.call_args.args[0])

    async def test_unplug_when_playback_is_idle_stops_only_output(self):
        self.begin()
        await self.mic.recv()
        await self.log.audio.open("sink")
        self.monitor.current = Headset(40, None)
        await self.log.audio.check(self.notice)
        self.player.terminate.assert_called_once()
        self.monitor.current = Headset(40, 41)
        await listen(incoming(), self.log, self.notice)
        self.player.stdin.write.assert_not_called()
        self.assertTrue((await self.mic.recv()).to_ndarray().any())
        self.recorder.terminate.assert_not_called()
        self.notice.assert_called_once()

    async def test_read_failure_releases_capture_without_retrying(self):
        self.begin()
        self.recorder.stdout.readexactly.side_effect = asyncio.IncompleteReadError(b"", 640)
        for _ in range(2):
            self.assertFalse((await self.mic.recv()).to_ndarray().any())
        self.recorder.terminate.assert_called_once()
        self.spawn.assert_awaited_once()
        self.notice.assert_called_once()
