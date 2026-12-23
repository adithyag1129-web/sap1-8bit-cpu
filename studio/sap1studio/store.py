"""SQLite storage for saved programs and simulation history."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[1] / "data" / "studio.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS programs (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, source TEXT NOT NULL,
    updated TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, image TEXT NOT NULL,
    outputs TEXT NOT NULL, cycles INTEGER NOT NULL, halted INTEGER NOT NULL,
    finished TEXT NOT NULL);
"""


class Store:
    def __init__(self, path: Path | str | None = None):
        path = Path(path or os.environ.get("SAP1_DB") or DEFAULT)
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock, self._db:
            self._db.executescript(SCHEMA)

    def _query(self, sql: str, *values: object) -> list[dict]:
        with self._lock, self._db:
            return [dict(row) for row in self._db.execute(sql, values).fetchall()]

    def programs(self) -> list[dict]:
        return self._query("SELECT id, name, updated FROM programs ORDER BY name")

    def program(self, program_id: int) -> dict | None:
        rows = self._query("SELECT * FROM programs WHERE id = ?", program_id)
        return rows[0] if rows else None

    def save_program(self, name: str, source: str) -> dict:
        """Create the program, or replace the one with the same name."""
        return self._query(
            "INSERT INTO programs (name, source, updated) VALUES (?, ?, ?) "
            "ON CONFLICT(name) DO UPDATE SET source = excluded.source, "
            "updated = excluded.updated RETURNING *", name, source, _now())[0]

    def delete_program(self, program_id: int) -> bool:
        return bool(self._query("DELETE FROM programs WHERE id = ? RETURNING id", program_id))

    def add_run(self, name: str, image: list[int], outputs: list[int], cycles: int,
                halted: bool) -> None:
        self._query("INSERT INTO runs (name, image, outputs, cycles, halted, finished) "
                    "VALUES (?, ?, ?, ?, ?, ?)", name, bytes(image).hex(),
                    json.dumps(outputs), cycles, halted, _now())
        self._query("DELETE FROM runs WHERE id <= (SELECT MAX(id) FROM runs) - 200")

    def runs(self, limit: int = 20) -> list[dict]:
        rows = self._query("SELECT * FROM runs ORDER BY id DESC LIMIT ?", limit)
        return [{**r, "outputs": json.loads(r["outputs"]), "halted": bool(r["halted"]),
                 "image": list(bytes.fromhex(r["image"]))} for r in rows]

    def close(self) -> None:
        with self._lock:
            self._db.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
