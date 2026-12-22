"""Private startup preference for the last trusted Wi-Fi network."""

import json
import os
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from .wifi import WifiError


@dataclass(frozen=True)
class Preference:
    ssid: str
    security: str
    password: str = field(default="", repr=False)

    def matches(self, network):
        return (network.ssid, network.security) == (self.ssid, self.security)


class WifiStore:
    def __init__(self, state, config):
        self.file = state / "wifi.enc"
        self.key = config / "wifi.key"

    @staticmethod
    def _write(path, content):
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        # 쓰는 중에 전원이 꺼져도 이전 설정을 남겨 둬요.
        fd, name = tempfile.mkstemp(dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())
            os.replace(name, path)
        finally:
            Path(name).unlink(missing_ok=True)

    def load(self):
        if not self.file.exists():
            return None
        try:
            raw = Fernet(self.key.read_bytes()).decrypt(self.file.read_bytes())
            entry = Preference(**json.loads(raw))
            if entry.security not in ("wpa2", "wpa3"):
                raise ValueError
            return entry
        except (OSError, InvalidToken, TypeError, ValueError):
            raise WifiError("자동 연결 설정을 읽지 못했어요. 와이파이를 다시 골라 주세요.") from None

    def save(self, network, password):
        if network.security not in ("wpa2", "wpa3"):
            return
        try:
            if not self.key.exists():
                self._write(self.key, Fernet.generate_key())
            data = json.dumps({"ssid": network.ssid, "security": network.security, "password": password}).encode()
            self._write(self.file, Fernet(self.key.read_bytes()).encrypt(data))
        except (OSError, ValueError):
            raise WifiError("와이파이는 연결됐지만 자동 연결 설정을 저장하지 못했어요.") from None

    def forget(self):
        try:
            self.file.unlink(missing_ok=True)
        except OSError:
            raise WifiError("자동 연결 설정을 지우지 못했어요.") from None


class SavedWifi:
    """Only the network worker reads secrets. The UI sees a name and security type."""

    def __init__(self, wifi, store):
        self.wifi = wifi
        self.store = store
        self.preferred = None

    def status(self):
        return self.wifi.status()

    def enable(self):
        return self.wifi.enable()

    def scan(self):
        return self.wifi.scan()

    def forget(self):
        self.store.forget()
        self.preferred = None

    def connect(self, network, password=""):
        saved = self.preferred and self.preferred.matches(network)
        if saved and not password:
            entry = self.store.load()
            if not network.saved and entry and entry.matches(network):
                password = entry.password
        status = self.wifi.connect(network, password)
        if network.security in ("wpa2", "wpa3") and (not saved or password):
            self.store.save(network, password)
            self.preferred = Preference(network.ssid, network.security)
        return status

    def startup(self):
        entry = self.store.load()
        if not entry:
            return self.status()
        self.preferred = Preference(entry.ssid, entry.security)
        # 부팅 직후에는 무선 장치나 주변 망이 아직 준비되지 않았을 수 있어요.
        for attempt in range(3):
            if attempt:
                time.sleep(2)
            status = self.status()
            if status.state == "disabled":
                return status
            if status.state == "unavailable":
                continue
            try:
                rows = self.scan()
            except WifiError:
                continue
            for network in rows:
                if not entry.matches(network):
                    continue
                if network.active:
                    return self.status()
                # 이전 시스템 프로필에서는 암호를 꺼내지 않고 그 프로필을 써요.
                if network.saved or entry.password:
                    return self.wifi.connect(network, "" if network.saved else entry.password)
                raise WifiError("저장된 비밀번호가 없어요. 와이파이를 다시 선택해 주세요.")
        return self.status()
