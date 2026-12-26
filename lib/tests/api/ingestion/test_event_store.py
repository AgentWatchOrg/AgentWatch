import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterator

import pytest

from agent_watch.api.github_client import JsonObject
from agent_watch.api.ingestion.event_store import (
    EventRow, SqliteEventStore, build_event_row, current_utc_timestamp)

READ_LIMIT: int = 10
RECEIVED_AT: str = "2026-12-17T12:00:00+00:00"


@pytest.fixture
def event_store_with_two_events(
        event_store: SqliteEventStore, valid_process_exec_event: JsonObject,
        valid_file_access_event: JsonObject) -> SqliteEventStore:
    event_store.add_events([(valid_process_exec_event["event_id"], valid_process_exec_event),
                            (valid_file_access_event["event_id"], valid_file_access_event)])
    return event_store


@pytest.fixture
def event_database_path(tmp_path: Path) -> str:
    return str(tmp_path / "events.sqlite3")


@pytest.fixture
def file_event_store(event_database_path: str) -> Iterator[SqliteEventStore]:
    file_backed_event_store: SqliteEventStore = SqliteEventStore(event_database_path)
    yield file_backed_event_store
    file_backed_event_store.close()


def read_stored_columns(event_database_path: str, event_id: str) -> tuple[str, str, str | None, str | None]:
    with sqlite3.connect(event_database_path) as inspecting_connection:
        stored_columns: tuple[str, str, str | None, str | None] = inspecting_connection.execute(
            "SELECT timestamp, host, session_id, exported_at FROM events WHERE event_id = ?", (event_id,)).fetchone()
    return stored_columns


def test_sqlite_event_store_does_not_contain_an_unadded_event_id(
        event_store: SqliteEventStore, valid_process_exec_event: JsonObject) -> None:
    assert event_store.contains(valid_process_exec_event["event_id"]) is False


def test_sqlite_event_store_contains_an_added_event_id(
        event_store_with_two_events: SqliteEventStore, valid_process_exec_event: JsonObject) -> None:
    assert event_store_with_two_events.contains(valid_process_exec_event["event_id"]) is True


def test_sqlite_event_store_add_events_stores_the_columns_used_to_find_events(
        file_event_store: SqliteEventStore, event_database_path: str, valid_process_exec_event: JsonObject) -> None:
    file_event_store.add_events([(valid_process_exec_event["event_id"], valid_process_exec_event)])

    assert read_stored_columns(event_database_path, valid_process_exec_event["event_id"]) == (
        valid_process_exec_event["timestamp"], valid_process_exec_event["host"],
        valid_process_exec_event["agent"]["session_id"], None)


def test_sqlite_event_store_add_events_adds_nothing_when_one_event_is_already_stored(
        event_store_with_two_events: SqliteEventStore, valid_process_exec_event: JsonObject,
        valid_network_connect_event: JsonObject) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        event_store_with_two_events.add_events([
            (valid_network_connect_event["event_id"], valid_network_connect_event),
            (valid_process_exec_event["event_id"], valid_process_exec_event)])

    assert event_store_with_two_events.contains(valid_network_connect_event["event_id"]) is False


def test_sqlite_event_store_read_unexported_events_returns_added_events_in_order(
        event_store_with_two_events: SqliteEventStore, valid_process_exec_event: JsonObject,
        valid_file_access_event: JsonObject) -> None:
    assert event_store_with_two_events.read_unexported_events(READ_LIMIT) == [
        valid_process_exec_event, valid_file_access_event]


def test_sqlite_event_store_read_unexported_events_returns_at_most_the_limit(
        event_store_with_two_events: SqliteEventStore, valid_process_exec_event: JsonObject) -> None:
    assert event_store_with_two_events.read_unexported_events(1) == [valid_process_exec_event]


def test_sqlite_event_store_read_unexported_events_leaves_the_events_unexported(
        event_store_with_two_events: SqliteEventStore, valid_process_exec_event: JsonObject,
        valid_file_access_event: JsonObject) -> None:
    event_store_with_two_events.read_unexported_events(READ_LIMIT)

    assert event_store_with_two_events.read_unexported_events(READ_LIMIT) == [
        valid_process_exec_event, valid_file_access_event]


def test_sqlite_event_store_mark_events_exported_stops_returning_only_those_events(
        event_store_with_two_events: SqliteEventStore, valid_process_exec_event: JsonObject,
        valid_file_access_event: JsonObject) -> None:
    event_store_with_two_events.mark_events_exported([valid_process_exec_event["event_id"]])

    assert event_store_with_two_events.read_unexported_events(READ_LIMIT) == [valid_file_access_event]


def test_sqlite_event_store_mark_events_exported_keeps_the_event(
        event_store_with_two_events: SqliteEventStore, valid_process_exec_event: JsonObject) -> None:
    event_store_with_two_events.mark_events_exported([valid_process_exec_event["event_id"]])

    assert event_store_with_two_events.contains(valid_process_exec_event["event_id"]) is True


def test_sqlite_event_store_mark_events_exported_records_when(
        file_event_store: SqliteEventStore, event_database_path: str, valid_process_exec_event: JsonObject) -> None:
    file_event_store.add_events([(valid_process_exec_event["event_id"], valid_process_exec_event)])

    file_event_store.mark_events_exported([valid_process_exec_event["event_id"]])

    assert read_stored_columns(event_database_path, valid_process_exec_event["event_id"])[3] is not None


def test_sqlite_event_store_keeps_events_after_a_restart(
        file_event_store: SqliteEventStore, event_database_path: str, valid_process_exec_event: JsonObject,
        valid_file_access_event: JsonObject) -> None:
    file_event_store.add_events([(valid_process_exec_event["event_id"], valid_process_exec_event),
                                 (valid_file_access_event["event_id"], valid_file_access_event)])
    file_event_store.mark_events_exported([valid_process_exec_event["event_id"]])
    file_event_store.close()

    reopened_event_store: SqliteEventStore = SqliteEventStore(event_database_path)

    assert reopened_event_store.contains(valid_process_exec_event["event_id"]) is True
    assert reopened_event_store.read_unexported_events(READ_LIMIT) == [valid_file_access_event]
    reopened_event_store.close()


def test_sqlite_event_store_uses_write_ahead_logging_for_a_file_database(
        file_event_store: SqliteEventStore, event_database_path: str) -> None:
    with sqlite3.connect(event_database_path) as inspecting_connection:
        assert inspecting_connection.execute("PRAGMA journal_mode").fetchone() == ("wal",)


def test_sqlite_event_store_close_closes_the_connection(event_database_path: str) -> None:
    closed_event_store: SqliteEventStore = SqliteEventStore(event_database_path)

    closed_event_store.close()

    with pytest.raises(sqlite3.ProgrammingError):
        closed_event_store.contains("event-1")


def test_current_utc_timestamp_is_a_timezone_aware_utc_time() -> None:
    assert datetime.fromisoformat(current_utc_timestamp()).utcoffset() == timedelta(0)


@pytest.mark.parametrize(("fixture_name", "expected_session_id"), [
    ("valid_process_exec_event", "agent-session-001"),
    ("valid_file_access_event", None),
], ids=["known_session", "unknown_session"])
def test_build_event_row_extracts_the_columns_used_to_find_events(
        fixture_name: str, expected_session_id: str | None, request: pytest.FixtureRequest) -> None:
    event: JsonObject = request.getfixturevalue(fixture_name)

    event_row: EventRow = build_event_row(event["event_id"], event, RECEIVED_AT)

    assert event_row[:5] == (event["event_id"], event["timestamp"], event["host"], expected_session_id, RECEIVED_AT)
