"""Small local records. Audio, camera frames and authentication data stay out of history."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .framing import Framing

VOICES = ("marin", "cedar", "alloy", "coral", "ash", "sage")
LOCAL_VOICES = ("seoyeon", "minjun", "jihoon")
DEFAULTS = {
    "framing": Framing(),
    "debugging": None,
    "font": 100, "volume": 70, "gain": 100, "theme": "light", "idle_minutes": 5,
    "tts_engine": "local", "ai_speed": 100, "ai_volume": 100, "ai_voice": "seoyeon", "deep_after": 2,
}
LIMITS = {
    "font": (90, 120), "volume": (0, 100), "gain": (0, 150), "idle_minutes": (0, 120),
    "ai_speed": (70, 130), "ai_volume": (0, 100), "deep_after": (0, 10),
}


class Store:
    def __init__(self, path: Path, *, default_voice=None):
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = path
        self.default_voice = default_voice
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY, date TEXT NOT NULL, mode TEXT NOT NULL,
                    title TEXT NOT NULL, summary TEXT NOT NULL, messages TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS settings (
                    id INTEGER PRIMARY KEY, font INTEGER, volume INTEGER, gain INTEGER
                );
            """)
            # 이전 기기의 소리·글자 설정과 대화 이력은 그대로 둔다.
            columns = {row[1] for row in db.execute("PRAGMA table_info(settings)")}
            if "framing" not in columns:
                db.execute("ALTER TABLE settings ADD COLUMN framing TEXT")
            if "theme" not in columns:
                db.execute("ALTER TABLE settings ADD COLUMN theme TEXT NOT NULL DEFAULT 'light'")
            if "idle_minutes" not in columns:
                db.execute("ALTER TABLE settings ADD COLUMN idle_minutes INTEGER NOT NULL DEFAULT 5")
            if "ai_speed" not in columns:
                db.execute("ALTER TABLE settings ADD COLUMN ai_speed INTEGER NOT NULL DEFAULT 100")
            if "ai_volume" not in columns:
                db.execute("ALTER TABLE settings ADD COLUMN ai_volume INTEGER NOT NULL DEFAULT 100")
            if "ai_voice" not in columns:
                db.execute("ALTER TABLE settings ADD COLUMN ai_voice TEXT")
            if "local_voice" not in columns:
                db.execute("ALTER TABLE settings ADD COLUMN local_voice TEXT")
            if "tts_engine" not in columns:
                db.execute("ALTER TABLE settings ADD COLUMN tts_engine TEXT NOT NULL DEFAULT 'local'")
            if "deep_after" not in columns:
                db.execute("ALTER TABLE settings ADD COLUMN deep_after INTEGER NOT NULL DEFAULT 2")
            if "debugging" not in columns:
                # 처음 직접 고르기 전까지는 기존 카메라·음성 설정을 그대로 써요.
                db.execute("ALTER TABLE settings ADD COLUMN debugging INTEGER")
        path.chmod(0o600)

    def run(self, sql, *values):
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.row_factory = sqlite3.Row
            result = db.execute(sql, values)
            return (
                [dict(row) for row in result]
                if result.description
                else result.lastrowid
            )

    def _stored(self):
        data = self.run(
            "SELECT font,volume,gain,theme,idle_minutes,ai_speed,ai_volume,ai_voice,local_voice,tts_engine,deep_after,debugging,framing "
            "FROM settings WHERE id=1"
        )
        values = data[0] if data else dict(DEFAULTS, ai_voice=None, local_voice=None)
        values["framing"] = Framing.read(values["framing"]) or Framing()
        if values["tts_engine"] != "openai":
            values["tts_engine"] = "local"
        if values["debugging"] is not None:
            values["debugging"] = bool(values["debugging"])
        return values

    @staticmethod
    def _voices(engine):
        return ("ai_voice", VOICES) if engine == "openai" else ("local_voice", LOCAL_VOICES)

    def preferences(self):
        values = self._stored()
        column, voices = self._voices(values["tts_engine"])
        voice = values[column]
        values.pop("local_voice")
        default = self.default_voice if self.default_voice in voices else voices[0]
        values["ai_voice"] = voice if voice in voices else default
        return values

    def update(self, data):
        values = self._stored()
        if framing := Framing.read(data.get("framing")):
            values["framing"] = framing
        if type(data.get("debugging")) is bool:
            values["debugging"] = data["debugging"]
        if data.get("theme") in ("light", "dark", "auto"):
            values["theme"] = data["theme"]
        # 목소리를 고르기 전에는 NULL로 두어 다른 설정을 바꿔도 환경값을 따릅니다.
        if data.get("tts_engine") in ("local", "openai"):
            values["tts_engine"] = data["tts_engine"]
        column, voices = self._voices(values["tts_engine"])
        if data.get("ai_voice") in voices:
            values[column] = data["ai_voice"]
        for key, (low, high) in LIMITS.items():
            if key in data:
                values[key] = max(low, min(high, int(data[key])))
                if key in ("ai_speed", "ai_volume"):
                    values[key] = (values[key] + 5) // 10 * 10
        self.run(
            "INSERT OR REPLACE INTO settings "
            "(id,font,volume,gain,theme,idle_minutes,ai_speed,ai_volume,ai_voice,local_voice,tts_engine,deep_after,debugging,framing)"
            " VALUES (1,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            values["font"], values["volume"], values["gain"],
            values["theme"], values["idle_minutes"], values["ai_speed"], values["ai_volume"],
            values["ai_voice"], values["local_voice"], values["tts_engine"], values["deep_after"], values["debugging"],
            json.dumps(values["framing"]),
        )
        return self.preferences()

    def save(self, mode, title, summary, messages):
        date = datetime.now(timezone(timedelta(hours=9))).strftime("%Y.%m.%d %H:%M")
        return self.run(
            "INSERT INTO history(date,mode,title,summary,messages) VALUES (?,?,?,?,?)",
            date,
            mode,
            title,
            summary,
            json.dumps(messages, ensure_ascii=False),
        )

    def summarize(self, key, title, summary):
        self.run(
            "UPDATE history SET title=?, summary=? WHERE id=?", title, summary, key
        )

    def history(self):
        records = self.run("SELECT * FROM history ORDER BY id DESC")
        for item in records:
            item["messages"] = json.loads(item["messages"])
        return records
