"""Event registry, typed push event models, and async dispatcher."""

from .dispatcher import EventDispatcher, EventHandler, OverflowCallback, OverflowPolicy, TypedEventHandler
from .models import (
    EVENT_DOMAIN_MAP,
    AuthorizedEvent,
    ContactsEvent,
    PushEvent,
    SessionRevokedEvent,
    UnknownPushEvent,
    parse_push_event,
)
from .registry import EventRegistry

__all__ = [
    "AuthorizedEvent",
    "ContactsEvent",
    "EVENT_DOMAIN_MAP",
    "EventDispatcher",
    "EventHandler",
    "EventRegistry",
    "OverflowCallback",
    "OverflowPolicy",
    "PushEvent",
    "SessionRevokedEvent",
    "TypedEventHandler",
    "UnknownPushEvent",
    "parse_push_event",
]
