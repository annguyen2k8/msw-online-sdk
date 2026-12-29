"""Typed push event models, domain mapping, and parser for real-time Socket.IO events."""

from dataclasses import dataclass, field
from typing import Any

SYNTHETIC_SDK_EVENTS: frozenset[str] = frozenset({
    "client_version_changed",
    "server_selection_changed",
    "server_selection_apply_failed",
    "server_selection_failover",
})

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
    "server_selection_changed": "servers",
    "server_selection_apply_failed": "servers",
    "server_selection_failover": "servers",
    "NotFoundEvent": "protocol",
    "OldVersionEvent": "protocol",
    "TooManyRequestsEvent": "protocol",
    "ApiEvent": "protocol",
    "SkipEvent": "protocol",
    "ContactsEvent": "chat",
    "InitChatEvent": "chat",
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

_CHAT_BAN_EVENTS: dict[str, str] = {
    "ChatIpBanEvent": "ip",
    "ChatUserBanEvent": "user",
    "ChatGlobalBanEvent": "global",
}

_GAME_STATE_ALERT_EVENTS: frozenset[str] = frozenset({
    "GameDdosEvent",
    "GameMaintenanceEvent",
    "GameNotFoundEvent",
    "GameLockEvent",
    "GameReloadEvent",
    "GameNewTicketEvent",
    "GameHintsNotAllowedEvent",
    "StartNewGameSameLevelEvent",
    "EnterGameEvent",
    "JoinGameEvent",
})

_SERVER_SELECTION_EVENTS: frozenset[str] = frozenset({
    "server_selection_changed",
    "server_selection_apply_failed",
    "server_selection_failover",
})


