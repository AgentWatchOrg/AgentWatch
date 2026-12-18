from threading import Lock
from typing import Protocol

from agent_watch.api.github_client import JsonObject


class EventStore(Protocol):
    lock: Lock

    def contains(self, event_id: str) -> bool: ...

    def add_events(self, identified_events: list[tuple[str, JsonObject]]) -> None: ...

    def read_unexported_events(self, limit: int) -> list[JsonObject]: ...

    def mark_events_exported(self, event_ids: list[str]) -> None: ...


class InMemoryEventStore:
    def __init__(self) -> None:
        self.lock: Lock = Lock()
        self._seen_event_ids: set[str] = set()
        self._unexported_events_by_id: dict[str, JsonObject] = {}

    def contains(self, event_id: str) -> bool:
        return event_id in self._seen_event_ids

    def add_events(self, identified_events: list[tuple[str, JsonObject]]) -> None:
        for event_id, event in identified_events:
            self._seen_event_ids.add(event_id)
            self._unexported_events_by_id[event_id] = event

    def read_unexported_events(self, limit: int) -> list[JsonObject]:
        with self.lock:
            return list(self._unexported_events_by_id.values())[:limit]

    def mark_events_exported(self, event_ids: list[str]) -> None:
        with self.lock:
            for event_id in event_ids:
                self._unexported_events_by_id.pop(event_id, None)
