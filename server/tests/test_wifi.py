import unittest
from unittest.mock import Mock, patch

from tele import wifi
from tele.wifi import Network, Status, Wifi, WifiError, validate_password


def access_point(name, strength, rsn=0x100, privacy=1):
    return {"Ssid": name.encode(), "Mode": 2, "Strength": strength,
            "Flags": privacy, "RsnFlags": rsn, "WpaFlags": 0}


class FakeVariant:
    def __init__(self, value):
        self.value = value

    def get_child_value(self, index):
        return FakeVariant(self.value[index])

    def unpack(self):
        return self.value

    def lookup_value(self, name, expected_type):
        entry = self.value[name]
        return FakeVariant(entry) if isinstance(entry, dict) else entry


class FakeBus:
    def __init__(self):
        self.radio = {"DeviceType": 2, "Managed": True, "State": 100, "ActiveConnection": "/old",
                      "ActiveAccessPoint": "/home", "AvailableConnections": ["/saved"], "LastScan": 22}
        self.aps = {"/home": access_point("집", 34), "/shop": access_point("가게: A\\B ", 75)}
        self.props = {
            wifi.ROOT: {"Devices": ["/eth", "/radio"], "WirelessHardwareEnabled": True, "WirelessEnabled": True},
            "/eth": {"DeviceType": 1, "State": 100},
            "/radio": self.radio, "/old": {"Connection": "/home_profile", "State": 2},
            "/new": {"State": 2},
            "/home_profile": {"Flags": 0}, "/saved": {"Flags": 0, "VersionId": 111},
        }
        self.profile = {"connection": {"uuid": "example", "timestamp": 100}, wifi.WIRELESS: {"ssid": "가게: A\\B ".encode()},
                        "ipv4": {"method": "auto", "route-metric": 550},
                        wifi.SECURITY: {"key-mgmt": "wpa-psk"}}
        self.actions = []

    @staticmethod
    def variant(kind, value):
        return value

    def properties(self, path, interface):
        if interface == wifi.AP:
            return self.aps[path]
        return self.props[path]

    def get(self, path, interface, key):
        if key == "AccessPoints":
            return list(self.aps)
        return self.properties(path, interface)[key]

    def call(self, path, interface, method, signature="", *args, raw=False):
        if method == "GetSettings":
            if raw:
                return FakeVariant((self.profile,))
            return self.profile,
        self.actions.append((method, path, *args))
        if method == "RequestScan":
            self.radio["LastScan"] += 1
        elif method == "Set":
            self.props[path][args[1]] = args[2]
        elif method == "ActivateConnection":
            if args[0] == "/home_profile":
                self.radio["ActiveAccessPoint"] = "/home"
                self.radio["ActiveConnection"] = "/old"
                return "/old",
            self.radio["ActiveAccessPoint"] = args[2]
            self.radio["ActiveConnection"] = "/new"
            return "/new",
        elif method == "AddAndActivateConnection2":
            self.radio["ActiveAccessPoint"] = args[2]
            self.radio["ActiveConnection"] = "/new"
            return "/trial", "/new", {}
        elif method not in ("DeactivateConnection", "Update2"):
            raise AssertionError(method)


