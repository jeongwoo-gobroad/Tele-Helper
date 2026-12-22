"""NetworkManager operations. Call from the network worker, never the Qt thread."""

import re
import time
from contextlib import suppress
from dataclasses import dataclass

NM = "org.freedesktop.NetworkManager"
ROOT = "/org/freedesktop/NetworkManager"
PROPERTIES = "org.freedesktop.DBus.Properties"
DEVICE = NM + ".Device"
RADIO = DEVICE + ".Wireless"
AP = NM + ".AccessPoint"
ACTIVE = NM + ".Connection.Active"
PROFILE = NM + ".Settings.Connection"
WIRELESS = "802-11-wireless"
SECURITY = WIRELESS + "-security"
UNAVAILABLE = "와이파이 상태를 확인할 수 없어요. 잠시 후 다시 시도해 주세요."
FAILED = "연결하지 못했어요. 와이파이 이름과 비밀번호를 확인해 주세요."


class WifiError(RuntimeError):
    pass


@dataclass(frozen=True)
class Status:
    state: str
    ssid: str = ""
    strength: int = 0
    wired: bool = False


@dataclass(frozen=True)
class Network:
    ssid: str
    strength: int
    security: str
    active: bool = False
    saved: bool = False


def validate_password(network, password):
    if network.security not in ("open", "wpa2", "wpa3"):
        raise WifiError("이 방식의 와이파이는 지원하지 않아요.")
    if network.security == "open":
        if password:
            raise WifiError("비밀번호가 없는 와이파이예요. 이름을 다시 확인해 주세요.")
        return
    if not password and network.saved:
        return
    if not password or not password.isprintable():
        raise WifiError("공유기에 적힌 와이파이 비밀번호를 입력해 주세요.")
    if network.security == "wpa2" and len(password) < 8:
        raise WifiError("비밀번호를 8자 이상 입력해 주세요.")
    if network.security == "wpa2" and not re.fullmatch(r"[ -~]{8,63}|[a-fA-F0-9]{64}", password):
        raise WifiError("비밀번호는 영문, 숫자, 기호로 8~63자 또는 16진수 64자를 입력해 주세요.")


class _Bus:
    def __init__(self):
        try:
            from gi.repository import Gio, GLib
        except ImportError:
            raise WifiError(UNAVAILABLE) from None
        self.variant = GLib.Variant
        self.gio = Gio
        self.error = GLib.Error
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        except GLib.Error:
            raise WifiError(UNAVAILABLE) from None

    def call(self, path, interface, method, signature="", *args, raw=False):
        # 비밀번호는 명령행이나 파일을 거치지 않고 시스템 버스로만 보내요.
        try:
            params = self.variant(signature, args) if signature else None
            result = self.bus.call_sync(NM, path, interface, method, params, None,
                                        self.gio.DBusCallFlags.NONE, 3000, None)
            return result if raw else result.unpack()
        except self.error as exc:
            name = self.gio.DBusError.get_remote_error(exc) or ""
            if name.endswith(("PermissionDenied", "AccessDenied", "NotAuthorized")):
                raise WifiError("기기에서 와이파이를 바꿀 권한이 없어요. 가족에게 알려 주세요.") from None
            if name.endswith(("UnknownObject", "UnknownMethod", "UnknownConnection")):
                raise _Gone(FAILED) from None
            raise WifiError(UNAVAILABLE) from None

    def get(self, path, interface, key):
        return self.call(path, PROPERTIES, "Get", "(ss)", interface, key)[0]

    def properties(self, path, interface):
        return self.call(path, PROPERTIES, "GetAll", "(s)", interface)[0]


class _Gone(WifiError):
    """An access point or activation object disappeared between reads."""


def _ssid(raw):
    try:
        text = bytes(raw).decode("utf-8")
    except UnicodeDecodeError:
        return ""
    return text if text.isprintable() and text.strip() else ""


def _security(ap):
    rsn = ap["RsnFlags"]
    if rsn & 0x100:
        return "wpa2"  # 혼합망에서는 wpa-psk로 WPA2와 WPA3를 모두 허용해요.
    if rsn & 0x400:
        return "wpa3"
    if not rsn and not ap["WpaFlags"] and not ap["Flags"] & 1:
        return "open"
    return "unsupported"


def _device(bus):
    devices = []
    wired = False
    for path in bus.get(ROOT, NM, "Devices"):
        with suppress(_Gone):
            info = bus.properties(path, DEVICE)
            if info["DeviceType"] == 1 and info["State"] == 100:
                wired = True
            if info["DeviceType"] == 2 and info["Managed"]:
                devices.append((info["State"] == 100, path))
    if not devices or not bus.get(ROOT, NM, "WirelessHardwareEnabled"):
        return None, Status("unavailable", wired=wired)
    if not bus.get(ROOT, NM, "WirelessEnabled"):
        return None, Status("disabled", wired=wired)
    connected, path = max(devices)
    if connected:
        active = bus.get(path, RADIO, "ActiveAccessPoint")
        if active != "/":
            ap = bus.properties(active, AP)
            return path, Status("connected", _ssid(ap["Ssid"]), ap["Strength"], wired)
    return path, Status("disconnected", wired=wired)


