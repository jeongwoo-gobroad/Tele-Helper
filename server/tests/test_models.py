"""Wire-format contracts using prepared HTTP requests and in-memory Realtime events."""

import json
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import requests

from tele.services import ServiceError, Services


def response(data):
    result = requests.Response()
    result.status_code = 200
    result._content = json.dumps(data).encode()
    return result


class ModelRequests(unittest.TestCase):
    def setUp(self):
        self.service = Services({"OPENAI_API_KEY": "offline-test"})
        transport = patch("requests.sessions.Session.send")
        self.send = transport.start()
        self.addCleanup(transport.stop)

    def test_web_sources_and_final_structured_chart(self):
        source = {"type": "url", "url": "https://example.org/weather"}
        data = {
            "text": "오늘보다 내일이 삼 도 더 따뜻해요.",
            "unit": "°C", "chart": [{"label": "오늘", "value": -2}, {"label": "내일", "value": 1}],
        }
        final = {"type": "output_text", "text": json.dumps(data, ensure_ascii=False), "annotations": []}
        output = [
            {"type": "reasoning", "summary": []},
            {"type": "message", "phase": "commentary",
             "content": [{"type": "output_text", "text": "확인하고 있어요."}]},
            {"type": "web_search_call", "status": "completed",
             "action": {"type": "search", "sources": [source]}},
            {"type": "message", "phase": "final_answer", "content": [final]},
        ]
        for annotated in (False, True):
            if annotated:
                final["annotations"] = [
                    {"type": "url_citation", "title": "예보", "url": "https://example.org/forecast"}
                ]
            self.send.return_value = response({"status": "completed", "output": output})
            answer = self.service.ask("chat", [{"role": "user", "content": "기온이 얼마나 달라져요?"}])
            request = self.send.call_args.args[0]
            self.assertEqual(request.url, "https://api.openai.com/v1/responses")
            payload = json.loads(request.body)
            self.assertEqual(payload["model"], "gpt-6-luna")
            self.assertEqual(payload["reasoning"], {"effort": "low"})
            self.assertIn({"type": "web_search"}, payload["tools"])
            instructions = " ".join(payload["instructions"].split())
            self.assertIn("chart로 막대그래프", instructions)
            self.assertIn("반복해 막대를 그리거나 표를 넣지 마세요", instructions)
            self.assertEqual(payload["include"], ["web_search_call.action.sources"])
            self.assertEqual(payload["max_tool_calls"], 3)
            fmt = payload["text"]["format"]
            self.assertEqual(fmt["type"], "json_schema")
            self.assertTrue(fmt["strict"])
            self.assertCountEqual(fmt["schema"]["required"], data)
            self.assertFalse(fmt["schema"]["properties"]["chart"]["items"]["additionalProperties"])
            for key, value in data.items():
                self.assertEqual(answer[key], value)
            expected = "https://example.org/forecast" if annotated else source["url"]
            self.assertEqual(answer["sources"][0]["url"], expected)

    def test_refusal_cannot_fall_back_to_earlier_message(self):
        earlier = {"text": "earlier", "mode": "cell", "cell": "A1",
                   "vertex": "", "color": "blue", "opacity": 45}
        self.send.return_value = response({"status": "completed", "output": [
            {"type": "web_search_call", "status": "completed",
             "action": {"type": "search", "sources": [{"url": "https://example.org/help"}]}},
            {"type": "message", "content": [
                {"type": "output_text", "text": json.dumps(earlier)}]},
            {"type": "message", "phase": "final_answer",
             "content": [{"type": "refusal", "refusal": "Not enough information."}]},
        ]})
        with self.assertRaises(ServiceError):
            self.service.ask("assist", [{"role": "user", "content": "도와주세요."}], web_required=True, image=b"jpeg", overlay=b"grid")
        self.send.assert_called_once()
        payload = json.loads(self.send.call_args.args[0].body)
        self.assertEqual(payload["input"][0]["content"][1]["detail"], "high")
        self.assertEqual(payload["tool_choice"], "required")
        self.assertEqual(payload["input"][0]["content"][2]["detail"], "high")

    def test_recorded_speech_upload(self):
        self.send.return_value = response({"text": "こんにちは。", "languages": [{"code": "ja"}]})
        self.assertEqual(self.service.transcribe(b"mock-wave-data", "ja"), "こんにちは。")
        request = self.send.call_args.args[0]
        self.assertEqual(request.url, "https://api.openai.com/v1/audio/transcriptions")
        self.assertIn("multipart/form-data", request.headers["Content-Type"])
        self.assertIn(b"gpt-transcribe", request.body)
        self.assertIn(b"mock-wave-data", request.body)
        self.assertEqual(request.body.count(b'name="languages[]"'), 2)

    @patch("subprocess.Popen")
    def test_incomplete_audio_never_plays(self, player):
        connection = Mock()
        connection.recv.side_effect = [
            '{"type":"session.created"}',
            '{"type":"response.output_audio.delta","delta":"AAE="}',
            '{"type":"response.output_audio.done"}',
            '{"type":"response.done","response":{"status":"incomplete"}}',
        ]
        ws = SimpleNamespace(create_connection=Mock(return_value=connection), WebSocketException=OSError)
        with patch.dict(sys.modules, websocket=ws), self.assertRaises(ServiceError):
            self.service.speak("확인해 주세요.", tts_engine="openai")
        self.send.assert_not_called()
        self.assertEqual(ws.create_connection.call_args.args[0],
                         "wss://api.openai.com/v1/realtime?model=gpt-realtime-2.1-mini")
        params = json.loads(connection.send.call_args.args[0])["response"]
        self.assertEqual(params["output_modalities"], ["audio"])
        self.assertEqual(params["audio"]["output"]["format"], {"type": "audio/pcm", "rate": 24000})
        self.assertEqual(params["input"][0]["content"][0]["text"], "확인해 주세요.")
        player.assert_not_called()
