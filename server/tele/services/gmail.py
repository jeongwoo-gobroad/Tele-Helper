"""Send a requested time slot, without calendar or mailbox read access."""

import base64
import json
import os
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import formatdate, make_msgid
from functools import partial
from pathlib import Path

from ..helper import helper_name
from .common import ServiceError, request_json


TOKEN_URL = "https://oauth2.googleapis.com/token"
SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"
_SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
_AUTH_ERROR = "예약을 보내려면 먼저 가족에게 구글 계정 연결을 부탁해 주세요."
_UNCERTAIN = "메일이 보내졌는지 알 수 없어요. 다시 보내기 전에 받는 분에게 확인해 주세요."


def _send_rejection(status: int, error: dict, *, name: str) -> str:
    # 두 형식의 사유 코드만 보고, 계정이나 프로젝트가 담긴 원문은 표시하지 않아요.
    if error.get("code", status) != status:
        return _UNCERTAIN
    reasons = {
        item["reason"]
        for group in ("details", "errors")
        if isinstance(error.get(group), list)
        for item in error[group]
        if isinstance(item, dict) and isinstance(item.get("reason"), str)
    }
    if isinstance(error.get("status"), str):
        reasons.add(error["status"])
    if not reasons and "code" not in error:
        return _UNCERTAIN
    if status == 403 and reasons & {"SERVICE_DISABLED", "accessNotConfigured"}:
        return f"메일을 보내지 못했어요. {name}에게 Gmail API를 켜 달라고 해 주세요."
    if status == 429 or reasons & {
        "rateLimitExceeded", "userRateLimitExceeded", "dailyLimitExceeded", "quotaExceeded",
        "RATE_LIMIT_EXCEEDED", "QUOTA_EXCEEDED", "RESOURCE_EXHAUSTED",
    }:
        return "지금은 메일을 보낼 수 있는 횟수를 넘었어요. 나중에 다시 시도해 주세요."
    if status == 401 or reasons & {"authError", "UNAUTHENTICATED"}:
        return f"메일을 보내지 못했어요. {name}에게 구글 계정을 다시 연결해 달라고 해 주세요."
    if status == 403:
        return f"메일을 보내지 못했어요. {name}에게 구글의 메일 보내기 권한을 확인해 달라고 해 주세요."
    return f"구글이 메일을 받지 않았어요. {name}에게 예약 설정을 확인해 달라고 해 주세요."


def verified_sender(access: str, expected: str) -> None:
    user = request_json(
        "GET", "https://openidconnect.googleapis.com/v1/userinfo", _AUTH_ERROR,
        headers={"Authorization": f"Bearer {access}"},
    )
    if user.get("email_verified") is not True or str(user.get("email")).casefold() != expected.casefold():
        raise ServiceError("예약용 구글 계정과 연결된 계정이 달라요. 가족에게 알려 주세요.")


def validate_addresses(sender: str, recipient: str) -> None:
    if not all(re.fullmatch(r"[A-Za-z0-9_.+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", a)
               for a in (sender, recipient)):
        raise ServiceError(_AUTH_ERROR)


def _private_file(filename: str) -> str:
    path = Path(filename).expanduser()
    try:
        if os.name == "posix" and path.stat().st_mode & 0o077:
            raise ServiceError(_AUTH_ERROR)
        return path.read_text(encoding="utf-8")
    except (OSError, ValueError):
        raise ServiceError(_AUTH_ERROR) from None


def _access_token(env) -> str:
    try:
        token = json.loads(_private_file(env.get("TELE_GMAIL_TOKEN") or "~/.config/tele/gmail.json"))
        fields = {name: token[name] for name in ("client_id", "client_secret", "refresh_token")}
        access = request_json(
            "POST", TOKEN_URL, _AUTH_ERROR, data={**fields, "grant_type": "refresh_token"},
        )["access_token"]
        if not isinstance(access, str) or not access:
            raise ServiceError(_AUTH_ERROR)
        return access
    except (OSError, ValueError, KeyError, TypeError):
        raise ServiceError(_AUTH_ERROR) from None


def app_password(value: str) -> str:
    value = value.replace(" ", "").strip()
    if not re.fullmatch(r"[a-z]{16}", value):
        raise ServiceError("구글이 발급한 16자리 앱 비밀번호만 입력해 주세요.")
    return value


def smtp(sender: str, password: str, message: EmailMessage | None = None) -> None:
    password = app_password(password)
    sending = False
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20, context=ssl.create_default_context()) as client:
            client.login(sender, password)
            if message is not None:
                sending = True
                if client.send_message(message):
                    raise ServiceError(_UNCERTAIN)
    except OSError:
        raise ServiceError(_UNCERTAIN if sending else "구글 앱 비밀번호와 인터넷 연결을 확인해 주세요.") from None


def reserve(env, topic: str, slot: str) -> str:
    if env.get("TELE_OFFLINE") == "1" or env.get("TELE_MOCK_AUDIO") == "1":
        raise ServiceError("연습 중이라 예약 메일은 보내지 않았어요.")
    sender = env.get("TELE_GMAIL_FROM", "").strip()
    recipient = env.get("TELE_GMAIL_TO", "").strip()
    validate_addresses(sender, recipient)
    slot, topic = slot.strip(), topic.strip()
    if (not slot or not topic or "\n" in slot or "\r" in slot or len(slot) > 100
            or len(topic) > 2000):
        raise ServiceError("예약할 내용과 시간을 다시 확인해 주세요.")

    name = helper_name(env)
    message = EmailMessage(policy=SMTP)
    message["Date"] = formatdate()
    message["Message-ID"] = make_msgid(domain=sender.rsplit("@", 1)[1])
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = f"[Tele Helper] 스마트폰 도움 요청 · {slot}"
    message.set_content(
        f"{name}에게\n\n스마트폰 사용을 도와주실 수 있을까요?\n\n"
        f"희망 시간(한국 시간)  {slot}\n도움이 필요한 내용\n{topic}\n\n"
        "이 시간에 가능하신지 알려 주세요."
    )
    if env.get("TELE_GMAIL_APP_PASSWORD_FILE"):
        smtp(sender, _private_file(env["TELE_GMAIL_APP_PASSWORD_FILE"]), message)
        return str(message["Message-ID"])

    access = _access_token(env)
    verified_sender(access, sender)
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
    result = request_json(
        "POST", _SEND_URL, _UNCERTAIN, headers={"Authorization": f"Bearer {access}"}, json={"raw": raw},
        rejection=partial(_send_rejection, name=name),
    )
    message_id = result.get("id")
    if "error" in result or not isinstance(message_id, str) or not message_id.strip():
        raise ServiceError(_UNCERTAIN)
    return message_id