def _profiles(bus, device):
    saved = {}
    for path in bus.get(device, DEVICE, "AvailableConnections"):
        with suppress(_Gone):
            if bus.get(path, PROFILE, "Flags") & 4:
                continue
            profile, = bus.call(path, PROFILE, "GetSettings")
            name = _ssid(profile.get(WIRELESS, {}).get("ssid", b""))
            method = profile.get(SECURITY, {}).get("key-mgmt")
            kind = {None: "open", "wpa-psk": "wpa2", "sae": "wpa3"}.get(method)
            if name and kind:
                stamp = profile["connection"].get("timestamp", 0)
                saved[name, kind] = max((stamp, path), saved.get((name, kind), (0, "")))
    return saved


def _networks(bus, device):
    saved = _profiles(bus, device)
    active = bus.get(device, RADIO, "ActiveAccessPoint")
    choices = {}
    for path in bus.get(device, RADIO, "AccessPoints"):
        with suppress(_Gone):
            ap = bus.properties(path, AP)
            name = _ssid(ap["Ssid"])
            if not name or ap["Mode"] != 2:
                continue
            security = _security(ap)
            key = name, security
            stamp, profile = saved.get(key, (0, ""))
            if not profile and ap["RsnFlags"] & 0x400:
                # 혼합망에 저장된 SAE 전용 프로필도 재사용할 수 있어요.
                fallback = "wpa3" if security == "wpa2" else "wpa2"
                stamp, profile = saved.get((name, fallback), (0, ""))
            # 한 번도 연결되지 않은 프로필은 이름만 등록돼 있을 수 있어요.
            known = bool(profile and (stamp or path == active or security == "open"))
            row = Network(name, ap["Strength"], security, path == active, known)
            if key in choices:
                old = choices[key][0]
                if (old.active, old.strength) >= (row.active, row.strength):
                    continue
            choices[key] = row, path, profile
    return choices


def _new_profile(variant, network, password):
    settings = {
        "connection": {
            "type": variant("s", WIRELESS),
            "id": variant("s", network.ssid),
            "autoconnect": variant("b", network.security != "open"),
        },
        WIRELESS: {"ssid": variant("ay", network.ssid.encode("utf-8"))},
    }
    if network.security != "open":
        settings[SECURITY] = {
            "key-mgmt": variant("s", "sae" if network.security == "wpa3" else "wpa-psk"),
            "proto": variant("as", ["rsn"]),
            "psk": variant("s", password),
        }
    return settings


def _replacement(bus, saved, network, password):
    info = bus.properties(saved, PROFILE)
    version = info.get("VersionId")
    if info["Flags"] or not version:
        raise WifiError("이 와이파이의 저장 설정을 바꿀 수 없어요. 가족에게 알려 주세요.")
    # GetSettings는 암호를 돌려주지 않아요. 주소와 DNS 등 원래 값의 D-Bus 자료형을 유지해요.
    original = bus.call(saved, PROFILE, "GetSettings", raw=True).get_child_value(0)
    values = original.unpack()
    security = values.get(SECURITY, {})
    if (_ssid(values.get(WIRELESS, {}).get("ssid", b"")) != network.ssid
            or security.get("key-mgmt") not in ("wpa-psk", "sae") or security.get("psk-flags")
            or "802-1x" in values):
        raise WifiError("기기에 저장된 설정을 확인할 수 없어요. 목록을 다시 확인해 주세요.")
    settings = {}
    for name, fields in values.items():
        section = original.lookup_value(name, None)
        settings[name] = {field: section.lookup_value(field, None) for field in fields}
    settings[SECURITY]["psk"] = bus.variant("s", password)
    return settings, {"version-id": bus.variant("t", version)}


def _wait_for_connection(bus, device, active, seconds):
    deadline = time.monotonic() + seconds
    auth_since = None
    while time.monotonic() < deadline:
        state = bus.get(active, ACTIVE, "State")
        if state == 2:
            return
        if state > 2:
            break
        info = bus.properties(device, DEVICE)
        if info["ActiveConnection"] == active and info["State"] == 60:
            # 저장된 암호를 가져올 때도 잠깐 이 상태예요. 인증 거절이면 바로 멈춰요.
            auth_since = auth_since or time.monotonic()
            if info["StateReason"][1] in (7, 8) or time.monotonic() - auth_since > 1.5:
                break
        else:
            auth_since = None
        time.sleep(0.15)
    raise WifiError(FAILED)