class WifiTests(unittest.TestCase):
    def setUp(self):
        self.bus = FakeBus()
        self.enterContext(patch.object(wifi, "_Bus", return_value=self.bus))
        self.wifi = Wifi()
        self.saved = Network("가게: A\\B ", 75, "wpa2", saved=True)

    def test_status_read_only_wifi_and_ethernet(self):
        self.assertEqual(self.wifi.status(), Status("connected", "집", 34, True))
        self.bus.radio["State"] = 30
        self.assertEqual(self.wifi.status(), Status("disconnected", wired=True))
        self.bus.props["/eth"]["State"] = 30
        self.assertEqual(self.wifi.status(), Status("disconnected"))
        self.bus.props[wifi.ROOT]["Devices"] = []
        self.assertEqual(self.wifi.status(), Status("unavailable"))
        self.assertFalse(self.bus.actions)

    def test_disabled_requires_explicit_enable(self):
        self.bus.props[wifi.ROOT]["WirelessEnabled"] = False
        self.assertEqual(self.wifi.status().state, "disabled")
        with self.assertRaises(WifiError):
            self.wifi.scan()
        self.assertFalse(self.bus.actions)
        with patch.object(wifi.time, "sleep"):
            self.assertEqual(self.wifi.enable().state, "connected")
        self.assertEqual(self.bus.actions, [("Set", wifi.ROOT, wifi.NM, "WirelessEnabled", True)])

    def test_scan_keeps_active_or_strongest_per_ssid_and_security(self):
        self.bus.aps.update({
            "/second": access_point("집", 99), "/weak": access_point(self.saved.ssid, 15),
            "/open": access_point(self.saved.ssid, 55, 0, 0),
            "/wep": access_point("old", 35, 0), "/hidden": access_point("", 80),
            "/enterprise": access_point("campus", 66, 0x200),
            "/sae": access_point("safe", 65, 0x400), "/control": access_point("bad\nname", 100),
        })
        self.assertEqual(self.wifi.scan(), [
            Network("집", 34, "wpa2", active=True), self.saved, Network("campus", 66, "unsupported"),
            Network("safe", 65, "wpa3"), Network(self.saved.ssid, 55, "open"), Network("old", 35, "unsupported"),
        ])
        self.assertEqual(self.bus.actions, [("RequestScan", "/radio", {})])

    def test_saved_uses_matching_profile_and_current_is_noop(self):
        self.wifi.connect(Network("집", 34, "wpa2", active=True, saved=True))
        self.assertFalse(self.bus.actions)
        self.assertEqual(self.wifi.connect(self.saved), Status("connected", self.saved.ssid, 75, True))
        self.assertEqual(self.bus.actions, [("ActivateConnection", wifi.ROOT, "/saved", "/radio", "/shop")])

    def test_unused_profile_does_not_promise_a_saved_password(self):
        self.bus.profile["connection"].pop("timestamp")
        target = self.wifi.scan()[1]
        self.assertFalse(target.saved)
        with self.assertRaises(WifiError):
            self.wifi.connect(target)
        self.assertEqual(len(self.bus.actions), 1)

    def test_sae_profile_is_offered_only_when_ap_advertises_sae(self):
        self.bus.profile[wifi.SECURITY]["key-mgmt"] = "sae"
        self.assertFalse(self.wifi.scan()[1].saved)
        self.bus.aps["/shop"]["RsnFlags"] = 0x500
        self.assertTrue(self.wifi.scan()[1].saved)
        self.bus.aps["/shop"]["RsnFlags"] = 0x400
        self.assertEqual(self.wifi.scan()[1].security, "wpa3")
        self.assertTrue(self.wifi.scan()[1].saved)

    def test_stale_saved_profile_and_security_downgrade_do_not_connect(self):
        self.bus.radio["AvailableConnections"] = []
        with self.assertRaises(WifiError):
            self.wifi.connect(self.saved)
        self.bus.aps["/shop"] = access_point(self.saved.ssid, 55, 0, 0)
        with self.assertRaises(WifiError):
            self.wifi.connect(self.saved, "test only")
        self.assertFalse(self.bus.actions)

    def test_password_preserved_and_persisted_only_after_verification(self):
        password = " test: %\\# "
        self.bus.radio["AvailableConnections"] = []
        self.wifi.connect(Network(self.saved.ssid, 75, "wpa2"), password)
        create, save = self.bus.actions
        self.assertEqual(create[-1], {"persist": "volatile"})
        self.assertEqual(create[2][wifi.SECURITY]["psk"], password)
        self.assertEqual(create[2][wifi.WIRELESS]["ssid"], self.saved.ssid.encode())
        self.assertEqual(save, ("Update2", "/trial", {}, 1, {}))

    def test_password_change_preserves_ip_and_guards_saved_profile(self):
        self.wifi.connect(self.saved, "test only")
        create, save = self.bus.actions
        self.assertEqual(create[-1], {"persist": "volatile"})
        self.assertNotIn("uuid", create[2]["connection"])
        self.assertEqual(save[:2], ("Update2", "/saved"))
        self.assertEqual(save[2]["connection"]["uuid"], "example")
        self.assertEqual(save[2]["ipv4"], self.bus.profile["ipv4"])
        self.assertEqual(save[2][wifi.SECURITY]["psk"], "test only")
        self.assertEqual(save[-1], {"version-id": 111})

    def test_password_change_rejects_external_secret_or_unverified_active_ap(self):
        self.bus.profile[wifi.SECURITY]["psk-flags"] = 1
        with self.assertRaises(WifiError):
            self.wifi.connect(self.saved, "test only")
        with self.assertRaises(WifiError):
            self.wifi.connect(Network("집", 34, "wpa2"), "test only")
        self.assertFalse(self.bus.actions)

    def test_open_profile_has_no_key_or_automatic_reconnection(self):
        self.bus.aps["/shop"] = access_point("guest", 55, 0, 0)
        self.wifi.connect(Network("guest", 55, "open"))
        settings = self.bus.actions[0][2]
        self.assertNotIn(wifi.SECURITY, settings)
        self.assertFalse(settings["connection"]["autoconnect"])

    def test_failed_trial_restores_previous_profile(self):
        self.bus.props["/new"]["State"] = 4
        with self.assertRaises(WifiError) as failure:
            self.wifi.connect(self.saved, "test only")
        self.assertNotIn("test only", str(failure.exception))
        self.assertEqual([row[0] for row in self.bus.actions],
                         ["AddAndActivateConnection2", "DeactivateConnection", "ActivateConnection"])
        self.assertEqual(self.bus.actions[-1][2:], ("/home_profile", "/radio", "/"))
        self.assertEqual(self.wifi.status().ssid, "집")

    def test_activation_deadline(self):
        self.bus.props["/new"]["State"] = 1
        with (patch.object(wifi.time, "monotonic", side_effect=[10, 11, 43]),
              patch.object(wifi.time, "sleep"), self.assertRaises(WifiError)):
            wifi._wait_for_connection(self.bus, "/radio", "/new", 32)

    def test_saved_auth_transition_allowed_but_supplicant_rejection_stops(self):
        self.bus.props["/new"]["State"] = 1
        self.bus.radio.update(State=60, StateReason=(60, 0), ActiveConnection="/new")
        with patch.object(wifi.time, "sleep", side_effect=lambda _: self.bus.props["/new"].update(State=2)):
            wifi._wait_for_connection(self.bus, "/radio", "/new", 32)
        self.bus.props["/new"]["State"] = 1
        self.bus.radio["StateReason"] = (60, 8)
        with patch.object(wifi.time, "sleep") as sleep, self.assertRaises(WifiError):
            wifi._wait_for_connection(self.bus, "/radio", "/new", 32)
        sleep.assert_not_called()

    def test_credential_rules(self):
        secure = Network("safe", 65, "wpa3")
        for password in ("lower 99", "a" * 63, "F" * 64):
            validate_password(self.saved, password)
        for password in ("short", "line\nbreak", "z" * 64, "A" * 65):
            with self.assertRaises(WifiError):
                validate_password(self.saved, password)
        validate_password(secure, "short")
        with self.assertRaises(WifiError):
            validate_password(Network("open", 77, "open"), "test only")
        with self.assertRaises(WifiError):
            validate_password(Network("old", 39, "unsupported", saved=True), "")


class BusTests(unittest.TestCase):
    def test_raw_dbus_error_is_not_shown(self):
        bus = wifi._Bus.__new__(wifi._Bus)
        bus.bus = Mock()
        bus.gio = Mock()
        bus.error = RuntimeError
        bus.gio.DBusError.get_remote_error.return_value = "org.freedesktop.DBus.Error.AccessDenied"
        bus.bus.call_sync.side_effect = RuntimeError("private contents")
        with self.assertRaisesRegex(WifiError, "권한") as failure:
            bus.call("/mock", wifi.NM, "GetDevices")
        self.assertNotIn("private contents", str(failure.exception))
        self.assertTrue(failure.exception.__suppress_context__)
