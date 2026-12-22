"""No external API, SSH connection, mail, microphone or speaker is used here."""

import base64
import io
import json
import sys
import tempfile
import unittest
import wave
from email import message_from_bytes, policy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import requests

from tele.services import ServiceError, Services, authorize, gmail, setup_mail


QUESTION = [{"role": "user", "content": "어디를 눌러요?"}]
MAIL = {"TELE_GMAIL_FROM": "parent@example.com", "TELE_GMAIL_TO": "family@example.com"}
GUIDE = {"type": "web_search_call", "status": "completed",
         "action": {"type": "search", "sources": [{"url": "https://example.org/help"}]}}
MARK = {"text": "오른쪽이에요.", "mode": "cell", "cell": "B3",
        "vertex": "", "color": "red", "opacity": 45}


def reply(result, annotations=None):
    message = {"type": "message", "content": [{
        "type": "output_text", "text": json.dumps(result), "annotations": annotations or [],
    }]}
    return {"status": "completed", "output": [message]}


class AssistantTest(unittest.TestCase):
    @patch("requests.request")
    def test_missing_key_names_configured_helper(self, send):
        for env, name in [({}, "가족"), ({"TELE_HELPER_NAME": "다온"}, "다온")]:
            with self.subTest(name=name), self.assertRaisesRegex(ServiceError, f"{name}에게"):
                Services(env).ask("chat", QUESTION)
        send.assert_not_called()

    @patch("requests.request", side_effect=AssertionError("Network used in offline mode"))
    def test_offline(self, _):
        service = Services({"TELE_OFFLINE": "1"})
        self.assertEqual(service.ask("assist", QUESTION, image=b"fake", grid=(2, 4))["cell"], "B3")
        self.assertEqual(len(service.ask("chat", QUESTION)["chart"]), 2)
        for language in ("영어", "일본어"):
            for level in ("중", "하", "초급"):
                for situation in ("공항 수속", "인사하기", "식당 주문", "길 묻기",
                                  "물건 사기", "호텔 체크인", "병원 방문", "취미 이야기"):
                    result = service.ask("learn", QUESTION, language=language, level=level, situation=situation)
                    self.assertIn(situation, result["text"])
                    _, phrase, meaning = result["text"].splitlines()
                    self.assertNotRegex(phrase, "[가-힣]")
                    self.assertRegex(meaning, "[가-힣]")
        self.assertIn("연습", service.summary("chat", QUESTION)["title"])
        with self.assertRaises(ServiceError):
            service.reserve("사진", "5시")

    @patch("tele.services.assistant.openai")
    def test_only_current_assistance_image_and_valid_grid(self, send):
        service = Services({})
        transcript = [{"role": "system", "content": "skip me"}, *QUESTION]
        for grid, last in [((2, 4), "B4"), ((4, 8), "D8"), ((8, 16), "H16"), ((4, 9), "D9"), ((8, 20), "H20")]:
            mark = dict(MARK, cell=last)
            send.return_value = reply(mark)
            send.return_value["output"].insert(0, GUIDE)
            result = service.ask("assist", transcript, web_required=True, image=b"jpeg", overlay=b"grid", grid=grid)
            self.assertEqual({key: result[key] for key in mark}, mark)
            payload = send.call_args.kwargs["json"]
            self.assertIn("전사문", payload["instructions"])
            self.assertIn("어르신", payload["instructions"])
            self.assertEqual(payload["model"], "gpt-6-luna")
            self.assertEqual(payload["reasoning"], {"effort": "medium"})
            self.assertFalse(payload["store"])
            self.assertEqual(payload["tool_choice"], "required")
            self.assertEqual(payload["tools"], [{"type": "web_search", "external_web_access": True,
                                                "search_context_size": "low"}])
            self.assertEqual(payload["max_tool_calls"], 2)
            self.assertEqual(len(payload["input"]), 1)
            images = payload["input"][-1]["content"][1:]
            self.assertEqual([base64.b64decode(x["image_url"].split(",")[1]) for x in images], [b"jpeg", b"grid"])
            self.assertEqual(result["sources"][0]["url"], "https://example.org/help")
            self.assertEqual(transcript[-1]["content"], "어디를 눌러요?")
        send.reset_mock()
        for args in [{}, {"image": b"x"}, {"image": b"x", "overlay": b"x"},
                     {"image": b"x", "overlay": b"y", "grid": (1, 1)}]:
            with self.assertRaises(ServiceError):
                service.ask("assist", QUESTION, **args)
        send.assert_not_called()

    @patch("tele.services.assistant.openai")
    def test_point_preserves_corner_color_and_opacity(self, send):
        for vertex, color, opacity in [
            ("tl", "green", 30), ("tr", "blue", 45), ("bl", "orange", 60), ("br", "magenta", 75),
        ]:
            with self.subTest(vertex=vertex):
                mark = dict(MARK, mode="point", vertex=vertex, color=color, opacity=opacity)
                send.return_value = reply(mark)
                send.return_value["output"].insert(0, GUIDE)
                result = Services({}).ask("assist", QUESTION, web_required=True, image=b"jpeg", overlay=b"grid")
                self.assertEqual({key: result[key] for key in mark}, mark)
                self.assertIs(type(result["opacity"]), int)

    @patch("tele.services.assistant.openai")
    def test_invalid_guidance_is_rejected_without_another_search(self, send):
        invalid = [
            dict(MARK, mode="none"), dict(MARK, mode="none", cell="", vertex="tl"),
            dict(MARK, cell=""), dict(MARK, cell="H20"), dict(MARK, vertex="tr"),
            dict(MARK, mode="point"), dict(MARK, mode="point", vertex="center"),
            dict(MARK, mode="point", vertex="br", cell=""),
            dict(MARK, mode="point", vertex="bl", cell="E1"),
            dict(MARK, mode="circle"), dict(MARK, color="purple"),
            dict(MARK, opacity=50), dict(MARK, opacity="45"), dict(MARK, opacity=45.0),
            {"text": "이전 형식", "cell": "A1"},
        ]
        for mark in invalid:
            with self.subTest(mark=mark):
                send.reset_mock()
                send.return_value = reply(mark)
                send.return_value["output"].insert(0, GUIDE)
                with self.assertRaises(ServiceError):
                    Services({}).ask("assist", QUESTION, web_required=True, image=b"jpeg", overlay=b"grid", grid=(4, 8))
                send.assert_called_once()

    @patch("tele.services.assistant.openai")
    def test_guidance_needs_a_new_completed_search_with_public_sources(self, send):
        previous = [*QUESTION, {"role": "assistant", "content": "답", "sources": [{"url": "https://old.org"}]}]
        for tool in (None, dict(GUIDE, status="failed"),
                     dict(GUIDE, action=dict(GUIDE["action"], type="open_page")),
                     dict(GUIDE, action={"type": "search", "sources": [{"url": "file:///invalid"}]})):
            send.return_value = reply(MARK, [
                {"type": "url_citation", "url": "https://example.org/unverified"}
            ])
            if tool:
                send.return_value["output"].insert(0, tool)
            with self.assertRaises(ServiceError):
                Services({}).ask("assist", previous + [{"role": "user", "content": "잘 안돼요"}],
                                 web_required=True, image=b"original", overlay=b"grid")
            self.assertEqual(send.call_args.kwargs["json"]["input"][1], {"role": "assistant", "content": "답"})
        self.assertEqual(send.call_count, 4)

    @patch("tele.services.assistant.openai")
    def test_chat_citations_and_numeric_chart(self, send):
        points = [{"label": "사과", "value": 12}, {"label": "배", "value": 15}]
        send.return_value = reply({"text": "배가 많아요.", "chart": points, "unit": "개"}, [
            {"type": "url_citation", "title": "기사", "url": "https://example.org/fruit"},
            {"type": "url_citation", "url": "javascript:alert(1)"},
            {"type": "url_citation", "url": "file:///tmp/private"},
        ])
        service = Services({})
        result = service.ask("chat", QUESTION, image=b"never sent")
        self.assertEqual(result["chart"], points)
        self.assertEqual(result["sources"], [{"title": "기사", "url": "https://example.org/fruit"}])
        payload = send.call_args.kwargs["json"]
        self.assertEqual(payload["tools"][0]["type"], "web_search")
        self.assertEqual(payload["input"], QUESTION)
        points[0]["value"] = float("inf")
        send.return_value = reply({"text": "질문이에요.", "chart": points, "unit": "개"})
        self.assertFalse(service.ask("chat", QUESTION)["chart"])
        send.return_value["output"].append({"type": "web_search_call"})
        with self.assertRaises(ServiceError):
            service.ask("chat", QUESTION)

    @patch("tele.services.assistant.openai")
    def test_learning_and_summary(self, send):
        send.return_value = reply({"text": "駅はどこですか。", "meaning": "역은 어디예요?"})
        service = Services({})
        result = service.ask("learn", QUESTION, language="일본어", level="중", situation="길 묻기")
        self.assertEqual(result["text"], "駅はどこですか。\n역은 어디예요?")
        payload = send.call_args.kwargs["json"]
        self.assertIn("일본어", payload["instructions"])
        self.assertIn("길 묻기", payload["instructions"])
        self.assertNotIn("tools", payload)
        summary = {"title": "와이파이 연결", "summary": "설정에서 무선 인터넷을 켰어요."}
        send.return_value = reply(summary)
        self.assertEqual(service.summary("remote", QUESTION), summary)
        service.summary("chat", [*QUESTION, {
            "role": "assistant", "content": "위성 수를 비교했어요.",
            "chart": [{"label": "지구", "value": 1}, {"label": "화성", "value": 2}],
            "sources": [{"title": "NASA", "url": "https://example.org/private-link"}],
        }])
        record = send.call_args.kwargs["json"]["input"][0]["content"]
        self.assertIn("displayed_chart", record)
        self.assertIn("NASA", record)
        self.assertNotIn("private-link", record)
        send.return_value["status"] = "incomplete"
        with self.assertRaises(ServiceError):
            service.summary("remote", QUESTION)

    @patch("requests.request", side_effect=requests.Timeout("do not display"))
    def test_no_replay_and_no_private_detail(self, send):
        with self.assertRaises(ServiceError) as failure:
            Services({"OPENAI_API_KEY": "test"}).ask("chat", QUESTION)
        self.assertNotIn("do not display", str(failure.exception))
        send.assert_called_once()
        self.assertFalse(send.call_args.kwargs["allow_redirects"])


