"""Exercise the USB speech path without audio hardware or network requests."""

import io
import threading
import unittest
import wave
from unittest.mock import patch

from tele.services import ServiceError, Services
from tele.services.usb_audio import Headset


class UsbVoiceTests(unittest.TestCase):
    def setUp(self):
        process = patch("tele.services.voice.subprocess.Popen")
        self.launch = process.start()
        self.addCleanup(process.stop)
        self.process = self.launch.return_value
        self.process.poll.return_value = None
        self.process.wait.return_value = self.process.returncode = 0
        self.options = {"TELE_AUDIO_DEVICE": "usb", "TELE_MOCK_AUDIO": "0"}
        self.voice = Services(self.options)
        self.voice.usb_audio.current = Headset(source=101, sink=102)
        self.addCleanup(self.voice.cancel_recording)

    def assert_route(self, program, serial, rate):
        self.launch.assert_called_once()
        argv = self.launch.call_args.args[0]
        self.assertIn(program, argv)
        self.assertEqual(argv[argv.index("--target") + 1], str(serial))
        self.assertEqual(argv[argv.index("--rate") + 1], str(rate))

    def capture(self):
        self.voice.start_recording()
        stream = self.launch.call_args.kwargs["stdout"]
        stream.write(b"\x10\x00" * 8000)
        return stream

    def test_records_from_selected_microphone(self):
        stream = self.capture()
        self.assert_route("pw-record", 101, 16000)
        with wave.open(io.BytesIO(self.voice.stop_recording())) as recorded:
            self.assertEqual(recorded.getframerate(), 16000)
            self.assertEqual(recorded.getnframes(), 8000)
        self.assertTrue(stream.closed)

    def test_plays_to_selected_earphones(self):
        pcm = b"\x10\x00" * 2400
        self.voice._play(pcm, 100, threading.Event())
        self.assert_route("pw-play", 102, 24000)
        self.assertEqual(self.process.communicate.call_args.args[0], pcm)

    def test_missing_microphone_rejects_recording(self):
        self.voice.usb_audio.current = Headset(sink=102)
        with self.assertRaises(ServiceError):
            self.voice.start_recording()
        self.launch.assert_not_called()
        self.assertFalse(self.voice.audio_active)

    @patch("tele.services.voice._connect")
    def test_missing_output_stops_before_synthesis(self, connect):
        self.voice.usb_audio.current = Headset(source=101)
        self.options["OPENAI_API_KEY"] = "offline-test"
        with patch.object(self.voice, "_speak_local") as local:
            for engine in ("local", "openai"):
                with self.subTest(engine=engine), self.assertRaises(ServiceError):
                    self.voice.speak("시험", tts_engine=engine)
            local.assert_not_called()
        connect.assert_not_called()
        self.launch.assert_not_called()
        self.assertFalse(self.voice.audio_active)

    def test_replaced_microphone_discards_partial_recording(self):
        stream = self.capture()
        self.voice.usb_audio.current = Headset(source=103, sink=102)
        with self.assertRaises(ServiceError):
            self.voice.stop_recording()
        self.assertTrue(stream.closed)
        self.assertFalse(self.voice.audio_active)

    def test_normal_pipewire_interrupt_is_drained_off_the_ui_thread(self):
        self.capture()
        self.process.returncode = 1
        self.process.communicate.return_value = (None, b"")
        collect = self.voice.end_capture()
        self.process.send_signal.assert_called_once()
        self.process.communicate.assert_not_called()
        self.assertFalse(self.voice.audio_active)
        self.assertTrue(collect().startswith(b"RIFF"))

    def test_disconnect_during_interrupt_rejects_partial_audio(self):
        self.capture()
        self.process.returncode = 1
        self.process.communicate.return_value = (None, b"defined target not found")
        with self.assertRaises(ServiceError):
            self.voice.stop_recording()

    def test_failed_recorder_discards_partial_recording(self):
        stream = self.capture()
        self.process.poll.return_value = self.process.returncode = 1
        with self.assertRaises(ServiceError):
            self.voice.stop_recording()
        self.assertTrue(stream.closed)
        self.assertFalse(self.voice.audio_active)

    def test_offline_and_mock_modes_skip_usb(self):
        for flag in ("TELE_OFFLINE", "TELE_MOCK_AUDIO"):
            with self.subTest(flag=flag):
                voice = Services({**self.options, flag: "1"})
                self.assertIsNone(voice.usb_audio)
                voice.start_recording()
                self.assertEqual(voice.transcribe(voice.stop_recording(), "en"), "Hello.")
                voice.speak("시험")
                self.assertTrue(voice.last_pcm)
                self.assertEqual(voice.last_spoken, "시험")
        self.launch.assert_not_called()
