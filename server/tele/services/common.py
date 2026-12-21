"""External requests with bounded waits and errors safe to display on the kiosk."""

import requests


class ServiceError(RuntimeError):
    """A short parent-facing explanation, without remote or credential data."""


def request_json(method: str, url: str, error: str, **kwargs) -> dict:
    # 전송 결과가 불명확해도 메일이나 유료 요청을 다시 보내지 않아요.
    try:
        response = requests.request(method, url, timeout=(6, 55), allow_redirects=False, **kwargs)
        if 200 <= response.status_code < 300:
            value = response.json()
            if isinstance(value, dict):
                return value
    except (ValueError, requests.RequestException):
        pass
    raise ServiceError(error)


def api_key(env) -> str:
    key = env.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise ServiceError("AI를 연결하려면 먼저 정우의 설정이 필요해요.")
    return key


def openai(env, path: str, **kwargs) -> dict:
    return request_json(
        "POST",
        "https://api.openai.com/v1/" + path,
        "AI와 연결되지 않았어요. 인터넷과 AI 설정을 확인해 주세요.",
        headers={"Authorization": "Bearer " + api_key(env)},
        **kwargs,
    )
