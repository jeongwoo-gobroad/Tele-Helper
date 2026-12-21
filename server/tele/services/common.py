"""External requests with bounded waits and errors safe to display on the kiosk."""

import json
import time
from collections.abc import Callable, Iterator

import requests

from ..helper import helper_name


_AI_ERROR = "AI와 연결되지 않았어요. 인터넷과 AI 설정을 확인해 주세요."
_INTERRUPTED = "답변을 끝까지 받지 못했어요. 잠시 뒤 다시 말씀해 주세요."


class ServiceError(RuntimeError):
    """A short parent-facing explanation, without remote or credential data."""


def request_json(method: str, url: str, error: str, *,
                 rejection: Callable[[int, dict], str] | None = None,
                 read_timeout: int = 55, **kwargs) -> dict:
    # 전송 결과가 불명확해도 메일이나 유료 요청을 다시 보내지 않아요.
    try:
        response = requests.request(method, url, timeout=(6, read_timeout), allow_redirects=False, **kwargs)
        status = response.status_code
        if 200 <= status < 300:
            value = response.json()
            if isinstance(value, dict):
                return value
        elif rejection and 400 <= status < 500 and status != 408:
            value = response.json()
            if isinstance(value, dict) and isinstance(value.get("error"), dict):
                raise ServiceError(rejection(status, value["error"]))
    except (ValueError, requests.RequestException):
        pass
    raise ServiceError(error)


def api_key(env) -> str:
    key = env.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise ServiceError(f"AI를 연결하려면 {helper_name(env)}에게 설정을 부탁해 주세요.")
    return key


def _answer_timeouts(payload: dict) -> tuple[int, int]:
    # 높은 추론 강도에서는 첫 답변이 늦을 수 있어요. 수신 대기와 스트림 경과 시간을 구분해요.
    return (120, 180) if payload.get("reasoning", {}).get("effort") == "high" else (55, 90)


def openai(env, path: str, **kwargs) -> dict:
    read_timeout, _ = _answer_timeouts(kwargs.get("json", {}))
    return request_json(
        "POST",
        "https://api.openai.com/v1/" + path,
        _AI_ERROR,
        read_timeout=read_timeout,
        headers={"Authorization": "Bearer " + api_key(env)},
        **kwargs,
    )


def _events(response: requests.Response, max_seconds: int) -> Iterator[dict]:
    # 한글 한 글자와 줄바꿈이 여러 조각으로 나뉠 수 있어 이벤트가 끝나고 해석해요.
    pending = bytearray()
    data = []
    size = 0
    deadline = time.monotonic() + max_seconds
    for chunk in response.iter_content(chunk_size=512):
        size += len(chunk)
        if size > 4 * 1024 * 1024 or time.monotonic() > deadline:
            raise ServiceError(_INTERRUPTED)
        *lines, tail = chunk.split(b"\n")
        for line in lines:
            pending.extend(line)
            line = bytes(pending).removesuffix(b"\r")
            pending.clear()
            if line.startswith(b"data:"):
                data.append(line[5:].removeprefix(b" "))
            elif not line and data:
                raw = b"\n".join(data)
                data.clear()
                if raw == b"[DONE]":
                    return
                event = json.loads(raw.decode("utf-8"))
                if not isinstance(event, dict) or not isinstance(event.get("type"), str):
                    raise ServiceError(_INTERRUPTED)
                yield event
        pending.extend(tail)


def stream_response(env, payload: dict, on_event: Callable[[dict], None]) -> dict:
    headers = {"Authorization": "Bearer " + api_key(env), "Accept": "text/event-stream"}
    read_timeout, max_seconds = _answer_timeouts(payload)
    try:
        with requests.request(
            "POST", "https://api.openai.com/v1/responses",
            headers=headers, json={**payload, "stream": True}, stream=True,
            timeout=(6, read_timeout), allow_redirects=False,
        ) as response:
            if response.status_code != 200:
                raise ServiceError(_AI_ERROR)
            for event in _events(response, max_seconds):
                kind = event["type"]
                if kind == "response.completed":
                    return event["response"]
                if kind in {"error", "response.failed", "response.cancelled", "response.incomplete"}:
                    break
                on_event(event)
    except (KeyError, ValueError, TypeError, OSError, requests.RequestException):
        pass
    # 중간까지 받은 답을 완성본으로 쓰거나 같은 유료 요청을 반복하지 않아요.
    raise ServiceError(_INTERRUPTED)
