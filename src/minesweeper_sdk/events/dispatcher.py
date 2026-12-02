"""Async event subscription, domain routing, async streaming, validation, and dispatch."""

import asyncio
from collections import defaultdict
from collections.abc import Callable
import inspect
import json
from typing import Any, Literal

from ..exceptions import StreamOverflowError
from .models import PushEvent, parse_push_event
from .registry import EventRegistry

EventHandler = Callable[[str, Any], Any]
TypedEventHandler = Callable[[PushEvent], Any]
OverflowPolicy = Literal["drop_oldest", "drop_newest", "raise"]
OverflowCallback = Callable[[str, int], Any]


class EventDispatcher:
    """Dispatches application push events, protocol events, and unknown events."""

    def __init__(
        self,
        registry: EventRegistry,
        *,
        deduplicate_consecutive: bool = False,
        on_overflow: OverflowCallback | None = None,
    ) -> None:
        self._registry = registry
        self._handlers: dict[str, list[EventHandler]] = defaultdict(list)
        self._typed_handlers: dict[str, list[TypedEventHandler]] = defaultdict(list)
        self._domain_handlers: dict[str, list[TypedEventHandler]] = defaultdict(list)
        self._all_handlers: list[TypedEventHandler] = []
        self._unknown_handlers: list[EventHandler] = []
        self._deduplicate_consecutive = deduplicate_consecutive
        self._last_signature: tuple[str, str] | None = None
        self._on_overflow = on_overflow
        self.dispatched_count = 0
        self.dropped_count = 0
        self.overflow_count = 0

    @property
    def subscriber_count(self) -> int:
        """Total active subscriber callbacks across all channels (for leak checks)."""
        return (
            sum(len(v) for v in self._handlers.values())
            + sum(len(v) for v in self._typed_handlers.values())
            + sum(len(v) for v in self._domain_handlers.values())
            + len(self._all_handlers)
            + len(self._unknown_handlers)
        )

    def validate_event(self, event_name: str, payload: Any) -> bool:
        """Check whether event_name is in the catalog and payload has a valid JSON-compatible shape."""
        if not self._registry.is_known(event_name):
            return False
        return payload is None or isinstance(payload, (dict, list, str, int, float, bool))

    def subscribe(self, event_name: str, handler: EventHandler) -> Callable[[], None]:
        """Register a sync or async handler and return an idempotent unsubscribe callback."""
        self._handlers[event_name].append(handler)
        unsubscribed = False

        def unsubscribe() -> None:
            nonlocal unsubscribed
            if unsubscribed:
                return
            unsubscribed = True
            lst = self._handlers.get(event_name)
            if lst is not None and handler in lst:
                lst.remove(handler)
                if not lst:
                    del self._handlers[event_name]

        return unsubscribe

    def subscribe_typed(self, event_name: str, handler: TypedEventHandler) -> Callable[[], None]:
        """Register a handler receiving a parsed PushEvent for event_name."""
        self._typed_handlers[event_name].append(handler)
        unsubscribed = False

        def unsubscribe() -> None:
            nonlocal unsubscribed
            if unsubscribed:
                return
            unsubscribed = True
            lst = self._typed_handlers.get(event_name)
            if lst is not None and handler in lst:
                lst.remove(handler)
                if not lst:
                    del self._typed_handlers[event_name]

        return unsubscribe

    def subscribe_domain(self, domain: str, handler: TypedEventHandler) -> Callable[[], None]:
        """Register a handler receiving all typed PushEvents belonging to a domain."""
        self._domain_handlers[domain].append(handler)
        unsubscribed = False

        def unsubscribe() -> None:
            nonlocal unsubscribed
            if unsubscribed:
                return
            unsubscribed = True
            lst = self._domain_handlers.get(domain)
            if lst is not None and handler in lst:
                lst.remove(handler)
                if not lst:
                    del self._domain_handlers[domain]

        return unsubscribe

    def subscribe_all(self, handler: TypedEventHandler) -> Callable[[], None]:
        """Register a handler receiving all events as typed PushEvent instances."""
        self._all_handlers.append(handler)
        unsubscribed = False

        def unsubscribe() -> None:
            nonlocal unsubscribed
            if unsubscribed:
                return
            unsubscribed = True
            if handler in self._all_handlers:
                self._all_handlers.remove(handler)

        return unsubscribe

    def subscribe_unknown(self, handler: EventHandler) -> Callable[[], None]:
        """Register a fallback handler for unrecognized event names."""
        self._unknown_handlers.append(handler)
        unsubscribed = False

        def unsubscribe() -> None:
            nonlocal unsubscribed
            if unsubscribed:
                return
            unsubscribed = True
            if handler in self._unknown_handlers:
                self._unknown_handlers.remove(handler)

        return unsubscribe

    def stream(
        self,
        *,
        event_name: str | None = None,
        domain: str | None = None,
        max_queue: int = 256,
        overflow_policy: OverflowPolicy = "drop_oldest",
    ) -> "_EventStream":
        """Create an async event stream subscribing immediately with configurable overflow policy."""
        return _EventStream(
            self,
            event_name=event_name,
            domain=domain,
            max_queue=max_queue,
            overflow_policy=overflow_policy,
        )

    async def _invoke(self, fn: Callable[..., Any], *args: Any) -> None:
        res = fn(*args)
        if inspect.isawaitable(res):
            await res

    async def dispatch(self, event_name: str, payload: Any) -> None:
        """Invoke registered raw, typed, domain, all-event, and unknown-event handlers safely."""
        if self._deduplicate_consecutive:
            try:
                sig = (event_name, json.dumps(payload, sort_keys=True, default=str))
            except TypeError:
                sig = (event_name, repr(payload))
            if sig == self._last_signature:
                return
            self._last_signature = sig

        self.dispatched_count += 1
        meta = self._registry.get(event_name)
        known = meta is not None
        category = meta.category if meta is not None else "unknown"
        typed_event = parse_push_event(event_name, payload, known=known, category=category)

        raw_targets = list(self._handlers.get(event_name, ()))
        if not raw_targets and not known:
            for handler in list(self._unknown_handlers):
                await self._invoke(handler, event_name, payload)
        else:
            for handler in raw_targets:
                await self._invoke(handler, event_name, payload)

        for typed_handler in list(self._typed_handlers.get(event_name, ())):
            await self._invoke(typed_handler, typed_event)

        for domain_handler in list(self._domain_handlers.get(typed_event.domain, ())):
            await self._invoke(domain_handler, typed_event)

        for all_handler in list(self._all_handlers):
            await self._invoke(all_handler, typed_event)

    def clear(self) -> None:
        self._handlers.clear()
        self._typed_handlers.clear()
        self._domain_handlers.clear()
        self._all_handlers.clear()
        self._unknown_handlers.clear()
        self._last_signature = None


