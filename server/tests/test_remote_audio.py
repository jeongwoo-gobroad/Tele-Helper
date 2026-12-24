"""Exercise both call directions without an audio device or network connection."""

import asyncio
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call, patch

from aiortc.mediastreams import MediaStreamError
from av import AudioFrame
from tele.remote import CallAudio, Microphone, Transcripts, listen
from tele.services.usb_audio import Headset, UsbAudio, audio_command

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
        self.assertIn("서로 소리가 들리지 않아요", self.log.audio.warning())
        self.assertFalse((await self.mic.recv()).to_ndarray().any())
        await listen(incoming(), self.log, self.notice)
        self.spawn.assert_not_awaited()
        self.command.assert_not_called()
        self.notice.assert_not_called()
        self.assertFalse(any(self.log.buffers.values()))

    async def test_wait_for_first_usb_scan_before_pinning_routes(self):
        self.monitor = self.services.usb_audio = UsbAudio()

        def ready():
            self.monitor.current = Headset(40, 41)
            self.monitor.discovering = False

        asyncio.get_running_loop().call_soon(ready)
        await CallAudio.wait_for_devices(self.services, threading.Event())
        self.begin()
        self.assertTrue((await self.mic.recv()).to_ndarray().any())
        await listen(incoming(), self.log, self.notice)
        self.assertEqual(self.command.call_args_list, [call("arecord", 16000, 40), call("aplay", 16000, 41)])

    async def test_one_failed_probe_keeps_only_current_streams(self):
        self.monitor = self.services.usb_audio = UsbAudio()
        self.monitor.current = Headset(40, 41)
        self.begin()
        await self.mic.recv()
        await self.log.audio.open("sink")
        with patch("tele.services.usb_audio.subprocess.check_output", side_effect=OSError):
            self.monitor.refresh({})
        self.assertEqual(self.monitor.current, Headset())
        await self.log.audio.check(self.notice)
        self.assertFalse(self.log.audio.failed)
        self.assertTrue((await self.mic.recv()).to_ndarray().any())
        self.assertIs(await self.log.audio.open("sink"), self.player)
        self.assertEqual(self.spawn.await_count, 2)
        self.assertTrue(CallAudio(self.services).changed("source"))
        self.monitor.current = Headset(40, 41)
        self.monitor.probe_failed_at = None
        await self.log.audio.check(self.notice)
        self.assertTrue((await self.mic.recv()).to_ndarray().any())
        self.notice.assert_not_called()
        await self.log.audio.stop("sink")

    async def test_prolonged_probe_failure_stops_both_routes(self):
        self.begin()
        await self.mic.recv()
        await self.log.audio.open("sink")
        self.monitor.current = Headset()
        self.monitor.probe_failed_at = time.monotonic() - 6
        await self.log.audio.check(self.notice)
        self.assertEqual(self.log.audio.failed, {"source", "sink"})
        self.player.terminate.assert_called_once()
        self.recorder.terminate.assert_called_once()
        self.monitor.current = Headset(40, 41)
        self.assertFalse((await self.mic.recv()).to_ndarray().any())
        self.assertEqual(self.spawn.await_count, 2)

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

    async def test_usb_microphone_recovers_once_without_changing_device(self):
        self.begin()
        after = Mock(returncode=None, wait=AsyncMock())
        after.stdout.readexactly = AsyncMock(side_effect=[PCM, asyncio.IncompleteReadError(b"", 640)])
        self.recorder.stdout.readexactly.side_effect = [PCM, asyncio.IncompleteReadError(b"", 640)]
        self.spawn.side_effect = [self.recorder, after]
        for present in (True, False, True, False, False):
            self.assertEqual(bool((await self.mic.recv()).to_ndarray().any()), present)
        self.assertEqual(self.command.call_args_list, [call("arecord", 16000, 40)] * 2)
        self.notice.assert_called_once()
        self.assertEqual(self.log.audio.failed, {"source"})
        self.recorder.terminate.assert_called_once()
        after.terminate.assert_called_once()

    async def test_output_pipe_recovers_on_the_same_sink_without_replaying(self):
        self.begin()
        replacement = Mock(returncode=None, wait=AsyncMock())
        replacement.stdin.drain = AsyncMock()
        self.player.stdin.drain.side_effect = [None, BrokenPipeError()]
        self.spawn.side_effect = [self.player, replacement]
        frame = await incoming().recv()
        track = SimpleNamespace(recv=AsyncMock(side_effect=[frame, frame, frame, MediaStreamError()]))
        await listen(track, self.log, self.notice)
        self.assertEqual(self.command.call_args_list, [call("aplay", 16000, 41)] * 2)
        self.assertEqual(self.player.stdin.write.call_count, 2)
        replacement.stdin.write.assert_called_once()
        self.assertEqual(self.log.buffers["assistant"], PCM * 3)
        self.notice.assert_not_called()

    async def test_change_in_audio_layout_keeps_playback_alive(self):
        self.begin()
        stereo = AudioFrame(format="s16", layout="stereo", samples=960)
        stereo.sample_rate = 48000
        stereo.planes[0].update(bytes(3840))
        mono = await incoming().recv()
        track = SimpleNamespace(recv=AsyncMock(side_effect=[stereo, mono, MediaStreamError()]))
        await listen(track, self.log, self.notice)
        self.assertEqual(self.player.stdin.write.call_count, 2)
        self.assertEqual(self.player.stdin.write.call_args.args, (PCM,))
        self.notice.assert_not_called()

    async def test_audio_report_requires_samples_and_expires_without_more_frames(self):
        self.begin()
        audio = self.log.audio
        start = time.monotonic()
        self.assertEqual(audio.status(start)["sink"], "waiting")
        self.assertEqual(audio.status(start - 6)["sink"], "missing")
        audio.transferred("source", PCM)
        audio.transferred("sink", b"\x00\x10\x00\xf0" * 160)
        self.assertEqual(audio.status(start), {"type": "audio", "source": "quiet", "sink": "active"})
        audio.last_frame["sink"] -= 4
        self.assertEqual(audio.status(start)["sink"], "missing")
        self.monitor.current = Headset(63, 41)
        self.assertEqual(audio.status(start)["source"], "unavailable")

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

    async def test_slow_start_keeps_one_recorder_and_sends_silence_until_ready(self):
        self.begin()
        ready = asyncio.Event()

        async def capture(count):
            await ready.wait()
            return PCM

        self.recorder.stdout.readexactly.side_effect = capture
        first = await asyncio.wait_for(self.mic.recv(), 1)
        self.assertFalse(first.to_ndarray().any())
        self.assertFalse(self.log.buffers["user"])
        self.assertGreater(self.mic.read_until - time.monotonic(), 2)
        self.mic.read_until -= 2.5
        second = await asyncio.wait_for(self.mic.recv(), 1)
        self.assertFalse(second.to_ndarray().any())
        ready.set()
        third = await self.mic.recv()
        self.assertEqual(third.to_ndarray().tobytes(), PCM)
        self.assertEqual([first.pts, second.pts, third.pts], [0, 320, 640])
        self.recorder.stdout.readexactly.assert_awaited_once_with(640)
        self.spawn.assert_awaited_once()
        self.notice.assert_not_called()

    async def test_stalled_recorder_is_released_without_reopening(self):
        self.begin()
        stalled = asyncio.Event()

        async def capture(count):
            await stalled.wait()

        self.recorder.stdout.readexactly.side_effect = capture
        await asyncio.wait_for(self.mic.recv(), 1)
        pending = self.mic.reading
        self.mic.read_until = time.monotonic() - 1
        for _ in range(2):
            self.assertFalse((await self.mic.recv()).to_ndarray().any())
        self.assertTrue(pending.cancelled())
        self.recorder.terminate.assert_called_once()
        self.spawn.assert_awaited_once()
        self.notice.assert_called_once()

    async def test_blocked_output_stops_playback_but_keeps_microphone(self):
        self.begin()
        self.player.stdin.drain.side_effect = TimeoutError
        await listen(incoming(), self.log, self.notice)
        self.player.terminate.assert_called_once()
        self.assertEqual(self.log.audio.failed, {"sink"})
        self.assertTrue((await self.mic.recv()).to_ndarray().any())

    async def test_hangup_while_opening_microphone_does_not_start_read(self):
        self.begin()

        async def close_while_opening(*args, **kwargs):
            self.mic.stopped.set()
            return self.recorder

        self.spawn.side_effect = close_while_opening
        with self.assertRaises(MediaStreamError):
            await self.mic.recv()
        self.recorder.stdout.readexactly.assert_not_awaited()
        self.recorder.terminate.assert_called_once()
