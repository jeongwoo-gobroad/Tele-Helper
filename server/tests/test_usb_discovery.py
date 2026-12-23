"""PipeWire graph snapshots and mixer commands without a running audio server."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tele.services.usb_audio import (
    Headset,
    UsbAudio,
    _select,
    alsa_duplex_present,
    audio_command,
)


def card(number, serial, *, bus="usb", params=None, **extra):
    props = {
        "media.class": "Audio/Device", "device.api": "alsa", "device.bus": bus,
        "object.serial": serial, **extra,
    }
    return {"id": number, "info": {"props": props, "params": params or {}}}


def node(number, serial, kind, device, *, state="idle", **extra):
    props = {"media.class": kind, "object.serial": serial, **extra}
    if device is not None:
        props["device.id"] = device
    return {"id": number, "info": {"props": props, "state": state}}


def duplex(index, priority, available="yes"):
    return {
        "index": index, "name": f"duplex-{index}", "priority": priority, "available": available,
        "classes": [2, ["Audio/Source", 1], ["Audio/Sink", 1]],
    }


class UsbDiscoveryTests(unittest.TestCase):
    def test_alsa_fallback_requires_both_directions_on_one_card(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.assertFalse(alsa_duplex_present(root))
        for card, pcm in (("card0", "pcmC0D0p"), ("card1", "pcmC1D0c")):
            (root / card / "device").mkdir(parents=True)
            (root / card / pcm).mkdir()
        self.assertFalse(alsa_duplex_present(root))
        (root / "card1" / "pcmC1D2p").mkdir()
        self.assertTrue(alsa_duplex_present(root))
        (root / "card1" / "pcmC1D0c").rmdir()
        self.assertFalse(alsa_duplex_present(root))

    def test_ignores_dummy_non_usb_virtual_and_failed_nodes(self):
        graph = [
            node(1, 201, "Audio/Sink", None, **{"node.name": "auto_null"}),
            card(2, 202, bus="platform"), node(3, 203, "Audio/Sink", 2),
            card(4, 204, **{"device.api": "bluez5"}), node(5, 205, "Audio/Source", 4),
        ]
        self.assertEqual(_select(graph, None), (None, None, {}, None))
        graph.extend([
            card(6, 206), node(7, 207, "Audio/Source", 6, **{"node.virtual": True}),
            node(8, 208, "Audio/Sink", 6, state="error"),
        ])
        self.assertEqual(_select(graph, None), (6, 206, {}, None))

    def test_accepts_usb_bus_path_or_driver_when_bus_is_missing(self):
        for props in ({"device.bus-path": "platform-usb-0:1.2"}, {"alsa.driver_name": "snd_usb_audio"}):
            with self.subTest(props=props):
                graph = [node(4, "404", "Audio/Source", "3"), card(3, 303, bus=None, **props)]
                self.assertEqual(_select(graph, None), (3, 303, {"Audio/Source": (404, 4)}, None))

    def test_never_pairs_a_microphone_with_another_cards_output(self):
        graph = [
            card(10, 301), node(11, 302, "Audio/Sink", 10),
            card(20, 401), node(21, 402, "Audio/Source", 20),
        ]
        self.assertEqual(_select(graph, None)[2], {"Audio/Sink": (302, 11)})
        self.assertEqual(_select(graph, 401)[2], {"Audio/Source": (402, 21)})
        graph.append(node(22, 403, "Audio/Sink", 20))
        self.assertEqual(_select(graph, 301)[0], 20)
        graph.append(node(12, 303, "Audio/Source", 10))
        self.assertEqual(_select(graph, 401)[0], 20)

    def test_audio_targets_are_explicit_and_cannot_follow_the_default(self):
        for program, expected, rate in (("arecord", "pw-record", 16000), ("aplay", "pw-play", 24000)):
            with self.subTest(program=program):
                argv = audio_command(program, rate, 513)
                self.assertEqual(argv[0], expected)
                self.assertEqual(argv[-1], "-")
                self.assertIn("--raw", argv)
                for flag, value in (("--target", "513"), ("--channels", "1"),
                                    ("--format", "s16"), ("--rate", str(rate))):
                    self.assertEqual(argv[argv.index(flag) + 1], value)
                props = argv[argv.index("--properties") + 1].split()
                for key in ("dont-fallback", "dont-reconnect", "dont-move"):
                    self.assertIn(f"node.{key}=true", props)
                self.assertIn("node.follow-default-target=false", props)
        for serial in (None, 0, -1, True, "513"):
            with self.subTest(serial=serial), self.assertRaises(ValueError):
                audio_command("arecord", 16000, serial)


class UsbRefreshTests(unittest.TestCase):
    def setUp(self):
        self.dump = self.enterContext(patch("tele.services.usb_audio.subprocess.check_output"))
        self.run = self.enterContext(patch("tele.services.usb_audio.subprocess.run"))
        self.audio = UsbAudio()
        self.preferences = {"volume": 60, "gain": 110}
        self.headset = [
            card(14, 1014), node(15, 1015, "Audio/Source", 14), node(16, 1016, "Audio/Sink", 14)
        ]

    def refresh(self, graph):
        self.run.reset_mock()
        self.dump.return_value = json.dumps(graph).encode()
        self.audio.refresh(self.preferences)
        self.assertEqual(self.dump.call_args.args[0], ["pw-dump"])
        return [call.args[0] for call in self.run.call_args_list]

    def test_mixer_uses_only_the_selected_node_ids_and_reapplies_changed_levels(self):
        graph = self.headset + [
            card(24, 1024), node(25, 1025, "Audio/Source", 24), node(26, 1026, "Audio/Sink", 24),
        ]
        # 재생·녹음은 일련번호를 쓰고, wpctl은 현재 그래프의 노드 번호를 써요.
        self.assertCountEqual(self.refresh(graph), [
            ["wpctl", "set-volume", "15", "1.1"], ["wpctl", "set-volume", "16", "0.6"],
        ])
        self.assertEqual(self.audio.current, Headset(source=1015, sink=1016))
        self.assertEqual(self.refresh(graph), [])
        self.preferences["gain"] = 80
        self.assertEqual(self.refresh(graph), [["wpctl", "set-volume", "15", "0.8"]])

    def test_unplug_and_reused_ids(self):
        levels = self.refresh(self.headset)
        self.assertEqual(self.refresh([]), [])
        self.assertEqual(self.audio.current, Headset())
        replacement = [
            card(14, 2014), node(15, 2015, "Audio/Source", 14), node(16, 2016, "Audio/Sink", 14),
        ]
        self.assertCountEqual(self.refresh(replacement), levels)
        self.assertEqual(self.audio.current, Headset(source=2015, sink=2016))
        self.assertEqual(self.refresh(replacement[:2]), [])
        self.assertEqual(self.audio.current, Headset(source=2015))
        self.assertEqual(self.refresh(replacement), [["wpctl", "set-volume", "16", "0.6"]])

    def test_duplex_profile_attempted_once_per_connection(self):
        params = {
            "Profile": [{"index": 1, "name": "output:analog-stereo"}],
            "EnumProfile": [duplex(2, 5), duplex(3, 10), duplex(4, 50, "no")],
        }
        graph = [card(14, 1014, params=params), self.headset[2]]
        change = [["wpctl", "set-profile", "14", "3"]]
        self.assertEqual(self.refresh(graph), change)
        self.assertEqual(self.audio.current, Headset())
        self.assertEqual(self.refresh(graph), [["wpctl", "set-volume", "16", "0.6"]])
        self.assertEqual(self.refresh(graph), [])
        self.assertEqual(self.refresh(self.headset), [["wpctl", "set-volume", "15", "1.1"]])
        self.assertEqual(self.audio.current, Headset(source=1015, sink=1016))
        self.refresh([])
        self.assertEqual(self.refresh(graph), change)

    def test_leaves_disabled_pro_and_already_duplex_profiles_alone(self):
        for active in ("off", "pro-audio", "duplex-2"):
            with self.subTest(active=active):
                params = {"Profile": [{"index": 2 if active == "duplex-2" else 1, "name": active}],
                          "EnumProfile": [duplex(2, 10)]}
                graph = [card(14, 1014, params=params), self.headset[2]]
                self.assertIsNone(_select(graph, None)[3])

    def test_bad_snapshot_invalidates_routes_until_fresh_read(self):
        for failure in (OSError(), subprocess.TimeoutExpired("pw-dump", 3), b"not JSON"):
            with self.subTest(failure=type(failure).__name__):
                self.refresh(self.headset)
                self.dump.side_effect = [failure]
                self.assertEqual(self.refresh([]), [])
                self.assertEqual(self.audio.current, Headset())
                self.dump.side_effect = None
                self.assertEqual(len(self.refresh(self.headset)), 2)
                self.assertEqual(self.audio.current, Headset(source=1015, sink=1016))