class _EventStream:
    """Async iterator & context manager for EventDispatcher.stream()."""

    def __init__(
        self,
        dispatcher: EventDispatcher,
        *,
        event_name: str | None,
        domain: str | None,
        max_queue: int,
        overflow_policy: OverflowPolicy,
    ) -> None:
        self._dispatcher = dispatcher
        self._max_queue = max(1, max_queue)
        self._overflow_policy = overflow_policy
        self._queue: asyncio.Queue[PushEvent] = asyncio.Queue(maxsize=self._max_queue)
        self._overflow_exc: StreamOverflowError | None = None
        self._closed = False

        if event_name is not None:
            self._unsub = dispatcher.subscribe_typed(event_name, self._enqueue)
        elif domain is not None:
            self._unsub = dispatcher.subscribe_domain(domain, self._enqueue)
        else:
            self._unsub = dispatcher.subscribe_all(self._enqueue)

    def _enqueue(self, ev: PushEvent) -> None:
        if self._closed:
            return
        if self._queue.full():
            self._dispatcher.overflow_count += 1
            if self._dispatcher._on_overflow is not None:
                self._dispatcher._on_overflow(ev.event_name, self._dispatcher.overflow_count)
            if self._overflow_policy == "drop_newest":
                self._dispatcher.dropped_count += 1
                return
            if self._overflow_policy == "raise":
                self._dispatcher.dropped_count += 1
                self._overflow_exc = StreamOverflowError(
                    f"Event stream queue full (max_queue={self._max_queue}) on {ev.event_name}"
                )
                return
            try:
                self._queue.get_nowait()
                self._dispatcher.dropped_count += 1
            except asyncio.QueueEmpty:
                pass
        self._queue.put_nowait(ev)

    def __aiter__(self) -> "_EventStream":
        return self

    async def __anext__(self) -> PushEvent:
        if self._closed:
            raise StopAsyncIteration
        if self._overflow_exc is not None:
            exc = self._overflow_exc
            self._overflow_exc = None
            raise exc
        ev = await self._queue.get()
        if self._overflow_exc is not None:
            exc = self._overflow_exc
            self._overflow_exc = None
            raise exc
        return ev

    async def aclose(self) -> None:
        if not self._closed:
            self._closed = True
            self._unsub()

    async def __aenter__(self) -> "_EventStream":
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self.aclose()
