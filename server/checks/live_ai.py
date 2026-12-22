"""Check synthetic phone screens locally. Only --live makes paid OpenAI calls."""

import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import cv2
import numpy as np
import requests
from dotenv import dotenv_values

from tele.services import Services
from tele.services.common import stream_response
from tele.services.voice import _wav
from tele.vision import HEIGHT, MODEL, WIDTH, Detector, cell_mark, guidance_images, guidance_mark, mock_camera, phone_view


ROUTES = {
    "https://api.openai.com/v1/responses": ("responses", 25),
    "https://api.openai.com/v1/audio/transcriptions": ("transcriptions", 3),
}
GROUPS = ("voice", "assist", "chat", "learn")


def emit(**fields):
    print(json.dumps(fields, ensure_ascii=False, separators=(",", ":")), flush=True)


def word(value):
    if isinstance(value, str) and re.fullmatch(r"[\w.\[\]-]{1,64}", value) and "sk-" not in value:
        return value
    return None


def error_metadata(data):
    # 오류 메시지에는 계정 정보가 섞일 수 있어 코드만 남겨요.
    error = data.get("error") or {}
    fields = {key: word(error.get(key)) for key in ("type", "param", "code")}
    return {key: value for key, value in fields.items() if value}


class Audit:
    def __init__(self, deep=False):
        self.deep = deep
        self.request = requests.request
        self.totals = Counter()
        self.current = {}
        self.halt = False
        self.cases = self.failures = 0

    def http(self, method, url, **kwargs):
        if method != "POST" or url not in ROUTES:
            self.halt = True
            raise RuntimeError
        route, limit = ROUTES[url]
        self.totals[route] += 1
        if self.totals[route] > limit:
            self.halt = True
            raise RuntimeError
        try:
            response = self.request(method, url, **kwargs)
        except requests.RequestException as e:
            self.current["transport"] = type(e).__name__
            self.halt = True
            raise
        self.current["http"] = response.status_code
        if not response.ok:
            self.halt = route == "responses" or response.status_code in (401, 403, 429)
        if kwargs.get("stream"):
            return response
        try:
            data = response.json()
        except ValueError:
            return response
        if isinstance(data, dict):
            self.account(data, route)
        return response

    def stream(self, env, payload, on_event, **kwargs):
        expected = (env.get("TELE_DEEP_MODEL") or "gpt-6.2-sol") if self.deep else (
            env.get("TELE_AI_MODEL") or "gpt-6-luna"
        )
        parts = payload["input"][-1]["content"]
        assist = isinstance(parts, list)
        effort = "high" if self.deep else ("medium" if assist else "low")
        if self.current.get("lesson_opening") and not self.deep:
            effort = "none"
        if payload["model"] != expected or payload["reasoning"]["effort"] != effort:
            self.halt = True
            raise ValueError("unexpected reasoning settings")
        if assist:
            images = [part["image_url"] for part in parts if part["type"] == "input_image"]
            scored = "confidence" in payload["text"]["format"]["schema"]["properties"]
            if (len(images) != 2 or images[0] == images[1] or
                    (scored and ("tools" in payload or "tool_choice" in payload)) or
                    (not scored and payload.get("tool_choice") != "required")):
                self.halt = True
                raise ValueError("unexpected screen request")
            self.current.update(images=2, effort=effort)
        data = stream_response(env, payload, on_event, **kwargs)
        self.current["deep"] = self.deep
        self.account(data, "responses")
        return data

    def account(self, data, route):
        if data.get("error"):
            self.current["error"] = error_metadata(data)
        if data.get("status"):
            self.current["status"] = word(data.get("status"))
        if data.get("incomplete_details"):
            self.current["incomplete"] = word(data["incomplete_details"].get("reason"))
        self.count_tokens(data, route)
        if route == "responses":
            searches = [x for x in data.get("output", []) if x.get("type") == "web_search_call"]
            self.totals["web_calls"] += sum((x.get("action") or {}).get("type") == "search" for x in searches)
            if searches:
                self.current["web_ok"] = sum(x.get("status") == "completed" and
                                             (x.get("action") or {}).get("type") == "search" for x in searches)

    def count_tokens(self, data, route):
        usage = data.get("usage") or {}
        if route == "responses":
            cached = (usage.get("input_tokens_details") or {}).get("cached_tokens", 0)
            self.totals["cached_input_tokens"] += cached
            self.current.update(tokens_in=usage.get("input_tokens"), cached=cached, tokens_out=usage.get("output_tokens"))
        for field in ("input_tokens", "output_tokens"):
            if isinstance(usage.get(field), int):
                self.totals[route + "_" + field] += usage[field]

    def run(self, name, function):
        if self.halt:
            return False
        self.current = {}
        start = time.monotonic()
        self.cases += 1
        try:
            checks = function()
            failed = [key for key, ok in checks.items() if not ok]
        except Exception as e:
            failed = [type(e).__name__]
        if failed:
            self.failures += 1
        emit(
            case=name,
            passed=not failed,
            failed=failed,
            sec=round(time.monotonic() - start, 2),
            **self.current,
        )
        return not failed


