"""Registry of typed application events, Socket.IO protocol events, and synthetic SDK events."""

from ..models import EventMetadata
from .models import SYNTHETIC_SDK_EVENTS


class EventRegistry:
    """In-memory catalog of typed, protocol, and synthetic SDK events."""

    def __init__(self, events: dict[str, EventMetadata]) -> None:
        self._events = dict(events)
        self._synthetic: dict[str, EventMetadata] = {
            name: EventMetadata(
                event_name=name,
                category="sdk_synthetic_event",
                direction="local",
                runtime_status="confirmed",
            )
            for name in sorted(SYNTHETIC_SDK_EVENTS)
            if name not in self._events
        }

    def __len__(self) -> int:
        return len(self._events)

    def get(self, name: str) -> EventMetadata | None:
        meta = self._events.get(name)
        if meta is not None:
            return meta
        return self._synthetic.get(name)

    def is_known(self, name: str) -> bool:
        return name in self._events or name in self._synthetic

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

    def list_synthetic(self) -> list[EventMetadata]:
        return sorted(
            self._synthetic.values(),
            key=lambda e: e.event_name,
        )
