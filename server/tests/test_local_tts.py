import hashlib
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import fetch_tts
import numpy as np
from tele.services import ServiceError
from tele.services.local_tts import PRESETS, LocalSpeech, _chunks, passages
from tele.services.voice import Voice
from tele.store import LOCAL_VOICES, Store


class LocalSpeechTests(unittest.TestCase):
    def test_voices_survive_engine_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "settings.db"
            online = Store(db)
            self.assertEqual(online.preferences()["tts_engine"], "local")
            online.update({"tts_engine": "openai", "ai_voice": "alloy", "ai_speed": 80})
            local = Store(db, default_voice="alloy")
            self.assertEqual(local.preferences()["tts_engine"], "openai")
            local.update({"tts_engine": "local"})
            self.assertEqual(local.preferences()["ai_voice"], "seoyeon")
            self.assertEqual(local.preferences()["ai_speed"], 80)
            local.update({"ai_voice": "jihoon"})
            self.assertEqual(online.update({"tts_engine": "openai", "ai_volume": 60})["ai_voice"], "alloy")
            self.assertEqual(local.update({"tts_engine": "local", "ai_voice": "marin"})["ai_voice"], "jihoon")
            self.assertEqual(local.update({"tts_engine": "invalid"})["tts_engine"], "local")
            self.assertEqual(LOCAL_VOICES, tuple(PRESETS))

    def test_languages_and_numbers(self):
        self.assertEqual(list(passages("참 잘했어요.\n今日は何をしますか？\n오늘 무엇을 할까요?")),
                         [("ko", "참 잘했어요."), ("ja", "今日は何をしますか?"), ("ko", "오늘 무엇을 할까요?")])
        self.assertEqual(list(passages("Hello there! 반가워요.")), [("en", "Hello there!"), ("ko", "반가워요.")])
        self.assertEqual(list(passages("오후 3시, 12,500원. Wi-Fi를 켜고 QR코드를 찍으세요.")),
                         [("ko", "오후 세 시, 12500원. 와이파이를 켜고 큐알코드를 찍으세요.")])
        self.assertEqual(list(passages("3시간, 13시")), [("ko", "3시간, 13시")])
        self.assertEqual(list(passages("  …  ")), [])
        chunks = list(_chunks("a" * 525))
        self.assertLessEqual(max(map(len, chunks)), 130)
        self.assertEqual("".join(chunks), "a" * 525)

    def test_native_pronunciation_and_us_fallback(self):
        model = LocalSpeech.__new__(LocalSpeech)
        model.japanese = Mock(return_value="naɲi")
        model._phonemes("ja", "日本語で何を話しますか?")
        model.japanese.assert_called_once_with("にほんごでなにを話しますか?")
        model.english = {"water": "wˈɔTəɹ"}
        with patch("tele.services.local_tts._espeak", return_value="test") as fallback:
            self.assertEqual(model._phonemes("en", "Water, please!"), "wˈɔTəɹ, test!")
            fallback.assert_called_once_with("please", "en-us")

    def test_speakers_change_with_script(self):
        model = LocalSpeech.__new__(LocalSpeech)
        model.vocab = {"a": 43}
        model._phonemes = Mock(return_value="a")
        model._infer = Mock(return_value=b"sample")
        result = list(model.synthesize("잘했어요.\n東京駅はどこですか。\nHello!", "minjun", 90, threading.Event()))
        self.assertEqual(len(result), 3)
        self.assertEqual([call.args[1:4] for call in model._infer.call_args_list],
                         [("ko", "minjun", 90), ("ja", "haruto", 90), ("en", "danny", 90)])

    @patch("tele.services.voice._connect")
    def test_mock_hardware_still_synthesizes_without_openai(self, connect):
        device = Voice({"TELE_LOCAL_AUDIO_TEST": "1", "TELE_MOCK_AUDIO": "1"})
        device._local = Mock()
        device._local.synthesize.return_value = [np.array([100, -100], dtype="<i2").tobytes()] * 2
        with patch.object(device, "_play") as speaker:
            device.speak("안녕", ai_volume=0)
            device._local.synthesize.assert_not_called()
            device.speak("안녕", ai_volume=50, ai_speed=90)
            self.assertEqual(np.frombuffer(device.last_pcm, "<i2").tolist(), [50, -50] * 2)
            self.assertEqual(device._local.synthesize.call_args.args[1:3], ("seoyeon", 90))
            speaker.assert_not_called()
        self.assertFalse(device.audio_active)
        connect.assert_not_called()

    @patch("tele.services.voice._connect")
    def test_no_cloud_retry_on_errors(self, connect):
        with patch("tele.services.local_tts.LocalSpeech", side_effect=FileNotFoundError("private path")):
            for mode in ("local", "typo"):
                device = Voice({"OPENAI_API_KEY": "fake"})
                with self.assertRaises(ServiceError) as error:
                    device.speak("읽기", tts_engine=mode)
                self.assertNotIn("private", str(error.exception))
                self.assertFalse(device.audio_active)
        connect.assert_not_called()

    def test_playback_can_start_before_all_sentences_are_ready(self):
        device = Voice({})
        device._local = Mock()
        playing = threading.Event()

        def synthesize(*args):
            yield b"01"
            if not playing.wait(2):
                raise TimeoutError
            self.assertTrue(device.audio_active)
            yield b"23"

        device._local.synthesize.side_effect = synthesize
        with patch.object(device, "_play", side_effect=lambda *_: playing.set()) as player:
            device.speak("안녕. 반가워요.")
        self.assertEqual([call.args[0] for call in player.call_args_list], [b"01", b"23"])
        self.assertFalse(device.audio_active)

    def test_stop_during_inference_discards_stale_pcm(self):
        device = Voice({})
        device._local = Mock()

        def interrupt(*args):
            device.stop_speaking()
            yield b"01"

        device._local.synthesize.side_effect = interrupt
        with patch.object(device, "_play") as player:
            device.speak("안녕하세요.")
            player.assert_not_called()
        self.assertFalse(device.audio_active)

    def test_corrupt_download_leaves_previous_model_intact(self):
        wanted = hashlib.sha256(b"valid").hexdigest()
        with tempfile.TemporaryDirectory() as folder, patch.object(fetch_tts, "FILES", {"model": wanted}), \
                patch.object(fetch_tts.requests, "get") as get, patch.object(fetch_tts, "tqdm"):
            file = Path(folder) / "model"
            file.write_bytes(b"valid")
            fetch_tts.download(Path(folder))
            get.assert_not_called()
            file.write_bytes(b"old")
            response = get.return_value.__enter__.return_value
            response.iter_content.return_value = [b"invalid"]
            with self.assertRaises(ValueError):
                fetch_tts.download(Path(folder))
            self.assertEqual(file.read_bytes(), b"old")
