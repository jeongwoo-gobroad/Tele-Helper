"""On-device Kitten TTS 2 Mini inference. Only the installer accesses the network."""

import json
import re
import subprocess
import unicodedata
from pathlib import Path

import numpy as np

MODEL_DIR = Path(__file__).resolve().parents[2] / "models" / "kitten-2-mini"
PRESETS = {
    "seoyeon": {"ko": "seoyeon", "ja": "yuki", "en": "grace"},
    "minjun": {"ko": "minjun", "ja": "haruto", "en": "danny"},
    "jihoon": {"ko": "jihoon", "ja": "haruto", "en": "max"},
}
SAMPLE_RATE = 24000
_SCRIPTS = re.compile(r"(?P<ko>[가-힣])|(?P<ja>[ぁ-ヿ一-鿿々])|(?P<en>[a-zA-Z])")
_KO_TERMS = {
    "wi-fi": "와이파이", "wifi": "와이파이", "ai": "에이아이", "qr": "큐알",
    "usb": "유에스비", "bluetooth": "블루투스", "ok": "오케이", "sms": "문자",
}
_TERMS = re.compile(r"(?<![a-z])(" + "|".join(_KO_TERMS) + r")(?![a-z])", re.IGNORECASE)
_HOURS = ("", "한", "두", "세", "네", "다섯", "여섯", "일곱", "여덟", "아홉", "열", "열한", "열두")
_IPA = {
    "a^ɪ": "I", "a^ʊ": "W", "e^ɪ": "A", "o^ʊ": "O", "ɔ^ɪ": "Y",
    "d^ʒ": "ʤ", "t^ʃ": "ʧ", "t^s": "ʦ", "d^z": "ʣ", "s^s": "S",
    "ɫ": "l", "ɭ": "l", "ε": "ɛ", "g": "ɡ", "^": "",
}


def passages(text):
    # 한 줄에 외국어 예문과 한국어 뜻이 섞여도 각 언어의 발음으로 읽어요.
    for line in unicodedata.normalize("NFKC", text).splitlines():
        line = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", line.strip())
        if re.search("[가-힣]", line):
            line = _TERMS.sub(lambda m: _KO_TERMS[m[0].lower()], line)
            line = re.sub(r"(?<!\d)(1[012]|[1-9])\s*시(?!간)", lambda m: _HOURS[int(m[1])] + " 시", line)
        start, language = 0, None
        for match in _SCRIPTS.finditer(line):
            if language and match.lastgroup != language:
                yield language, line[start:match.start()].strip()
                start = match.start()
            language = match.lastgroup
        if language or re.search(r"\d", line):
            yield language or "ko", line[start:].strip()


def _espeak(text, locale):
    # 문장은 인자로 노출하지 않고, 음소 표기나 태그도 해석되지 않게 해요.
    result = subprocess.run(
        ["espeak-ng", "-q", "--ipa", "--tie=^", "-v", locale, "--stdin"],
        input=re.sub(r"[\[\]<>]", " ", text), encoding="utf-8", capture_output=True,
        check=True, timeout=3,
    )
    phones = re.sub(r"\([a-z-]+\)", "", result.stdout).strip()
    for source, target in _IPA.items():
        phones = phones.replace(source, target)
    if locale == "en-us":
        phones = phones.replace("ɾ", "T").replace("ː", "")
    return " ".join(phones.split())


