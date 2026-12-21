"""Desktop-only Gmail consent. Run as python -m tele.services.authorize --help."""

import argparse
import base64
import hashlib
import json
import os
import secrets
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from .common import ServiceError, request_json
from .gmail import SEND_SCOPE, TOKEN_URL, verified_sender


def _code(client_id: str, sender: str, verifier: str) -> tuple[str, str]:
    state = secrets.token_urlsafe(32)
    result = {}

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # 일회용 인증 코드가 들어 있는 주소는 기록하지 않아요.

        def do_GET(self):
            parsed = urlsplit(self.path)
            query = parse_qs(parsed.query)
            if parsed.path != "/" or query.get("state") != [state]:
                self.send_error(400)
                return
            result["code"] = query.get("code", [""])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write("이 창을 닫고 터미널에서 인증 결과를 확인해 주세요.".encode())

    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    with HTTPServer(("127.0.0.1", 0), Callback) as server:
        redirect = f"http://127.0.0.1:{server.server_port}/"
        query = urlencode({
            "client_id": client_id, "redirect_uri": redirect,
            "response_type": "code", "access_type": "offline", "prompt": "consent",
            "scope": "openid email " + SEND_SCOPE, "login_hint": sender, "state": state,
            "code_challenge": challenge, "code_challenge_method": "S256",
        })
        if not webbrowser.open("https://accounts.google.com/o/oauth2/v2/auth?" + query):
            raise ServiceError("기본 웹 브라우저를 열 수 없어요.")
        server.timeout = 1
        deadline = time.monotonic() + 300
        while not result and time.monotonic() < deadline:
            server.handle_request()
    if not result.get("code"):
        raise ServiceError("구글 인증이 취소되었거나 시간이 지났어요.")
    return result["code"], redirect


def grant(client_file: Path, sender: str) -> dict:
    client = json.loads(client_file.read_text(encoding="utf-8"))["installed"]
    credentials = {k: client[k] for k in ("client_id", "client_secret")}
    verifier = secrets.token_urlsafe(64)
    code, redirect = _code(client["client_id"], sender, verifier)
    response = request_json(
        "POST", TOKEN_URL, "구글 인증을 완료하지 못했어요.",
        data={
            **credentials, "grant_type": "authorization_code", "code": code,
            "code_verifier": verifier, "redirect_uri": redirect,
        },
    )
    if not response.get("refresh_token") or SEND_SCOPE not in response.get("scope", "").split():
        raise ServiceError("메일 보내기 권한과 오프라인 사용 동의를 확인해 주세요.")
    verified_sender(response["access_token"], sender)
    return {**credentials, "refresh_token": response["refresh_token"]}


def authorize(client_file: Path, sender: str, output: Path) -> None:
    if output.exists():
        raise ServiceError("이미 같은 이름의 파일이 있어요. 새 파일 경로를 지정해 주세요.")
    credentials = grant(client_file, sender)
    output.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        json.dump(credentials, file)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client_file", type=Path, help="Google Desktop OAuth client JSON")
    parser.add_argument("--sender", required=True, help="Gmail address to verify")
    parser.add_argument("--output", type=Path, default=Path.home() / ".config" / "tele" / "gmail.json")
    args = parser.parse_args()
    try:
        authorize(args.client_file, args.sender, args.output)
    except ServiceError as exc:
        parser.exit(1, f"{exc}\n")
    except (OSError, TypeError, KeyError, ValueError):
        parser.exit(1, "데스크톱 OAuth 파일과 토큰 저장 경로를 확인해 주세요.\n")
    print("계정을 확인하고 새 인증 파일을 저장했습니다. 메일은 보내지 않았습니다.")


if __name__ == "__main__":
    main()
