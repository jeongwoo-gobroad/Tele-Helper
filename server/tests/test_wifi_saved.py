import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tele.wifi import Network, Status, WifiError
from tele.wifi_saved import SavedWifi, WifiStore


class StartupTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = WifiStore(folder / "state", folder / "config")
        self.radio = Mock()
        self.radio.status.return_value = Status("disconnected")
        self.wifi = SavedWifi(self.radio, self.store)
        self.target = Network("작은 방", 65, "wpa2")
        self.enterContext(patch("tele.wifi_saved.time.sleep"))

    def test_encrypted_restart_without_os_profile(self):
        self.wifi.connect(self.target, " test123 ")
        for path in (self.store.file, self.store.key):
            self.assertNotIn(b" test123 ", path.read_bytes())
            self.assertNotIn(self.target.ssid.encode(), path.read_bytes())
            if os.name == "posix":
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        other = SavedWifi(self.radio, self.store)
        self.radio.reset_mock()
        self.radio.scan.side_effect = [WifiError(), [], [self.target]]
        other.startup()
        self.radio.connect.assert_called_once_with(self.target, " test123 ")
        self.assertEqual(other.preferred.password, "")
        other.forget()
        self.radio.reset_mock()
        SavedWifi(self.radio, self.store).startup()
        self.radio.scan.assert_not_called()
        self.radio.connect.assert_not_called()

    def test_authentication_failure_preserves_previous_entry(self):
        self.store.save(self.target, "before-test")
        self.radio.connect.side_effect = WifiError("실패")
        with self.assertRaises(WifiError):
            self.wifi.connect(self.target, "new-test")
        self.assertEqual(self.store.load().password, "before-test")
        self.radio.reset_mock()
        self.radio.scan.return_value = [self.target]
        with self.assertRaises(WifiError):
            self.wifi.startup()
        self.radio.connect.assert_called_once()

    def test_unknown_or_different_security_never_switches(self):
        self.store.save(self.target, "test1234")
        self.radio.status.return_value = Status("connected", "현재", 60)
        self.radio.scan.return_value = [Network(self.target.ssid, 81, "open"), Network("다른 방", 91, "wpa2")]
        self.assertEqual(self.wifi.startup().ssid, "현재")
        self.radio.connect.assert_not_called()

    def test_preserve_saved_profile_or_disabled_radio(self):
        self.store.save(self.target, "")
        self.radio.status.return_value = Status("disabled")
        self.wifi.startup()
        self.radio.enable.assert_not_called()
        self.radio.scan.assert_not_called()
        self.radio.status.return_value = Status("disconnected")
        saved = Network(self.target.ssid, 81, "wpa2", saved=True)
        self.radio.scan.return_value = [saved]
        self.wifi.startup()
        self.radio.connect.assert_called_once_with(saved, "")

    def test_unreadable_store_does_not_change_connection(self):
        self.store.save(self.target, "test1234")
        self.store.file.write_bytes(b"incomplete")
        with self.assertRaises(WifiError):
            self.wifi.startup()
        self.radio.connect.assert_not_called()
        self.wifi.forget()
        self.assertIsNone(self.store.load())
