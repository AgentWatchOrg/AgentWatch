import json
import sqlite3
from datetime import datetime, timezone
from threading import Lock
from typing import Protocol

from agent_watch.api.github_client import JsonObject

EVENTS_TABLE_SCHEMA: str = """
CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    timestamp TEXT NOT NULL,
    host TEXT NOT NULL,
    session_id TEXT,
    received_at TEXT NOT NULL,
    exported_at TEXT,
    event_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_waiting_for_export ON events (exported_at) WHERE exported_at IS NULL;
CREATE INDEX IF NOT EXISTS events_by_session_and_time ON events (session_id, timestamp);
"""

EventRow = tuple[str, str, str, str | None, str, str]


class EventStore(Protocol):
    lock: Lock

    def contains(self, event_id: str) -> bool: ...

    def add_events(self, identified_events: list[tuple[str, JsonObject]]) -> None: ...

    def read_unexported_events(self, limit: int) -> list[JsonObject]: ...

    def mark_events_exported(self, event_ids: list[str]) -> None: ...


class SqliteEventStore:
    def __init__(self, database_path: str) -> None:
        self.lock: Lock = Lock()
        self._connection: sqlite3.Connection = sqlite3.connect(database_path, check_same_thread=False)
        self._connection.execute("PRAGMA journal_mode=WAL")
        self._connection.executescript(EVENTS_TABLE_SCHEMA)

    def contains(self, event_id: str) -> bool:
        return self._connection.execute(
            "SELECT 1 FROM events WHERE event_id = ?", (event_id,)).fetchone() is not None

    def add_events(self, identified_events: list[tuple[str, JsonObject]]) -> None:
        received_at: str = current_utc_timestamp()
        with self._connection:
            self._connection.executemany(
                "INSERT INTO events (event_id, timestamp, host, session_id, received_at, event_json) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                [build_event_row(event_id, event, received_at) for event_id, event in identified_events])

    def read_unexported_events(self, limit: int) -> list[JsonObject]:
        with self.lock:
            event_json_rows: list[tuple[str]] = self._connection.execute(
                "SELECT event_json FROM events WHERE exported_at IS NULL ORDER BY rowid LIMIT ?", (limit,)).fetchall()
        return [json.loads(event_json) for (event_json,) in event_json_rows]

    def mark_events_exported(self, event_ids: list[str]) -> None:
        exported_at: str = current_utc_timestamp()
        with self.lock, self._connection:
            self._connection.executemany(
                "UPDATE events SET exported_at = ? WHERE event_id = ?",
                [(exported_at, event_id) for event_id in event_ids])

    def close(self) -> None:
        with self.lock:
            self._connection.close()


def current_utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_event_row(event_id: str, event: JsonObject, received_at: str) -> EventRow:
    session_id: str | None = event.get("agent", {}).get("session_id")
    return event_id, event["timestamp"], event["host"], session_id, received_at, json.dumps(event)