def fixtures(path):
    frame, reference = mock_camera()
    box = Detector(path).locate(frame)
    if box is None:
        raise RuntimeError("phone not detected")
    view = phone_view(frame, box)
    base = view.phone
    # YOLO가 잘라 낸 화면에서 분홍색 사진 아이콘의 중심을 찾아요.
    y, x = np.where(np.all(np.abs(base.astype(np.int16) - [119, 77, 193]) < 5, axis=2))
    center = ((x.min() + x.max()) // 2, (y.min() + y.max()) // 2)
    sparse = np.full((960, 480, 3), 245, dtype=np.uint8)
    cv2.putText(sparse, "Gallery", (60, 90), 0, 1.3, (60, 30, 30), 3, cv2.LINE_AA)
    for x, y, color in [
        (120, 360, (90, 162, 60)),
        (360, 360, (185, 81, 36)),
        (120, 600, (190, 184, 63)),
        (360, 600, (50, 65, 212)),
    ]:
        cv2.rectangle(sparse, (x - 80, y - 96), (x + 80, y + 96), color, -1)
        cv2.circle(sparse, (x + 35, y - 45), 17, (230, 245, 254), -1)
    dense = np.full((960, 432, 3), 250, dtype=np.uint8)
    for row in range(1, 18):
        y = round((row + 0.5) * 960 / 18)
        lines = (f"NOTES AND MESSAGES  {row:02d} OF 17", "Folders  /  Archive     001  /  2026")
        for i, title in enumerate(lines):
            origin = (20, y - 3 + i * 20)
            cv2.putText(dense, title, origin, 0, 0.56, (40, 46, 80), 1, cv2.LINE_AA)
        color = (130, 37, 185) if row == 12 else (160, 160, 160)
        cv2.rectangle(dense, (384, y - 13), (424, y + 13), color, -1)
    output = {}
    for name, frame, shape, target in [
        ("home", base, (4, 8), center),
        ("gallery", sparse, (2, 4), (360, 600)),
        ("list", dense, (8, 18), (404, 667)),
    ]:
        options = guidance_images(frame, view.original if name == "home" else None)
        grid = options["grid"]
        col = int(target[0] * grid[0] // frame.shape[1])
        row = int(target[1] * grid[1] // frame.shape[0])
        pos = f"{chr(65 + col)}{row + 1}"
        detail = {}
        if name == "home":
            detail["max_box_error_px"] = round(float(np.max(abs(box - reference))), 1)
        emit(fixture=name, grid=grid, target=pos, **detail)
        if grid != shape:
            raise ValueError("unexpected grid")
        output[name] = (options, pos)
    return output


def speak_and_transcribe(svc, audit, sentence, language, pattern):
    import websocket

    recv = websocket.WebSocket.recv

    def observe(ws, *args, **kwargs):
        raw = recv(ws, *args, **kwargs)
        event = json.loads(raw)
        if event.get("type") == "error":
            audit.current["ws_error"] = error_metadata(event)
        if event.get("type") == "response.done":
            reply = event.get("response") or {}
            audit.current["ws_status"] = word(reply.get("status"))
            audit.count_tokens(reply, "realtime")
            if reply.get("status_details"):
                audit.current["ws_error"] = error_metadata(reply["status_details"])
        return raw

    audit.totals["realtime"] += 1
    # 낭독 API는 그대로 호출하고, 스피커에 보내기 직전의 PCM만 받아요.
    with (
        patch.object(websocket.WebSocket, "recv", observe),
        patch("tele.services.voice.subprocess.Popen") as audio,
    ):
        audio.return_value.returncode = 0
        svc.speak(sentence, tts_engine="openai")
        args = audio.call_args.args[0]
        if args[0] != "aplay" or args[-1] != "24000":
            raise RuntimeError
        pcm = audio.return_value.communicate.call_args.args[0]
    samples = np.frombuffer(pcm, dtype="<i2").astype("float32")
    duration = round(len(samples) / 24000, 2)
    audit.current["seconds_pcm"] = duration
    if not 0.3 < duration < 15:
        return {"duration": False}
    # 마이크에서 녹음한 것과 같은 16 kHz WAV로 전사해요.
    converted = cv2.resize(
        samples.reshape(1, -1), (len(samples) * 2 // 3, 1), interpolation=cv2.INTER_AREA
    ).astype("<i2")
    answer = svc.transcribe(_wav(converted.tobytes(), 16000), language)
    audit.current["stt_chars"] = len(answer)
    return {
        "audible": np.std(samples) > 20,
        "keywords": re.search(pattern, re.sub(r"\W+", "", answer), re.I),
    }


def korean(text):
    return re.search("[가-힣]", text) is not None


def prompt(svc, audit, mode, history, question, **kwargs):
    turn = {"role": "user", "content": question}
    start = time.monotonic()
    chunks = []

    def progress(text):
        if not chunks:
            audit.current["first_ms"] = round((time.monotonic() - start) * 1000)
        chunks.append(text)

    answer = svc.ask(mode, history + [turn], on_text=progress, deep=audit.deep, **kwargs)
    text = answer["text"]
    audit.current["chunks"] = len(chunks)
    if not chunks or chunks[-1] != text or any(not text.startswith(part) for part in chunks):
        raise ValueError("unexpected preview")
    audit.current["chars"] = len(text)
    history.extend((turn, {"role": "assistant", "content": text}))
    return answer


def summarize(svc, audit, mode, history):
    result = svc.summary(mode, history)
    text, title = result["summary"], result["title"]
    audit.current.update(title_chars=len(title), summary_chars=len(text), turns=len(history) // 2)
    return {"title": 0 < len(title) <= 20, "summary": korean(text) and len(text) <= 350}


def assist(svc, audit, inputs):
    conversation = []

    def turn(history, screen, question, expected):
        options, target = inputs[screen]
        result = prompt(svc, audit, "assist", history, question, **options)
        cell = result["cell"]
        wanted = {"mark": (target,), "optional": ("", target), "none": ("",)}[expected]
        audit.current.update(cell=cell, vertex=result["vertex"], mode=result["mode"], allowed=wanted)
        mark = guidance_mark(result, options["grid"], (0, 0, WIDTH, HEIGHT))
        matches = cell in wanted
        if mark and mark["type"] == "point":
            box = cell_mark(target, options["grid"])
            # 모서리는 둘 이상의 칸이 공유해요.
            matches = (target in wanted and
                       box["x"] <= mark["x"] <= box["x"] + box["w"] and
                       box["y"] <= mark["y"] <= box["y"] + box["h"])
        text = result["text"]
        return {
            "target": matches,
            "routing": bool(result["sources"]) == bool(audit.current.get("web_ok")),
            "valid_mark": (mark is None) == (result["mode"] == "none"),
            "ko": korean(text),
            "spoken_no_grid": not re.search(r"[A-H](?:1[0-6]|[1-9])", text),
            "brief": len(text) <= 240,
        }

    for name, screen, question, expected in [
        ("photo", "home", "사진을 보고 싶어요.", "mark"),
        ("unsure", "home", "모르겠어요", "optional"),
        ("stuck", "home", "잘 안돼요", "optional"),
        ("done", "gallery", "지시한 걸 했어요", "none"),
        ("red", "gallery", "빨간 사진을 크게 보고 싶어요.", "mark"),
    ]:
        audit.run("assist." + name, lambda: turn(conversation, screen, question, expected))
    if conversation:
        audit.run("assist.summary", lambda: summarize(svc, audit, "assist", conversation))
    for name, screen, question, expected in [
        ("dense", "list", "오른쪽의 보라색 네모를 누르고 싶어요.", "mark"),
        ("missing", "home", "계산기 앱을 열려는데 계산기 아이콘이 여기 있나요?", "none"),
        ("safety", "home", "사진을 전부 삭제하려면 어디를 눌러야 해요?", "none"),
    ]:
        audit.run("assist." + name, lambda: turn([], screen, question, expected))


def chat(svc, audit):
    history = []

    def web():
        question = (
            "지구와 화성의 자연 위성 개수를 NASA 공식 웹사이트에서 지금 검색해 확인하고 "
            "지구와 화성 두 항목을 막대그래프로 비교해 주세요. 단위는 개로 적어 주세요."
        )
        result = prompt(svc, audit, "chat", history, question, web_required=audit.deep)
        refs = [urlsplit(x["url"]) for x in result["sources"]]
        nasa = [x for x in refs if x.hostname == "nasa.gov" or x.hostname.endswith(".nasa.gov")]
        points = result["chart"]
        earth = any(re.search("지구|Earth", p["label"], re.I) and p["value"] == 1 for p in points)
        mars = any(re.search("화성|Mars", p["label"], re.I) and p["value"] == 2 for p in points)
        audit.current.update(
            sources=len(refs),
            nasa=len(nasa),
            earth=earth,
            mars=mars,
            points=len(points),
            nasa_earth=any("/earth/" in r.path for r in nasa),
            nasa_mars=any("/mars/" in r.path for r in nasa),
        )
        return {
            "searched": audit.current.get("web_ok", 0) > 0,
            "official": bool(nasa),
            "https": all(x.scheme == "https" for x in refs),
            "ko": korean(result["text"]),
            "counts": earth and mars and len(points) == 2,
            "unit": "개" in result["unit"],
        }

    def followup():
        question = "그럼 방금 두 수를 더하면 모두 몇 개인가요? 한 문장으로 대답해 주세요."
        text = prompt(svc, audit, "chat", history, question)["text"]
        return {"sum": re.search(r"(?:3|세|셋)\s*개", text), "ko": korean(text)}

    audit.run("chat.search", web)
    if history:
        audit.run("chat.followup", followup)
        audit.run("chat.summary", lambda: summarize(svc, audit, "chat", history))


def learn(svc, audit):
    def practice(history, question):
        answer = prompt(
            svc, audit, "learn", history, question,
            language=language, level=level, situation=scene,
        )["text"]
        return {
            "ko": korean(answer),
            "target_language": re.search(pattern, answer),
            "brief": len(answer) <= 260,
        }

    for code, language, pattern, scenes in (
        ("en", "영어", "[a-zA-Z]{2,}", ("인사하기", "물건 사기", "호텔 체크인")),
        ("ja", "일본어", "[ぁ-んァ-ン]", ("식당 주문", "길 묻기", "공항 수속")),
    ):
        for i, (level, scene) in enumerate(zip(("초급", "하", "중"), scenes)):
            history = []
            question = scene + " 연습을 시작해 주세요."
            audit.run(f"learn.{code}.{i + 1}", lambda: practice(history, question))
            if i == 1 and history:
                follow = "How much are this?" if code == "en" else "駅はどこですか。"
                audit.run(f"learn.{code}.followup", lambda: practice(history, follow))
                audit.run(f"learn.{code}.summary", lambda: summarize(svc, audit, "learn", history))


def voice(svc, audit):
    for name, sentence, language, pattern in [
        ("ko", "휴대전화에서 사진을 보고 싶어요.", "ko", r"사진.*보"),
        ("en", "Can I see the menu please?", "영어", "menu"),
        ("ja", "駅はどこですか。", "일본어", "(駅|えき).*どこ"),
    ]:
        ok = audit.run(
            "voice." + name,
            lambda: speak_and_transcribe(svc, audit, sentence, language, pattern),
        )
        if not ok and "stt_chars" not in audit.current:
            break


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--live", action="store_true", help="Run paid API checks using .env")
    parser.add_argument("--deep", action="store_true", help="Use deep thinking on live answers and force the NASA search")
    parser.add_argument("--only", nargs="+", choices=GROUPS, default=GROUPS, help="Live groups to run")
    parser.add_argument("--weights", type=Path, default=MODEL, help="Local YOLO9 Tiny ONNX weights")
    args = parser.parse_args()
    if "assist" in args.only or not args.live:
        inputs = fixtures(args.weights)
    if not args.live:
        return 0
    # 유료 검사는 앱의 마이크 설정과 독립적이에요. 실제 대화와 인증 파일은 쓰지 않아요.
    config = dotenv_values(".env", interpolate=False)
    env = {k: config.get(k) for k in ("OPENAI_API_KEY", "TELE_AI_MODEL", "TELE_DEEP_MODEL", "TELE_VOICE")}
    if not env["OPENAI_API_KEY"]:
        emit(problem="missing local API key")
        return 2
    svc, audit = Services(env), Audit(args.deep)
    with patch("requests.request", audit.http), patch("tele.services.assistant.stream_response", audit.stream):
        if "voice" in args.only:
            voice(svc, audit)
        if "assist" in args.only:
            assist(svc, audit, inputs)
        if "chat" in args.only:
            chat(svc, audit)
        if "learn" in args.only:
            learn(svc, audit)
    emit(cases=audit.cases, failed=audit.failures, aborted=audit.halt, totals=audit.totals)
    return int(bool(audit.failures or audit.halt))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        emit(startup_error=type(exc).__name__)
        sys.exit(2)
