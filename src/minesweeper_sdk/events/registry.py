"""Registry of typed application events and Socket.IO protocol events."""

from ..models import EventMetadata


class EventRegistry:
    """In-memory catalog of typed and protocol events."""

    def __init__(self, events: dict[str, EventMetadata]) -> None:
        self._events = dict(events)

    def __len__(self) -> int:
        return len(self._events)

    def get(self, name: str) -> EventMetadata | None:
        return self._events.get(name)

    def is_known(self, name: str) -> bool:
        return name in self._events

    def list_typed(self) -> list[EventMetadata]:
        return sorted(
            (e for e in self._events.values() if e.category == "application_typed_event"),
            key=lambda e: e.event_name,
        )

    def list_protocol(self) -> list[EventMetadata]:
        return sorted(
            (e for e in self._events.values() if e.category == "protocol_control_event"),
            key=lambda e: e.event_name,
        )
