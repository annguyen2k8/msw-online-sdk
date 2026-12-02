"""Typed push event models, domain mapping, and parser for real-time Socket.IO events."""

from dataclasses import dataclass, field
from typing import Any

EVENT_DOMAIN_MAP: dict[str, str] = {
    "authorized": "auth",
    "session_revoked": "auth",
    "connect": "protocol",
    "connect_error": "protocol",
    "disconnect": "protocol",
    "p": "protocol",
    "request": "protocol",
    "response": "protocol",
    "server_error": "protocol",
    "client_version_changed": "protocol",
    "NotFoundEvent": "protocol",
    "OldVersionEvent": "protocol",
    "TooManyRequestsEvent": "protocol",
    "ApiEvent": "protocol",
    "SkipEvent": "protocol",
    "ContactsEvent": "chat",
    "InitChatEvent": "chat",
    "LoadMoreEvent": "chat",
    "ChatLoadMoreEvent": "chat",
    "NewMessageEvent": "chat",
    "RemoveMessageEvent": "chat",
    "MarkMessageEvent": "chat",
    "NewChannelEvent": "chat",
    "ChatGlobalBanEvent": "chat",
    "ChatGmNoticeEvent": "chat",
    "ChatIpBanEvent": "chat",
    "ChatUserBanEvent": "chat",
    "ChatWaitEvent": "chat",
    "DuelCreatedEvent": "multiplayer",
    "DuelReconnectEvent": "multiplayer",
    "DuelStartEvent": "multiplayer",
    "GameClickEvent": "gameplay",
    "Game2ClickEvent": "gameplay",
    "GameDdosEvent": "gameplay",
    "GameHintEvent": "gameplay",
    "GameHintsNotAllowedEvent": "gameplay",
    "GameLockEvent": "gameplay",
    "GameMaintenanceEvent": "gameplay",
    "GameNewTicketEvent": "gameplay",
    "GameNotFoundEvent": "gameplay",
    "GameReloadEvent": "gameplay",
    "GameResultEvent": "gameplay",
    "GameWatchersEvent": "gameplay",
    "InitGameEvent": "gameplay",
    "InitGame2Event": "gameplay",
    "EnterGameEvent": "gameplay",
    "JoinGameEvent": "gameplay",
    "StartNewGameSameLevelEvent": "gameplay",
    "QuestCompletedEvent": "quests",
    "NewSpecialOfferEvent": "shop",
    "SuccessTradesEvent": "marketplace",
    "SuccessExchangesEvent": "marketplace",
    "MarketBanEvent": "marketplace",
    "MarketDisabledEvent": "marketplace",
    "ExchangeBanEvent": "marketplace",
    "StatisticsDisabledEvent": "leaderboards",
    "InvoicePaidEvent": "account",
    "PaymentUnavailableEvent": "account",
}


@dataclass(frozen=True, slots=True)
class PushEvent:
    """Base typed representation of a server-emitted Socket.IO event."""

    event_name: str
    payload: Any
    category: str = "application_typed_event"
    known: bool = True
    domain: str = "general"

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_name": self.event_name,
            "category": self.category,
            "known": self.known,
            "domain": self.domain,
            "payload": self.payload,
        }


@dataclass(frozen=True, slots=True)
class AuthorizedEvent(PushEvent):
    """Typed model for protocol 'authorized' event (redacts ticket)."""

    session_id: int | None = None
    ticket_expires_at_ms: int | None = None


@dataclass(frozen=True, slots=True)
class SessionRevokedEvent(PushEvent):
    """Typed model for protocol 'session_revoked' event."""

    session_id: int | None = None
    reason: int | None = None


@dataclass(frozen=True, slots=True)
class ContactsEvent(PushEvent):
    """Typed model for chat 'ContactsEvent'."""

    contacts: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class UnknownPushEvent(PushEvent):
    """Fallback model for unrecognized push event names."""

    known: bool = False
    category: str = "unknown"
    domain: str = "unknown"


def parse_push_event(
    event_name: str,
    payload: Any,
    *,
    known: bool = True,
    category: str = "application_typed_event",
) -> PushEvent:
    """Parse a raw Socket.IO event into a typed PushEvent without exposing secrets."""
    if not known:
        return UnknownPushEvent(event_name=event_name, payload=payload)

    domain = EVENT_DOMAIN_MAP.get(event_name, "general")

    if event_name == "authorized" and isinstance(payload, dict):
        redacted = {k: v for k, v in payload.items() if k != "ticket"}
        return AuthorizedEvent(
            event_name=event_name,
            payload=redacted,
            category=category,
            known=True,
            domain=domain,
            session_id=payload.get("sessionId"),
            ticket_expires_at_ms=payload.get("ticketExpiresAt"),
        )

    if event_name == "session_revoked" and isinstance(payload, dict):
        return SessionRevokedEvent(
            event_name=event_name,
            payload=payload,
            category=category,
            known=True,
            domain=domain,
            session_id=payload.get("sessionId"),
            reason=payload.get("reason"),
        )

    if event_name == "ContactsEvent":
        contacts = [c for c in payload if isinstance(c, dict)] if isinstance(payload, list) else []
        return ContactsEvent(
            event_name=event_name,
            payload=payload,
            category=category,
            known=True,
            domain=domain,
            contacts=contacts,
        )

    return PushEvent(
        event_name=event_name,
        payload=payload,
        category=category,
        known=True,
        domain=domain,
    )
