import pytest

from agent_watch.api.github_client import JsonObject
from agent_watch.api.ingestion.event_store import InMemoryEventStore

READ_LIMIT: int = 10


@pytest.fixture
def first_event() -> JsonObject:
    return {"event_id": "event-1"}


@pytest.fixture
def second_event() -> JsonObject:
    return {"event_id": "event-2"}


@pytest.fixture
def event_store_with_two_events(
        event_store: InMemoryEventStore, first_event: JsonObject, second_event: JsonObject) -> InMemoryEventStore:
    event_store.add_events([("event-1", first_event), ("event-2", second_event)])
    return event_store


def test_in_memory_event_store_does_not_contain_an_unadded_event_id(event_store: InMemoryEventStore) -> None:
    assert event_store.contains("event-1") is False


def test_in_memory_event_store_contains_an_added_event_id(
        event_store: InMemoryEventStore, first_event: JsonObject) -> None:
    event_store.add_events([("event-1", first_event)])

    assert event_store.contains("event-1") is True


def test_in_memory_event_store_read_unexported_events_returns_added_events_in_order(
        event_store_with_two_events: InMemoryEventStore, first_event: JsonObject, second_event: JsonObject) -> None:
    assert event_store_with_two_events.read_unexported_events(READ_LIMIT) == [first_event, second_event]


def test_in_memory_event_store_read_unexported_events_returns_at_most_the_limit(
        event_store_with_two_events: InMemoryEventStore, first_event: JsonObject) -> None:
    assert event_store_with_two_events.read_unexported_events(1) == [first_event]


def test_in_memory_event_store_read_unexported_events_leaves_the_events_unexported(
        event_store_with_two_events: InMemoryEventStore, first_event: JsonObject, second_event: JsonObject) -> None:
    event_store_with_two_events.read_unexported_events(READ_LIMIT)

    assert event_store_with_two_events.read_unexported_events(READ_LIMIT) == [first_event, second_event]


def test_in_memory_event_store_mark_events_exported_stops_returning_only_those_events(
        event_store_with_two_events: InMemoryEventStore, second_event: JsonObject) -> None:
    event_store_with_two_events.mark_events_exported(["event-1"])

    assert event_store_with_two_events.read_unexported_events(READ_LIMIT) == [second_event]


def test_in_memory_event_store_mark_events_exported_keeps_the_event_ids_seen(
        event_store_with_two_events: InMemoryEventStore) -> None:
    event_store_with_two_events.mark_events_exported(["event-1"])

    assert event_store_with_two_events.contains("event-1") is True
