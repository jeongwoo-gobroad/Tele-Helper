import sqlite3
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from tele.solar import DAEGU, coordinates, daylight
from tele.store import DEFAULTS, Store
from tele.ui.widgets import BUTTONS, COLORS, MENU


class PreferenceTests(unittest.TestCase):
    def test_migration_keeps_settings_and_history(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.db"
            with closing(sqlite3.connect(path)) as db:
                db.executescript("""
                    CREATE TABLE settings(id INTEGER PRIMARY KEY, font, volume, gain);
                    INSERT INTO settings VALUES(1, 110, 90, 120);
                    CREATE TABLE history(id INTEGER PRIMARY KEY, date, mode, title, summary, messages);
                    INSERT INTO history VALUES(1, '2026.12.20', 'chat', '제목', '내용', '[]');
                """)
            store = Store(path)
            self.assertEqual(store.preferences(), {
                **DEFAULTS, "font": 110, "volume": 90, "gain": 120,
            })
            store.update({"theme": "auto", "idle_minutes": 17})
            current = Store(path)
            self.assertEqual(current.preferences()["theme"], "auto")
            self.assertEqual(current.preferences()["idle_minutes"], 17)
            self.assertEqual(current.history()[0]["title"], "제목")
            self.assertEqual(current.update({"idle_minutes": 127})["idle_minutes"], 120)
            self.assertEqual(current.update({"idle_minutes": -9})["idle_minutes"], 0)
            self.assertEqual(current.update({"theme": "unknown"})["theme"], "auto")

    def test_voice_follows_environment_until_chosen(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.db"
            store = Store(path, default_voice="cedar")
            self.assertEqual(store.preferences()["tts_engine"], "local")
            store.update({"tts_engine": "openai"})
            self.assertEqual(store.preferences()["ai_voice"], "cedar")
            settings = store.update({"ai_speed": 63, "ai_volume": 108, "theme": "dark"})
            self.assertEqual(settings["ai_speed"], 70)
            self.assertEqual(settings["ai_volume"], 100)
            store = Store(path, default_voice="sage")
            self.assertEqual(store.preferences()["ai_voice"], "sage")
            store.update({"ai_speed": 137, "ai_volume": -1, "ai_voice": "coral"})
            current = Store(path, default_voice="marin")
            self.assertEqual(current.preferences()["ai_speed"], 130)
            self.assertEqual(current.preferences()["ai_volume"], 0)
            self.assertEqual(current.update({"ai_voice": "invalid"})["ai_voice"], "coral")
            self.assertEqual(current.update({"ai_volume": 77})["ai_volume"], 80)
            self.assertEqual(current.preferences()["volume"], 70)

    def test_solar_times_at_solstices_and_leap_day(self):
        for day, expected in [(date(2026, 6, 21), (309, 1185)), (date(2026, 12, 21), (451, 1035))]:
            for event, minute in zip(daylight(day), expected):
                self.assertAlmostEqual(event.hour * 60 + event.minute, minute, delta=3)
        seoul = coordinates({"TELE_LATITUDE": "37.5665", "TELE_LONGITUDE": "126.9780"})
        self.assertEqual(seoul, (37.5665, 126.978))
        leap_day = date(2028, 2, 29)
        self.assertNotEqual(daylight(leap_day), daylight(leap_day, seoul))
        for invalid in ("", "NaN", "Infinity", "75", "-35"):
            self.assertEqual(coordinates({"TELE_LATITUDE": invalid, "TELE_LONGITUDE": "127"}), DAEGU)
        self.assertEqual(coordinates({"TELE_LATITUDE": "34"}), DAEGU)

    def test_text_and_controls_keep_contrast(self):
        def luminance(hex_rgb):
            values = [int(hex_rgb[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in values]
            return sum(channel * weight for channel, weight in zip(linear, (0.2126, 0.7152, 0.0722)))

        pairs = [(fg, bg) for fg in ("ink", "blue", "teal", "subtle", "red")
                 for bg in ("paper", "surface")]
        pairs += [("ink", "pale"), ("subtle", "preview"), ("disabled", "disabledBg")]
        pairs += [(fg, bg) for _, _, fg, bg in MENU.values()]
        pairs += [(fg, bg) for fg, normal, pressed in BUTTONS.values() for bg in (normal, pressed)]
        for mode in (0, 1):
            for fg, bg in pairs:
                low, high = sorted(luminance(COLORS[key][mode]) for key in (fg, bg))
                self.assertGreaterEqual((high + 0.05) / (low + 0.05), 4.5, (mode, fg, bg))