class AudioTest(unittest.TestCase):
    @patch("requests.request", side_effect=AssertionError("Mock audio reached a live service"))
    @patch("subprocess.Popen", side_effect=AssertionError("Mock audio used a device"))
    def test_mock_buttons_and_pcm(self, *_):
        voice = Services({"TELE_MOCK_AUDIO": "1"})
        voice.start_recording()
        with self.assertRaises(ServiceError):
            voice.start_recording()
        voice.cancel_recording()
        with self.assertRaises(ServiceError):
            voice.stop_recording()
        voice.start_recording()
        wav = voice.stop_recording()
        with wave.open(io.BytesIO(wav)) as recording:
            self.assertEqual(recording.getframerate(), 24000)
            self.assertGreater(recording.getnframes(), 0)
        self.assertEqual(voice.transcribe(wav, "ja"), "こんにちは。")
        self.assertEqual(Services({}).transcribe(wav), "사진을 보고 싶어요.")
        voice.speak("반갑습니다.")
        self.assertEqual(voice.last_spoken, "반갑습니다.")
        self.assertGreater(len(voice.last_pcm), 0)
        with self.assertRaises(ServiceError):
            voice.reserve("사진", "5시")

    @patch("tele.services.voice.openai", return_value={"text": "안녕하세요."})
    @patch("subprocess.Popen")
    def test_capture_and_transcribe(self, process, send):
        voice = Services({})
        voice.start_recording()
        process.call_args.kwargs["stdout"].write(b"\0" * 16000)
        wav = voice.stop_recording()
        with wave.open(io.BytesIO(wav)) as recording:
            self.assertEqual(recording.getframerate(), 16000)
        self.assertEqual(voice.transcribe(wav, "en"), "안녕하세요.")
        self.assertEqual(send.call_args.kwargs["data"]["model"], "gpt-transcribe")
        self.assertEqual(send.call_args.kwargs["data"]["languages[]"], ["en", "ko"])
        self.assertEqual(send.call_args.kwargs["files"]["file"][1], wav)

    @patch("subprocess.Popen")
    def test_realtime_synthesis_playback_and_cancellation(self, process):
        connection, voice = Mock(), Services({"OPENAI_API_KEY": "test"})
        transport = SimpleNamespace(create_connection=Mock(return_value=connection), WebSocketException=OSError)
        process.return_value.returncode = 0
        connection.recv.side_effect = [
            json.dumps({"type": "response.output_audio.delta", "delta": "AAE="}),
            json.dumps({"type": "response.done", "response": {"status": "completed"}}),
        ]
        with patch.dict(sys.modules, websocket=transport):
            voice.speak("여기예요.", tts_engine="openai")
            self.assertIn("gpt-realtime-2.1-mini", transport.create_connection.call_args.args[0])
            msg = json.loads(connection.send.call_args.args[0])
            self.assertEqual(msg["response"]["audio"]["output"]["format"]["rate"], 24000)
            process.return_value.communicate.assert_called_once_with(b"\x00\x01", timeout=130)
            connection.recv.side_effect = lambda: voice.stop_speaking()
            voice.speak("중단", tts_engine="openai")
            connection.shutdown.assert_called_once()
            process.assert_called_once()


class ReservationTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "test.json"
        self.path.write_text(json.dumps(dict(client_id="i", client_secret="s", refresh_token="r")))
        self.path.chmod(0o600)
        self.mail = Services({**MAIL, "TELE_GMAIL_TOKEN": str(self.path)})

    @patch("tele.services.gmail.request_json")
    def test_verified_sender_and_mail_contents(self, api):
        api.side_effect = [
            {"access_token": "test"}, {"email_verified": True, "email": MAIL["TELE_GMAIL_FROM"]},
            {"id": "accepted"},
        ]
        self.assertEqual(self.mail.reserve("사진을 보내고 싶어요.", "12월 24일 3시"), "accepted")
        raw = api.call_args.kwargs["json"]["raw"]
        message = message_from_bytes(base64.urlsafe_b64decode(raw), policy=policy.default)
        self.assertEqual(message["To"], MAIL["TELE_GMAIL_TO"])
        self.assertEqual(message.get_content().splitlines()[0], "가족에게")
        self.assertIn("사진을 보내고 싶어요.", message.get_content())
        self.assertIn("도와주실 수 있을까요?", message.get_content())
        self.assertIn("12월 24일 3시", message["Subject"])

    @patch("tele.services.gmail.request_json")
    def test_reject_wrong_identity_or_header_injection(self, api):
        api.side_effect = [{"access_token": "test"}, {"email_verified": True, "email": "other@example.org"}]
        with self.assertRaises(ServiceError):
            self.mail.reserve("사진", "내일")
        self.assertEqual(api.call_count, 2)
        with self.assertRaises(ServiceError):
            self.mail.reserve("사진", "내일\nCc: other@example.org")
        self.assertEqual(api.call_count, 2)

    def check_send_error(self, response, phrase):
        with (
            patch("tele.services.gmail._access_token", return_value="private"),
            patch("tele.services.gmail.verified_sender"),
            patch("requests.request", side_effect=[response]) as send,
        ):
            with self.assertRaisesRegex(ServiceError, phrase) as failure:
                self.mail.reserve("사진 보기", "오후 세 시")
            self.assertNotIn("private", str(failure.exception))
            send.assert_called_once()
            self.assertFalse(send.call_args.kwargs["allow_redirects"])

    def test_gmail_rejection_guidance(self):
        self.mail = Services({**MAIL, "TELE_HELPER_NAME": "하루"})
        for status, fields, phrase in [
            (403, {"details": [{"reason": "SERVICE_DISABLED",
                               "metadata": {"service": "gmail.googleapis.com", "consumer": "private"}}],
                   "status": "PERMISSION_DENIED"}, "하루에게 Gmail API"),
            (403, {"errors": [{"reason": "accessNotConfigured"}]}, "Gmail API"),
            (403, {"errors": [{"reason": "insufficientPermissions"}]}, "권한"),
            (401, {"status": "UNAUTHENTICATED"}, "다시 연결"),
            (429, {"status": "RESOURCE_EXHAUSTED"}, "나중에"),
            (403, {"errors": [{"reason": "userRateLimitExceeded"}]}, "나중에"),
            (400, {"status": "INVALID_ARGUMENT"}, "예약 설정"),
        ]:
            with self.subTest(status=status, fields=fields):
                response = requests.Response()
                response.status_code = status
                response._content = json.dumps({"error": {"code": status, "message": "private", **fields}}).encode()
                self.check_send_error(response, phrase)

    def test_gmail_uncertain_response_never_retried(self):
        for status, body in [
            (200, b'{"id":" "}'), (200, b"null"), (200, b"private"),
            (200, b'{"id":"private","error":{"code":403}}'),
            (403, b"private"), (403, b'{"error": {"details": null, "errors": [{}]}}'),
            (403, b'{"error":{"code":500}}'), (408, b'{"error":{"code":408}}'),
            (503, b'{"error":{"code":503, "status":"RESOURCE_EXHAUSTED"}}'),
        ]:
            with self.subTest(status=status, body=body):
                response = requests.Response()
                response.status_code = status
                response._content = body
                self.check_send_error(response, "알 수 없어요")
        self.check_send_error(requests.Timeout("private"), "알 수 없어요")

    @patch("tele.services.authorize._code", return_value=("code", "redirect"))
    @patch("tele.services.authorize.request_json")
    @patch("tele.services.authorize.verified_sender")
    def test_authorization_keeps_refresh_only(self, check, exchange, code):
        client = self.path.with_name("client.json")
        client.write_text(json.dumps({"installed": {"client_id": "client", "client_secret": "secret"}}))
        exchange.return_value = {"scope": gmail.SEND_SCOPE, "access_token": "access", "refresh_token": "new"}
        credentials = authorize.grant(client, "test@example.org")
        self.assertEqual(credentials["refresh_token"], "new")
        self.assertNotIn("access_token", credentials)
        self.assertEqual(exchange.call_args.kwargs["data"]["code_verifier"], code.call_args.args[2])
        check.assert_called_once_with("access", "test@example.org")

    @patch("smtplib.SMTP_SSL")
    def test_smtp_setup_checks_only_and_send_once(self, smtp):
        value = "abcd efgh ijkl mnop"
        client = smtp.return_value.__enter__.return_value
        gmail.smtp(MAIL["TELE_GMAIL_FROM"], value)
        client.send_message.assert_not_called()
        self.assertEqual(smtp.call_args.args, ("smtp.gmail.com", 465))
        self.path.write_text(value)
        service = Services({**MAIL, "TELE_GMAIL_APP_PASSWORD_FILE": str(self.path), "TELE_HELPER_NAME": "다온"})
        client.send_message.return_value = {}
        self.assertTrue(service.reserve("사진 보기", "오후 세 시"))
        client.send_message.assert_called_once()
        message = client.send_message.call_args.args[0]
        self.assertEqual(message["To"], MAIL["TELE_GMAIL_TO"])
        self.assertEqual(message.get_content().splitlines()[0], "다온에게")
        client.send_message.side_effect = OSError()
        with self.assertRaisesRegex(ServiceError, "알 수 없어요"):
            service.reserve("사진 보기", "오후 세 시")
        self.assertEqual(client.send_message.call_count, 2)
        with self.assertRaises(ServiceError):
            gmail.smtp(MAIL["TELE_GMAIL_FROM"], "ordinary")

    @patch("tele.services.setup_mail._secret", return_value="abcd efgh ijkl mnop")
    @patch("tele.services.gmail.smtp")
    def test_setup_installs_private_file_and_keeps_other_configuration(self, smtp, _):
        config = "SETTING=retained\nTELE_GMAIL_TOKEN=old\n"
        config += 'TELE_GMAIL_FROM="parent@example.com"\nTELE_GMAIL_TO=family@example.com\n'
        from unittest.mock import MagicMock
        sftp = MagicMock()
        sftp.normalize.return_value = "/home/demo"
        stream = sftp.file.return_value.__enter__.return_value
        stream.read.return_value = config.encode()
        setup_mail._install(sftp, None)
        smtp.assert_called_once_with("parent@example.com", "abcdefghijklmnop")
        self.assertEqual(stream.chmod.call_count, 2)
        stream.chmod.assert_called_with(0o600)
        self.assertEqual(sftp.posix_rename.call_count, 2)
        updated = stream.write.call_args.args[0].decode()
        self.assertNotIn("TELE_GMAIL_TOKEN", updated)
        self.assertNotIn("abcdefghijklmnop", updated)
        self.assertIn("SETTING=retained", updated)
        self.assertIn("TELE_GMAIL_APP_PASSWORD_FILE=/home/demo/tele/.gmail-app-password", updated)