def _as_int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _as_num(value: Any) -> int | float | None:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _as_bool(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def _as_str(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def _as_dict(value: Any) -> dict[str, Any] | None:
    return value if isinstance(value, dict) else None


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _elem(seq: list[Any], index: int) -> Any:
    return seq[index] if index < len(seq) else None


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
class ConnectEvent(PushEvent):
    """Typed model for Socket.IO 'connect' lifecycle event."""

    sid: str | None = None


@dataclass(frozen=True, slots=True)
class DisconnectEvent(PushEvent):
    """Typed model for Socket.IO 'disconnect' lifecycle event."""

    reason: str | None = None


@dataclass(frozen=True, slots=True)
class ConnectErrorEvent(PushEvent):
    """Typed model for Socket.IO 'connect_error' lifecycle event."""

    message: str | None = None
    code: str | None = None


@dataclass(frozen=True, slots=True)
class ServerErrorEvent(PushEvent):
    """Typed model for protocol 'server_error' event."""

    message: str | None = None


@dataclass(frozen=True, slots=True)
class OldVersionEvent(PushEvent):
    """Typed model for 'OldVersionEvent'."""


@dataclass(frozen=True, slots=True)
class TooManyRequestsEvent(PushEvent):
    """Typed model for 'TooManyRequestsEvent'."""


@dataclass(frozen=True, slots=True)
class NotFoundEvent(PushEvent):
    """Typed model for 'NotFoundEvent'."""


@dataclass(frozen=True, slots=True)
class StatisticsDisabledEvent(PushEvent):
    """Typed model for 'StatisticsDisabledEvent'."""


@dataclass(frozen=True, slots=True)
class ClientVersionChangedEvent(PushEvent):
    """Typed model for synthetic SDK 'client_version_changed' event."""

    previous_version: int | None = None
    active_version: int | None = None
    discovered_version: int | None = None
    configured_version: int | None = None
    source: str | None = None
    reason: str | None = None
    requires_caller_retry: bool | None = None


@dataclass(frozen=True, slots=True)
class ServerSelectionEvent(PushEvent):
    """Typed model for synthetic SDK 'server_selection_*' events."""

    role: str | None = None
    server_preference: str | None = None
    selected_game_server: str | None = None
    resolved_game_instance: str | None = None
    from_node: str | None = None
    switched: bool | None = None
    reason: str | None = None
    session_portability: str | None = None


@dataclass(frozen=True, slots=True)
class SuccessTradesEvent(PushEvent):
    """Typed model for marketplace 'SuccessTradesEvent' (payload: [count])."""

    count: int | None = None


@dataclass(frozen=True, slots=True)
class SuccessExchangesEvent(PushEvent):
    """Typed model for marketplace 'SuccessExchangesEvent' (payload: [has_unviewed])."""

    has_unviewed: bool | int | None = None


@dataclass(frozen=True, slots=True)
class MarketDisabledEvent(PushEvent):
    """Typed model for marketplace 'MarketDisabledEvent'."""


@dataclass(frozen=True, slots=True)
class MarketBanEvent(PushEvent):
    """Typed model for marketplace 'MarketBanEvent'."""


@dataclass(frozen=True, slots=True)
class ExchangeBanEvent(PushEvent):
    """Typed model for marketplace 'ExchangeBanEvent'."""


@dataclass(frozen=True, slots=True)
class ContactsEvent(PushEvent):
    """Typed model for chat 'ContactsEvent'."""

    contacts: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class InitChatEvent(PushEvent):
    """Typed model for chat 'InitChatEvent' (payload: [channels, messages, ...])."""

    channels: Any = None
    messages: Any = None


@dataclass(frozen=True, slots=True)
class ChatLoadMoreEvent(PushEvent):
    """Typed model for chat 'ChatLoadMoreEvent' (payload: [channel_id, messages, ...])."""

    channel_id: Any = None
    messages: list[Any] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class NewMessageEvent(PushEvent):
    """Typed model for chat 'NewMessageEvent' (payload: [message])."""

    message: dict[str, Any] | None = None
    channel_id: Any = None


@dataclass(frozen=True, slots=True)
class RemoveMessageEvent(PushEvent):
    """Typed model for chat 'RemoveMessageEvent' (payload: [message_id, channel_id, is_deleted])."""

    message_id: Any = None
    channel_id: Any = None
    is_deleted: bool | None = None


@dataclass(frozen=True, slots=True)
class MarkMessageEvent(PushEvent):
    """Typed model for chat 'MarkMessageEvent' (payload: [message_id, channel_id, is_marked])."""

    message_id: Any = None
    channel_id: Any = None
    is_marked: bool | None = None


@dataclass(frozen=True, slots=True)
class NewChannelEvent(PushEvent):
    """Typed model for chat 'NewChannelEvent' (payload: [channel, messages, switch_to])."""

    channel: dict[str, Any] | None = None
    messages: list[Any] = field(default_factory=list)
    switch_to: bool | None = None


@dataclass(frozen=True, slots=True)
class ChatBanEvent(PushEvent):
    """Typed model for chat ban events ('ChatIpBanEvent', 'ChatUserBanEvent', 'ChatGlobalBanEvent')."""

    ban_type: str = ""
    user_id: int | None = None
    duration: Any = None
    hide_username: bool | None = None


@dataclass(frozen=True, slots=True)
class ChatGmNoticeEvent(PushEvent):
    """Typed model for chat 'ChatGmNoticeEvent' (payload: [target, action])."""

    target: Any = None
    action: str | None = None


@dataclass(frozen=True, slots=True)
class ChatWaitEvent(PushEvent):
    """Typed model for chat 'ChatWaitEvent' (payload: [channel_id, wait_ms])."""

    channel_id: Any = None
    wait_ms: int | float | None = None


@dataclass(frozen=True, slots=True)
class GameResultEvent(PushEvent):
    """Typed model for gameplay 'GameResultEvent' (payload: [game_id, ..., game, ...])."""

    game_id: int | None = None
    game: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class GameWatchersEvent(PushEvent):
    """Typed model for gameplay 'GameWatchersEvent' (payload: [game_id, watchers])."""

    game_id: int | None = None
    watchers: list[Any] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class GameHintEvent(PushEvent):
    """Typed model for gameplay 'GameHintEvent' (payload: [game_id, hint, ...])."""

    game_id: int | None = None
    hint: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class GameClickEvent(PushEvent):
    """Typed model for gameplay 'GameClickEvent' and 'Game2ClickEvent'."""

    game_id: int | None = None
    click: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class InitGameEvent(PushEvent):
    """Typed model for gameplay 'InitGameEvent' and 'InitGame2Event'."""

    game_id: int | None = None
    game: Any = None


@dataclass(frozen=True, slots=True)
class GameStateAlertEvent(PushEvent):
    """Typed model for gameplay state/alert events."""

    game_id: int | None = None


@dataclass(frozen=True, slots=True)
class DuelEvent(PushEvent):
    """Typed model for multiplayer 'DuelCreatedEvent', 'DuelReconnectEvent', and 'DuelStartEvent'."""

    game_id: int | None = None
    user_id: int | None = None


@dataclass(frozen=True, slots=True)
class QuestCompletedEvent(PushEvent):
    """Typed model for quests 'QuestCompletedEvent' (payload: [quest_id])."""

    quest_id: Any = None


@dataclass(frozen=True, slots=True)
class NewSpecialOfferEvent(PushEvent):
    """Typed model for shop 'NewSpecialOfferEvent' (payload: [offers])."""

    offers: list[Any] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class InvoicePaidEvent(PushEvent):
    """Typed model for account 'InvoicePaidEvent' (payload: [invoice, ...])."""

    invoice: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class PaymentUnavailableEvent(PushEvent):
    """Typed model for account 'PaymentUnavailableEvent'."""


@dataclass(frozen=True, slots=True)
class UnknownPushEvent(PushEvent):
    """Fallback model for unrecognized push event names."""

    known: bool = False
    category: str = "unknown"
    domain: str = "unknown"


_SIMPLE_EVENT_CLASSES: dict[str, type[PushEvent]] = {
    "OldVersionEvent": OldVersionEvent,
    "TooManyRequestsEvent": TooManyRequestsEvent,
    "NotFoundEvent": NotFoundEvent,
    "StatisticsDisabledEvent": StatisticsDisabledEvent,
    "MarketDisabledEvent": MarketDisabledEvent,
    "MarketBanEvent": MarketBanEvent,
    "ExchangeBanEvent": ExchangeBanEvent,
    "PaymentUnavailableEvent": PaymentUnavailableEvent,
}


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

    if event_name == "authorized":
        if isinstance(payload, dict):
            redacted = {k: v for k, v in payload.items() if k != "ticket"}
            return AuthorizedEvent(
                event_name=event_name,
                category=category,
                known=True,
                domain=domain,
                payload=redacted,
                session_id=payload.get("sessionId"),
                ticket_expires_at_ms=payload.get("ticketExpiresAt"),
            )
        return AuthorizedEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
        )

    if event_name == "session_revoked":
        data = _as_dict(payload)
        return SessionRevokedEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            session_id=data.get("sessionId") if data is not None else None,
            reason=data.get("reason") if data is not None else None,
        )

    if event_name == "connect":
        data = _as_dict(payload)
        return ConnectEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            sid=_as_str(data.get("sid")) if data is not None else None,
        )

    if event_name == "disconnect":
        data = _as_dict(payload)
        reason = _as_str(payload) if isinstance(payload, str) else (_as_str(data.get("reason")) if data else None)
        return DisconnectEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            reason=reason,
        )

    if event_name == "connect_error":
        data = _as_dict(payload)
        inner = _as_dict(data.get("data")) if data is not None else None
        return ConnectErrorEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            message=_as_str(data.get("message")) if data is not None else _as_str(payload),
            code=_as_str(inner.get("code")) if inner is not None else None,
        )

    if event_name == "server_error":
        data = _as_dict(payload)
        msg = _as_str(payload) if isinstance(payload, str) else (_as_str(data.get("message")) if data else None)
        return ServerErrorEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            message=msg,
        )

    if event_name == "client_version_changed":
        data = _as_dict(payload) or {}
        return ClientVersionChangedEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            previous_version=_as_int(data.get("previous_version")),
            active_version=_as_int(data.get("active_version")),
            discovered_version=_as_int(data.get("discovered_version")),
            configured_version=_as_int(data.get("configured_version")),
            source=_as_str(data.get("source")),
            reason=_as_str(data.get("reason")),
            requires_caller_retry=_as_bool(data.get("requires_caller_retry")),
        )

    if event_name in _SERVER_SELECTION_EVENTS:
        data = _as_dict(payload) or {}
        return ServerSelectionEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            role=_as_str(data.get("role")),
            server_preference=_as_str(data.get("server_preference")),
            selected_game_server=_as_str(data.get("selected_game_server")),
            resolved_game_instance=_as_str(data.get("resolved_game_instance")),
            from_node=_as_str(data.get("from_node")),
            switched=_as_bool(data.get("switched")),
            reason=_as_str(data.get("reason")),
            session_portability=_as_str(data.get("session_portability")),
        )

    simple_cls = _SIMPLE_EVENT_CLASSES.get(event_name)
    if simple_cls is not None:
        return simple_cls(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
        )

    items = _as_list(payload)

    if event_name == "SuccessTradesEvent":
        return SuccessTradesEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            count=_as_int(_elem(items, 0)),
        )

    if event_name == "SuccessExchangesEvent":
        first = _elem(items, 0)
        val: bool | int | None = first if isinstance(first, (bool, int)) else None
        return SuccessExchangesEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            has_unviewed=val,
        )

    if event_name == "ContactsEvent":
        contacts = [c for c in items if isinstance(c, dict)]
        return ContactsEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            contacts=contacts,
        )

    if event_name == "InitChatEvent":
        return InitChatEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            channels=_elem(items, 0),
            messages=_elem(items, 1),
        )

    if event_name == "ChatLoadMoreEvent":
        return ChatLoadMoreEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            channel_id=_elem(items, 0),
            messages=_as_list(_elem(items, 1)),
        )

    if event_name == "NewMessageEvent":
        msg_obj = _as_dict(_elem(items, 0))
        return NewMessageEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            message=msg_obj,
            channel_id=msg_obj.get("channelId") if msg_obj is not None else None,
        )

    if event_name == "RemoveMessageEvent":
        return RemoveMessageEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            message_id=_elem(items, 0),
            channel_id=_elem(items, 1),
            is_deleted=_as_bool(_elem(items, 2)),
        )

    if event_name == "MarkMessageEvent":
        return MarkMessageEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            message_id=_elem(items, 0),
            channel_id=_elem(items, 1),
            is_marked=_as_bool(_elem(items, 2)),
        )

    if event_name == "NewChannelEvent":
        return NewChannelEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            channel=_as_dict(_elem(items, 0)),
            messages=_as_list(_elem(items, 1)),
            switch_to=_as_bool(_elem(items, 2)),
        )

    if event_name in _CHAT_BAN_EVENTS:
        ban_type = _CHAT_BAN_EVENTS[event_name]
        if ban_type == "user":
            return ChatBanEvent(
                event_name=event_name,
                category=category,
                known=True,
                domain=domain,
                payload=payload,
                ban_type=ban_type,
                duration=_elem(items, 0),
            )
        if ban_type == "global":
            return ChatBanEvent(
                event_name=event_name,
                category=category,
                known=True,
                domain=domain,
                payload=payload,
                ban_type=ban_type,
                user_id=_as_int(_elem(items, 0)),
                hide_username=_as_bool(_elem(items, 1)),
            )
        return ChatBanEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            ban_type=ban_type,
        )

    if event_name == "ChatGmNoticeEvent":
        return ChatGmNoticeEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            target=_elem(items, 0),
            action=_as_str(_elem(items, 1)),
        )

    if event_name == "ChatWaitEvent":
        return ChatWaitEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            channel_id=_elem(items, 0),
            wait_ms=_as_num(_elem(items, 1)),
        )

    if event_name == "GameResultEvent":
        return GameResultEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            game_id=_as_int(_elem(items, 0)),
            game=_as_dict(_elem(items, 2)),
        )

    if event_name == "GameWatchersEvent":
        return GameWatchersEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            game_id=_as_int(_elem(items, 0)),
            watchers=_as_list(_elem(items, 1)),
        )

    if event_name == "GameHintEvent":
        return GameHintEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            game_id=_as_int(_elem(items, 0)),
            hint=_as_dict(_elem(items, 1)),
        )

    if event_name in ("GameClickEvent", "Game2ClickEvent"):
        return GameClickEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            game_id=_as_int(_elem(items, 0)),
            click=_as_dict(_elem(items, 2)),
        )

    if event_name == "InitGameEvent":
        game_obj = _as_dict(_elem(items, 0))
        return InitGameEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            game_id=_as_int(game_obj.get("id")) if game_obj is not None else None,
            game=game_obj if game_obj is not None else _elem(items, 0),
        )

    if event_name == "InitGame2Event":
        return InitGameEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            game_id=_as_int(_elem(items, 0)),
            game=payload,
        )

    if event_name in _GAME_STATE_ALERT_EVENTS:
        return GameStateAlertEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            game_id=_as_int(_elem(items, 0)),
        )

    if event_name == "DuelStartEvent":
        return DuelEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            game_id=_as_int(_elem(items, 0)),
            user_id=_as_int(_elem(items, 1)),
        )

    if event_name in ("DuelCreatedEvent", "DuelReconnectEvent"):
        return DuelEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            game_id=_as_int(_elem(items, 0)),
        )

    if event_name == "QuestCompletedEvent":
        return QuestCompletedEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            quest_id=_elem(items, 0),
        )

    if event_name == "NewSpecialOfferEvent":
        return NewSpecialOfferEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            offers=_as_list(_elem(items, 0)),
        )

    if event_name == "InvoicePaidEvent":
        return InvoicePaidEvent(
            event_name=event_name,
            category=category,
            known=True,
            domain=domain,
            payload=payload,
            invoice=_as_dict(_elem(items, 0)),
        )

    return PushEvent(
        event_name=event_name,
        category=category,
        known=True,
        domain=domain,
        payload=payload,
    )
