"""Optional append-only SQLite event log (backend/data/events.db, git-ignored).

Also remembers, per bound board session (boot), the next command id the
backend will issue, so a backend restart never re-uses an id the board may
still hold in its 32-entry ack cache (the firmware would answer with the cached
ack of a *different* command), plus the last request id.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import time
from pathlib import Path

log = logging.getLogger("backend.eventlog")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    n       INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_ms   INTEGER NOT NULL,
    channel TEXT NOT NULL,          -- up | down | bridge | request | backend
    kind    TEXT,
    boot    TEXT,
    seq     INTEGER,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class EventLog:
    def __init__(self, path: Path | None):
        self.path = path
        self._db: sqlite3.Connection | None = None

    @property
    def enabled(self) -> bool:
        return self._db is not None

    def open(self) -> None:
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            db = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None)
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=NORMAL")
            db.executescript(_SCHEMA)
            self._db = db
        except sqlite3.Error as e:  # the log is optional; never take the backend down
            log.warning("event log disabled (%s): %s", self.path, e)
            self._db = None

    def close(self) -> None:
        if self._db is not None:
            try:
                self._db.close()
            finally:
                self._db = None

    def write(self, channel: str, payload: dict) -> None:
        if self._db is None:
            return
        try:
            self._db.execute(
                "INSERT INTO events (ts_ms, channel, kind, boot, seq, payload) VALUES (?,?,?,?,?,?)",
                (
                    int(time.time() * 1000), channel,
                    payload.get("kind") or payload.get("action") or payload.get("bridge") or payload.get("status"),
                    payload.get("boot") if isinstance(payload.get("boot"), str) else None,
                    payload.get("seq") if isinstance(payload.get("seq"), int) else None,
                    json.dumps(payload, separators=(",", ":")),
                ),
            )
        except sqlite3.Error as e:
            log.warning("event log write failed: %s", e)

    # ---------------------------------------------------------------- meta
    def get_meta(self, key: str) -> str | None:
        if self._db is None:
            return None
        try:
            row = self._db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
            return row[0] if row else None
        except sqlite3.Error:
            return None

    def set_meta(self, key: str, value: str) -> None:
        if self._db is None:
            return
        try:
            self._db.execute(
                "INSERT INTO meta (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )
        except sqlite3.Error as e:
            log.warning("event log meta write failed: %s", e)

    def _get_int(self, key: str) -> int:
        v = self.get_meta(key)
        try:
            return int(v) if v is not None else 0
        except ValueError:
            return 0

    def get_next_cmd_id(self, boot: str) -> int:
        """0 = this boot was never seen by a backend that had the log on."""
        return self._get_int(f"next_cmd_id:{boot}")

    def set_next_cmd_id(self, boot: str, next_id: int) -> None:
        self.set_meta(f"next_cmd_id:{boot}", str(next_id))

    def get_last_request_id(self) -> int:
        return self._get_int("last_request_id")

    def set_last_request_id(self, request_id: int) -> None:
        self.set_meta("last_request_id", str(request_id))
