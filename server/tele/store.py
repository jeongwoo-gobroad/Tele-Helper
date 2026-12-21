"""Small local records. Audio, camera frames and authentication data stay out of history."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY, date TEXT NOT NULL, mode TEXT NOT NULL,
                    title TEXT NOT NULL, summary TEXT NOT NULL, messages TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS settings (
                    id INTEGER PRIMARY KEY, font INTEGER, volume INTEGER, gain INTEGER
                );
            """)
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

    def preferences(self):
        data = self.run("SELECT font,volume,gain FROM settings WHERE id=1")
        return data[0] if data else {"font": 100, "volume": 70, "gain": 100}

    def update(self, data):
        font, volume, gain = [
            max(low, min(high, int(data[key])))
            for key, low, high in (
                ("font", 90, 120),
                ("volume", 0, 100),
                ("gain", 0, 150),
            )
        ]
        self.run("INSERT OR REPLACE INTO settings VALUES (1,?,?,?)", font, volume, gain)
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
