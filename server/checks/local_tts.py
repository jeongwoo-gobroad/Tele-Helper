"""Measure local synthesis with public test sentences, without a mic, speaker or API key."""

import argparse
import csv
import time
from pathlib import Path

import numpy as np
from tele.services.local_tts import PRESETS, SAMPLE_RATE
from tele.services.voice import Voice, _wav
from tqdm import tqdm

SAMPLES = {
    "ko": "화면 아래에 있는 설정을 눌러 주세요.",
    "ja": "今日は何を食べたいですか？",
    "en": "Could you tell me where the nearest subway station is?",
}
EXTRA = {
    "ko-wifi": "Wi-Fi를 켜고 집에서 쓰는 이름을 찾아보세요.",
    "ko-time": "오후 3시에 다시 알려 주세요.",
    "ko-price": "가격은 12,500원입니다.",
    "ja-time": "明日は何時に出発しますか。",
    "ja-talk": "一緒に日本語で話しましょう。",
    "ja-train": "東京駅までの切符をください。",
    "en-water": "Can I have a glass of water, please?",
    "en-talk": "Let's practice English together.",
    "en-price": "How much is a ticket to New York?",
    "study": "Where is the station?\n역은 어디예요?",
    "review": "잘 말씀하셨어요.\n明日は晴れですか。\n내일은 맑을까요?",
}


def benchmark(folder=None, full=False):
    if folder:
        folder.mkdir(parents=True, exist_ok=False)
    device = Voice({"TELE_LOCAL_AUDIO_TEST": "1", "TELE_MOCK_AUDIO": "1"})
    cases = [(voice, lang, text, 100) for voice in (PRESETS if full else ["seoyeon"])
             for lang, text in SAMPLES.items()]
    if full:
        cases.extend(("seoyeon", key, text, 100) for key, text in EXTRA.items())
        cases.extend(("seoyeon", lang, text, speed) for lang, text in SAMPLES.items() for speed in (70, 130))
    rows = []
    for voice, key, text, speed in tqdm(cases, desc="음성 합성 검사", unit="건"):
        started = time.monotonic()
        device.speak(text, ai_voice=voice, ai_speed=speed)
        elapsed = time.monotonic() - started
        pcm = device.last_pcm
        samples = np.frombuffer(pcm, dtype="<i2").astype(float) / 32768
        seconds = len(samples) / SAMPLE_RATE
        rms = float(np.sqrt(np.mean(samples ** 2))) if len(samples) else 0
        name = f"{key}-{voice}-{speed}"
        if not (0.4 < seconds < 30 and 0.005 < rms < 0.5 and np.max(abs(samples)) < 1):
            raise ValueError(f"Invalid waveform for {name}")
        rows.append({"name": name, "synthesis": round(elapsed, 3), "audio": round(seconds, 3),
                     "rtf": round(elapsed / seconds, 3), "rms": round(rms, 4)})
        if folder:
            (folder / f"{name}.wav").write_bytes(_wav(pcm, SAMPLE_RATE))
    if folder:
        with (folder / "results.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
    if full:
        times = {row["name"]: row["audio"] for row in rows}
        for lang in SAMPLES:
            if not times[f"{lang}-seoyeon-70"] > times[f"{lang}-seoyeon-100"] > times[f"{lang}-seoyeon-130"]:
                raise ValueError(f"Unexpected speech rate for {lang}")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", type=Path, help="New private output folder for WAV files and CSV")
    parser.add_argument("--full", action="store_true", help="All presets, mixed languages and speed limits")
    args = parser.parse_args()
    benchmark(args.save, args.full)