def _chunks(phones, limit=130):
    # 첫 문장이 짧으면 준비되는 대로 재생하고, 긴 문장도 모델 입력 한도 안에 둬요.
    while len(phones) > limit:
        cut = phones.rfind(" ", limit // 2, limit + 1)
        if cut < 0:
            cut = limit
        yield phones[:cut]
        phones = phones[cut:].lstrip()
    if phones:
        yield phones


class LocalSpeech:
    def __init__(self, root=MODEL_DIR):
        import onnxruntime as ort

        self.root = root
        self.vocab = json.loads((root / "vocab.json").read_text("utf-8"))
        self.packs = {}
        self.japanese = self.english = None
        options = ort.SessionOptions()
        # 네 코어를 계속 쓰면 발열이 커져서 화면과 카메라에 한 코어 분량을 남겨요.
        options.intra_op_num_threads = 3
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.session = ort.InferenceSession(str(root / "kitten_tts_2_mini.onnx"), options,
                                            providers=["CPUExecutionProvider"])
        self.running = None

    def cancel(self):
        running = self.running
        if running is not None:
            running.terminate = True

    def _load_english(self):
        if self.english is None:
            self.english = json.loads((self.root / "g2p/cmu_misaki_us.json").read_text("utf-8"))

    def _load_japanese(self):
        if self.japanese is None:
            from misaki.ja import JAG2P

            self.japanese = JAG2P()

    def _load_pack(self, language):
        if language not in self.packs:
            with np.load(self.root / f"voices_{language}.npz", allow_pickle=False) as pack:
                names = {preset[language] for preset in PRESETS.values()}
                self.packs[language] = {name: pack[name] for name in names}

    def preload(self):
        # 답변이나 예문을 합성하지 않고 무거운 파일만 미리 열어 둬요.
        for language in ("ko", "ja", "en"):
            self._load_pack(language)
        self._load_english()
        self._load_japanese()

    def _english(self, text):
        self._load_english()
        parts = re.findall(r"[a-z]+(?:'[a-z]+)*|\d+(?:\.\d+)?%?", text.lower().replace("’", "'"))
        return " ".join(self.english.get(word) or _espeak(word, "en-us") for word in parts)

    def _phonemes(self, language, sentence):
        if language == "ja":
            self._load_japanese()
            sentence = re.sub("何(?=[をがに])", "なに", sentence)
            sentence = re.sub("何時(?!も|か|代)", "なんじ", sentence).replace("日本語", "にほんご")
            return self.japanese(sentence)
        parts = []
        for part in re.split(r"([,;:!?…]|(?<!\d)\.|\.(?!\d))", sentence):
            if part.strip():
                if part in ",;:!?….":
                    parts.append(part)
                else:
                    phones = self._english(part) if language == "en" else _espeak(part, "ko")
                    parts.append(" " + phones)
        return "".join(parts).strip()

    def _infer(self, phones, language, speaker, speed, cancelled):
        import onnxruntime as ort

        self._load_pack(language)
        # Mini는 입력 길이마다 다른 화자 벡터를 쓰며 끝에 쉼과 경계 토큰을 붙여요.
        tokens = [0, *(self.vocab[p] for p in phones), 10, 0]
        style = self.packs[language][speaker]
        index = min(len(tokens), len(style)) - 1
        inputs = {"input_ids": np.array([tokens], dtype=np.int64),
                  "style": style[index:index + 1], "speed": np.array([speed / 100], dtype=np.float32)}
        self.running = ort.RunOptions()
        try:
            if cancelled.is_set():
                return b""
            wave, duration = self.session.run(None, inputs, self.running)
        finally:
            self.running = None
        frame = round(len(wave) / max(1, int(duration.sum())))
        end = len(wave) - max(0, int(duration[-1]) - 1) * frame
        wave = wave[:end]
        if not len(wave) or not np.isfinite(wave).all() or np.max(abs(wave)) < 1e-4:
            raise ValueError("Empty voice output")
        # 목소리마다 녹음 크기가 달라, 사용자 음량을 적용하기 전에 편차를 줄여요.
        gain = min(4.0, 0.09 / max(float(np.sqrt(np.mean(wave ** 2))), 1e-5), 0.96 / np.max(abs(wave)))
        return np.rint(wave * (gain * 32767)).astype("<i2").tobytes()

    def synthesize(self, text, voice, speed, cancelled):
        for language, segment in passages(text):
            for sentence in re.split(r"(?<=[。！？])|(?<=[.?!])\s+", segment):
                if cancelled.is_set():
                    return
                if not sentence.strip():
                    continue
                raw = self._phonemes(language, sentence)
                phones = "".join(c for c in raw if c in self.vocab).strip()
                for chunk in _chunks(phones):
                    if any(c.isalpha() for c in chunk):
                        yield self._infer(chunk, language, PRESETS[voice][language], speed, cancelled)
