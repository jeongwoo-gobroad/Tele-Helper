"""Select the two ends of one USB sound card on the user's PipeWire graph."""

import json
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path


def alsa_duplex_present(root=Path("/sys/class/sound")):
    # 기본 ALSA 경로에서는 녹음·재생 장치를 열지 않고 같은 카드에 두 방향이 있는지만 확인해요.
    try:
        return any((card / "device").exists() and any(card.glob("pcmC*D*c")) and
                   any(card.glob("pcmC*D*p")) for card in root.glob("card[0-9]*"))
    except OSError:
        return False


@dataclass(frozen=True)
class Headset:
    source: int | None = None
    sink: int | None = None

    @property
    def connected(self):
        return bool(self.source and self.sink)

    @property
    def status(self):
        output = "연결됨" if self.sink else "미연결"
        mic = "연결됨" if self.source else "미연결"
        return f"USB 이어폰 {output}   ·   마이크 {mic}"


def audio_command(program, rate, serial):
    if type(serial) is not int or serial <= 0:
        raise ValueError("Missing PipeWire target")
    # 뽑힌 이어폰 대신 다른 마이크나 스피커가 선택되지 않게 해요.
    return [
        {"arecord": "pw-record", "aplay": "pw-play"}[program],
        "--target", str(serial), "--raw", "--rate", str(rate),
        "--channels", "1", "--format", "s16", "--latency", "20ms",
        "--properties", ("{ node.dont-fallback=true node.dont-reconnect=true "
                         "node.dont-move=true node.follow-default-target=false }"), "-",
    ]


def _is_usb(props):
    return props.get("device.api") == "alsa" and (
        props.get("device.bus") == "usb" or "-usb-" in props.get("device.bus-path", "")
        or props.get("alsa.driver_name") == "snd_usb_audio"
    )


def _duplex(params):
    active = next(iter(params.get("Profile", [])), {})
    if active.get("name") in (None, "off", "pro-audio"):
        return None
    eligible = []
    for profile in params.get("EnumProfile", []):
        if profile.get("available") == "no" or profile.get("name") == "pro-audio":
            continue
        kinds = {row[0] for row in profile.get("classes", []) if isinstance(row, list) and row}
        if {"Audio/Sink", "Audio/Source"} <= kinds:
            if profile["index"] == active["index"]:
                return None
            eligible.append(profile)
    if eligible:
        return max(eligible, key=lambda p: p.get("priority", 0))["index"]
    return None


def _select(graph, previous):
    cards, nodes = {}, {}
    for obj in graph:
        info = obj.get("info") or {}
        props = info.get("props") or {}
        kind = props.get("media.class")
        if kind == "Audio/Device" and _is_usb(props):
            cards[obj["id"]] = (int(props["object.serial"]), info.get("params", {}))
        elif kind in ("Audio/Source", "Audio/Sink") and "device.id" in props and not props.get("node.virtual"):
            serial = int(props["object.serial"])
            if serial > 0 and info.get("state") != "error":
                nodes.setdefault(int(props["device.id"]), {}).setdefault(kind, (serial, obj["id"]))

    # 캡처와 재생을 서로 다른 USB 장치에서 가져오지 않아요.
    def score(card):
        ports = nodes.get(card, {})
        return (len(ports), cards[card][0] == previous, "Audio/Sink" in ports, -card)

    if not cards:
        return None, None, {}, None
    card = max(cards, key=score)
    serial, params = cards[card]
    ports = nodes.get(card, {})
    profile = _duplex(params) if len(ports) == 1 else None
    return card, serial, ports, profile


def _wpctl(*args):
    subprocess.run(["wpctl", *map(str, args)], timeout=2, check=True, capture_output=True)


class UsbAudio:
    def __init__(self):
        self.current = Headset()
        self.discovering = True
        self.probe_failed_at = None
        self.status = "USB 이어폰과 마이크를 확인하고 있어요."
        self._card = self._attempt = None
        self._levels = {}

    def refresh(self, preferences):
        """Called by one worker. Only immutable snapshots reach the audio paths."""
        try:
            raw = subprocess.check_output(["pw-dump"], timeout=3, stderr=subprocess.DEVNULL)
            self._update(json.loads(raw), preferences)
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError):
            if self.probe_failed_at is None:
                self.probe_failed_at = time.monotonic()
            self.discovering = True
            self.current = Headset()
            self._levels.clear()
            self.status = "소리 장치를 확인하지 못했어요. 연결을 확인해 주세요."

    def _update(self, graph, preferences):
        card, serial, ports, profile = _select(graph, self._card)
        if serial != self._card:
            self._card = serial
            self._attempt = None
            self._levels.clear()
        if profile is not None and self._attempt != profile:
            # 출력 전용으로 열린 경우 같은 카드에 있는 양방향 설정을 한 번만 시도해요.
            self._attempt = profile
            self.probe_failed_at = None
            self.discovering = True
            self.current = Headset()
            self.status = "이어폰과 마이크를 함께 연결하고 있어요."
            _wpctl("set-profile", card, profile)
            return

        device = Headset(source=ports.get("Audio/Source", (None,))[0],
                         sink=ports.get("Audio/Sink", (None,))[0])
        warning = False
        for kind, key in (("Audio/Source", "gain"), ("Audio/Sink", "volume")):
            if kind not in ports:
                self._levels.pop(key, None)
                continue
            target, node = ports[kind]
            level = preferences[key]
            if self._levels.get(key) != (target, level):
                try:
                    _wpctl("set-volume", node, level / 100)
                except (OSError, subprocess.SubprocessError):
                    warning = True
                else:
                    self._levels[key] = (target, level)
        self.current = device
        self.probe_failed_at = None
        self.discovering = False
        self.status = "소리 크기를 조절하지 못했어요." if warning else device.status