class Wifi:
    def status(self):
        try:
            return _device(_Bus())[1]
        except WifiError:
            return Status("unavailable")

    def enable(self):
        bus = _Bus()
        _, status = _device(bus)
        if status.state == "disabled":
            bus.call(ROOT, PROPERTIES, "Set", "(ssv)", NM, "WirelessEnabled", bus.variant("b", True))
            for _ in range(12):
                time.sleep(0.25)
                device, status = _device(bus)
                if device and bus.get(device, DEVICE, "State") >= 30:
                    return status
            raise WifiError("와이파이를 켜지 못했어요. 잠시 후 다시 시도해 주세요.")
        if status.state == "unavailable":
            raise WifiError(UNAVAILABLE)
        return status

    def scan(self):
        bus = _Bus()
        device, status = _device(bus)
        if status.state == "disabled":
            raise WifiError("먼저 와이파이를 켜 주세요.")
        if not device:
            raise WifiError(UNAVAILABLE)
        last = bus.get(device, RADIO, "LastScan")
        try:
            bus.call(device, RADIO, "RequestScan", "(a{sv})", {})
        except WifiError:
            # 방금 검색한 뒤에는 새 요청이 제한되므로 기존 목록을 사용해요.
            if last < 0:
                raise
        else:
            deadline = time.monotonic() + 6
            while time.monotonic() < deadline and bus.get(device, RADIO, "LastScan") == last:
                time.sleep(0.3)
        rows = [row for row, _, _ in _networks(bus, device).values()]
        return sorted(rows, key=lambda row: (not row.active, -row.strength, row.ssid))

    def connect(self, network, password=""):
        validate_password(network, password)
        bus = _Bus()
        device, status = _device(bus)
        if not device:
            raise WifiError(UNAVAILABLE)
        choices = _networks(bus, device)
        found = choices.get((network.ssid, network.security))
        if not found:
            raise WifiError("와이파이가 보이지 않아요. 목록을 다시 확인해 주세요.")
        row, ap, saved = found
        if row.active and status.state == "connected":
            if status.ssid != row.ssid:
                raise WifiError("와이파이 연결이 바뀌었어요. 목록을 다시 확인해 주세요.")
            if password:
                raise WifiError("이미 연결된 와이파이예요. 새 비밀번호는 저장하지 않았어요.")
            return status
        validate_password(row, password)
        previous = None
        if status.state == "connected":
            old = bus.get(device, DEVICE, "ActiveConnection")
            previous = bus.get(old, ACTIVE, "Connection")
            if bus.get(previous, PROFILE, "Flags") & 4:
                previous = next((path for item, _, path in choices.values() if item.active and path), None)
        trial = active = None
        try:
            if saved and not password:
                active, = bus.call(ROOT, NM, "ActivateConnection", "(ooo)", saved, device, ap)
            else:
                # 연결을 확인하기 전에는 새 비밀번호를 디스크에 저장하지 않아요.
                if saved:
                    updated, guard = _replacement(bus, saved, row, password)
                    settings = {**updated, "connection": updated["connection"].copy()}
                    for key in ("uuid", "timestamp"):
                        settings["connection"].pop(key, None)
                else:
                    settings = _new_profile(bus.variant, row, password)
                options = {"persist": bus.variant("s", "volatile")}
                trial, active, _ = bus.call(ROOT, NM, "AddAndActivateConnection2",
                                            "(a{sa{sv}}ooa{sv})", settings, device, ap, options)
            _wait_for_connection(bus, device, active, 32)
            current, result = _device(bus)
            if (current != device or result.state != "connected" or result.ssid != row.ssid
                    or bus.get(device, DEVICE, "ActiveConnection") != active):
                raise WifiError(FAILED)
            if trial and saved:
                # 성공한 암호만 기존 프로필에 넣어요. 임시 연결은 끊기면 사라져요.
                bus.call(saved, PROFILE, "Update2", "(a{sa{sv}}ua{sv})", updated, 1, guard)
            elif trial:
                bus.call(trial, PROFILE, "Update2", "(a{sa{sv}}ua{sv})", {}, 1, {})
            return result
        except WifiError:
            if active:
                with suppress(WifiError):
                    bus.call(ROOT, NM, "DeactivateConnection", "(o)", active)
                if previous:
                    try:
                        restored, = bus.call(ROOT, NM, "ActivateConnection", "(ooo)", previous, device, "/")
                        _wait_for_connection(bus, device, restored, 20)
                    except WifiError:
                        raise WifiError("이전 와이파이로 돌아가지 못했어요. 목록에서 다시 선택해 주세요.") from None
            raise
