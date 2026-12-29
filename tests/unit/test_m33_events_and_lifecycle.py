"""Unit tests for M33 events system, typed push event models, and Socket.IO lifecycle dispatch."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

import minesweeper_sdk.events as events_pkg
from minesweeper_sdk import AuthConfig, ClientConfig
from minesweeper_sdk.auth.authorization import AuthorizationManager
from minesweeper_sdk.events import (
    EVENT_DOMAIN_MAP,
    SYNTHETIC_SDK_EVENTS,
    AuthorizedEvent,
    ChatBanEvent,
    ChatGmNoticeEvent,
    ChatLoadMoreEvent,
    ChatWaitEvent,
    ClientVersionChangedEvent,
    ConnectErrorEvent,
    ConnectEvent,
    ContactsEvent,
    DisconnectEvent,
    DuelEvent,
    EventDispatcher,
    EventRegistry,
    ExchangeBanEvent,
    GameClickEvent,
    GameHintEvent,
    GameResultEvent,
    GameStateAlertEvent,
    GameWatchersEvent,
    InitChatEvent,
    InitGameEvent,
    InvoicePaidEvent,
    MarketBanEvent,
    MarketDisabledEvent,
    MarkMessageEvent,
    NewChannelEvent,
    NewMessageEvent,
    NewSpecialOfferEvent,
    NotFoundEvent,
    OldVersionEvent,
    PaymentUnavailableEvent,
    PushEvent,
    QuestCompletedEvent,
    RemoveMessageEvent,
    ServerErrorEvent,
    ServerSelectionEvent,
    SessionRevokedEvent,
    StatisticsDisabledEvent,
    SuccessExchangesEvent,
    SuccessTradesEvent,
    TooManyRequestsEvent,
    UnknownPushEvent,
    parse_push_event,
)
from minesweeper_sdk.exceptions import ConnectionClosedError, SessionExpiredError
from minesweeper_sdk.roles.connection import RoleConnection
from minesweeper_sdk.rpc.correlation import PendingRequestTracker
from minesweeper_sdk.schemas.loader import SchemaLoader
from minesweeper_sdk.transport.http import HttpBootstrapClient
from minesweeper_sdk.transport.socketio import SocketIOPacket, SocketIOPacketType

ROOT = Path(__file__).resolve().parents[2]

EXPECTED_MODEL_MAP: dict[str, type[PushEvent]] = {
    # Protocol / Lifecycle / Error
    "connect": ConnectEvent,
    "disconnect": DisconnectEvent,
    "connect_error": ConnectErrorEvent,
    "authorized": AuthorizedEvent,
    "session_revoked": SessionRevokedEvent,
    "server_error": ServerErrorEvent,
    "OldVersionEvent": OldVersionEvent,
    "TooManyRequestsEvent": TooManyRequestsEvent,
    "NotFoundEvent": NotFoundEvent,
    "StatisticsDisabledEvent": StatisticsDisabledEvent,
    "ApiEvent": PushEvent,
    "SkipEvent": PushEvent,
    "p": PushEvent,
    "request": PushEvent,
    "response": PushEvent,
    # Synthetic SDK
    "client_version_changed": ClientVersionChangedEvent,
    "server_selection_changed": ServerSelectionEvent,
    "server_selection_apply_failed": ServerSelectionEvent,
    "server_selection_failover": ServerSelectionEvent,
    # Marketplace
    "SuccessTradesEvent": SuccessTradesEvent,
    "SuccessExchangesEvent": SuccessExchangesEvent,
    "MarketDisabledEvent": MarketDisabledEvent,
    "MarketBanEvent": MarketBanEvent,
    "ExchangeBanEvent": ExchangeBanEvent,
    # Chat
    "ContactsEvent": ContactsEvent,
    "InitChatEvent": InitChatEvent,
    "ChatLoadMoreEvent": ChatLoadMoreEvent,
    "NewMessageEvent": NewMessageEvent,
    "RemoveMessageEvent": RemoveMessageEvent,
    "MarkMessageEvent": MarkMessageEvent,
    "NewChannelEvent": NewChannelEvent,
    "ChatIpBanEvent": ChatBanEvent,
    "ChatUserBanEvent": ChatBanEvent,
    "ChatGlobalBanEvent": ChatBanEvent,
    "ChatGmNoticeEvent": ChatGmNoticeEvent,
    "ChatWaitEvent": ChatWaitEvent,
    # Gameplay / Multiplayer / Quest / Shop / Account
    "GameResultEvent": GameResultEvent,
    "GameWatchersEvent": GameWatchersEvent,
    "GameHintEvent": GameHintEvent,
    "GameClickEvent": GameClickEvent,
    "Game2ClickEvent": GameClickEvent,
    "InitGameEvent": InitGameEvent,
    "InitGame2Event": InitGameEvent,
    "GameDdosEvent": GameStateAlertEvent,
    "GameMaintenanceEvent": GameStateAlertEvent,
    "GameNotFoundEvent": GameStateAlertEvent,
    "GameLockEvent": GameStateAlertEvent,
    "GameReloadEvent": GameStateAlertEvent,
    "GameNewTicketEvent": GameStateAlertEvent,
    "GameHintsNotAllowedEvent": GameStateAlertEvent,
    "StartNewGameSameLevelEvent": GameStateAlertEvent,
    "EnterGameEvent": GameStateAlertEvent,
    "JoinGameEvent": GameStateAlertEvent,
    "DuelCreatedEvent": DuelEvent,
    "DuelReconnectEvent": DuelEvent,
    "DuelStartEvent": DuelEvent,
    "QuestCompletedEvent": QuestCompletedEvent,
    "NewSpecialOfferEvent": NewSpecialOfferEvent,
    "InvoicePaidEvent": InvoicePaidEvent,
    "PaymentUnavailableEvent": PaymentUnavailableEvent,
}

TYPICAL_PAYLOADS: dict[str, Any] = {
    "connect": {"sid": "abc123"},
    "disconnect": "io server disconnect",
    "connect_error": {"message": "auth failed", "data": {"code": "SESSION_CLOSED"}},
    "authorized": {"sessionId": 42, "ticketExpiresAt": 9999999999000, "ticket": "secret-tok"},
    "session_revoked": {"sessionId": 42, "reason": 2},
    "server_error": {"message": "internal error"},
    "client_version_changed": {
        "previous_version": 1069,
        "active_version": 1089,
        "discovered_version": 1089,
        "configured_version": None,
        "source": "homepage",
        "requires_caller_retry": False,
    },
    "server_selection_changed": {
        "role": "game",
        "server_preference": "best",
        "selected_game_server": "s1",
        "resolved_game_instance": "game1",
        "reason": "set_game_server(apply=True)",
    },
    "server_selection_apply_failed": {
        "server_preference": "s2",
        "selected_game_server": "s2",
        "resolved_game_instance": "game2",
        "reason": "TransportError: boom",
        "session_portability": "UNKNOWN",
    },
    "server_selection_failover": {
        "role": "main",
        "from_node": "main1",
        "switched": False,
        "reason": "automatic failover disabled",
    },
    "SuccessTradesEvent": [3],
    "SuccessExchangesEvent": [True],
    "ContactsEvent": [[{"id": 1, "name": "alice"}]],
    "InitChatEvent": [{"1": {"id": 1}}, {"1": []}],
    "ChatLoadMoreEvent": [1, [{"id": 10}], False],
    "NewMessageEvent": [{"id": 11, "channelId": 1, "message": "hi"}],
    "RemoveMessageEvent": [11, 1, True],
    "MarkMessageEvent": [11, 1, True],
    "NewChannelEvent": [{"id": 2}, [{"id": 20}], True],
    "ChatIpBanEvent": [],
    "ChatUserBanEvent": [60000],
    "ChatGlobalBanEvent": [77, True],
    "ChatGmNoticeEvent": ["spam", "hide"],
    "ChatWaitEvent": [1, 3000],
    "GameResultEvent": [100, True, {"id": 100, "state": 3, "userId": 7}],
    "GameWatchersEvent": [100, [{"id": 5}]],
    "GameHintEvent": [100, {"type": 18}, False, None, False],
    "GameClickEvent": [100, 1, {"touchCells": [0, 0, 1, 0, 0]}, None, False, None],
    "Game2ClickEvent": [100, 9, {"touchCells": []}, None, False, None],
    "InitGameEvent": [{"id": 100, "level": 3}],
    "InitGame2Event": [100, 1, [], 0, 9],
    "GameNewTicketEvent": [{"x": 1, "y": 2, "type": 1}],
    "DuelStartEvent": [100, 7],
    "DuelCreatedEvent": [100, 2, 3],
    "DuelReconnectEvent": [100],
    "QuestCompletedEvent": [55],
    "NewSpecialOfferEvent": [[{"id": 1302}]],
    "InvoicePaidEvent": [{"userId": 7, "amount": 5}, {}],
}

MALFORMED_PAYLOADS: list[Any] = [None, "", 123, True, {}, [], [None], [True], ["x", "y", "z"], object()]


def _load_registry() -> EventRegistry:
    loader = SchemaLoader(ROOT)
    return EventRegistry(loader.load_events())


def test_ev2_event_domain_map_fixes_and_exports() -> None:
    assert "LoadMoreEvent" not in EVENT_DOMAIN_MAP
    assert EVENT_DOMAIN_MAP["ChatLoadMoreEvent"] == "chat"
    assert EVENT_DOMAIN_MAP["client_version_changed"] == "protocol"
    assert EVENT_DOMAIN_MAP["server_selection_changed"] == "servers"
    assert EVENT_DOMAIN_MAP["server_selection_apply_failed"] == "servers"
    assert EVENT_DOMAIN_MAP["server_selection_failover"] == "servers"
    assert frozenset({
        "client_version_changed",
        "server_selection_changed",
        "server_selection_apply_failed",
        "server_selection_failover",
    }) == SYNTHETIC_SDK_EVENTS
    assert "SYNTHETIC_SDK_EVENTS" in events_pkg.__all__
    for cls in set(EXPECTED_MODEL_MAP.values()):
        assert cls.__name__ in events_pkg.__all__


def test_registry_counts_and_synthetic_metadata() -> None:
    registry = _load_registry()
    assert len(registry) == 56
    assert len(registry.list_typed()) == 47
    assert len(registry.list_protocol()) == 9
    synthetic = registry.list_synthetic()
    assert len(synthetic) == 4
    assert {e.event_name for e in synthetic} == SYNTHETIC_SDK_EVENTS
    for meta in synthetic:
        assert meta.category == "sdk_synthetic_event"
        assert meta.direction == "local"
        assert meta.runtime_status == "confirmed"
        assert registry.is_known(meta.event_name)
        assert registry.get(meta.event_name) == meta


@pytest.mark.asyncio
async def test_ev1_synthetic_events_known_typed_and_skip_unknown_handlers() -> None:
    registry = _load_registry()
    dispatcher = EventDispatcher(registry)

    unknown_calls: list[tuple[str, Any]] = []
    protocol_calls: list[PushEvent] = []
    server_calls: list[PushEvent] = []
    all_calls: list[PushEvent] = []

    dispatcher.subscribe_unknown(lambda name, payload: unknown_calls.append((name, payload)))
    dispatcher.subscribe_domain("protocol", protocol_calls.append)
    dispatcher.subscribe_domain("servers", server_calls.append)
    dispatcher.subscribe_all(all_calls.append)

    for name in sorted(SYNTHETIC_SDK_EVENTS):
        await dispatcher.dispatch(name, TYPICAL_PAYLOADS[name])

    assert unknown_calls == []
    assert len(all_calls) == 4
    assert all(ev.known and not isinstance(ev, UnknownPushEvent) for ev in all_calls)
    assert all(ev.category == "sdk_synthetic_event" for ev in all_calls)

    assert len(protocol_calls) == 1
    ver_ev = protocol_calls[0]
    assert isinstance(ver_ev, ClientVersionChangedEvent)
    assert ver_ev.domain == "protocol"
    assert ver_ev.previous_version == 1069
    assert ver_ev.active_version == 1089
    assert ver_ev.requires_caller_retry is False

    assert len(server_calls) == 3
    for srv_ev in server_calls:
        assert isinstance(srv_ev, ServerSelectionEvent)
        assert srv_ev.domain == "servers"


def test_parse_all_catalog_and_synthetic_events_typical_and_malformed() -> None:
    catalog = json.loads((ROOT / "protocol" / "EVENT_CATALOG.json").read_text(encoding="utf-8"))
    typed_names = [e["event_name"] for e in catalog["typed_events"]]
    proto_names = [e["event_name"] for e in catalog["protocol_events"]]
    assert len(typed_names) == 47
    assert len(proto_names) == 9

    all_names = typed_names + proto_names + sorted(SYNTHETIC_SDK_EVENTS)
    assert set(all_names) == set(EXPECTED_MODEL_MAP.keys())

    for name in all_names:
        expected_cls = EXPECTED_MODEL_MAP[name]
        category = (
            "sdk_synthetic_event"
            if name in SYNTHETIC_SDK_EVENTS
            else ("protocol_control_event" if name in proto_names else "application_typed_event")
        )
        typical = TYPICAL_PAYLOADS.get(name, [])
        ev = parse_push_event(name, typical, known=True, category=category)
        assert type(ev) is expected_cls
        assert ev.known is True
        assert ev.category == category
        assert ev.domain == EVENT_DOMAIN_MAP[name]

        for bad in MALFORMED_PAYLOADS:
            bad_ev = parse_push_event(name, bad, known=True, category=category)
            assert type(bad_ev) is expected_cls
            assert bad_ev.event_name == name
            assert bad_ev.known is True


def test_typed_field_extraction_and_authorized_ticket_redaction() -> None:
    auth_ev = parse_push_event(
        "authorized",
        {"sessionId": 99, "ticketExpiresAt": 123456, "ticket": "top-secret"},
        known=True,
        category="protocol_control_event",
    )
    assert isinstance(auth_ev, AuthorizedEvent)
    assert auth_ev.session_id == 99
    assert auth_ev.ticket_expires_at_ms == 123456
    assert "ticket" not in auth_ev.payload

    auth_bad = parse_push_event("authorized", "not-a-dict", known=True, category="protocol_control_event")
    assert isinstance(auth_bad, AuthorizedEvent)
    assert auth_bad.session_id is None

    trades = parse_push_event("SuccessTradesEvent", [5])
    assert isinstance(trades, SuccessTradesEvent)
    assert trades.count == 5

    trades_bool = parse_push_event("SuccessTradesEvent", [True])
    assert isinstance(trades_bool, SuccessTradesEvent)
    assert trades_bool.count is None

    exch = parse_push_event("SuccessExchangesEvent", [True])
    assert isinstance(exch, SuccessExchangesEvent)
    assert exch.has_unviewed is True

    chat_more = parse_push_event("ChatLoadMoreEvent", [1, [{"id": 10}], False])
    assert isinstance(chat_more, ChatLoadMoreEvent)
    assert chat_more.channel_id == 1
    assert chat_more.messages == [{"id": 10}]

    new_msg = parse_push_event("NewMessageEvent", [{"id": 11, "channelId": 3}])
    assert isinstance(new_msg, NewMessageEvent)
    assert new_msg.channel_id == 3

    global_ban = parse_push_event("ChatGlobalBanEvent", [77, True])
    assert isinstance(global_ban, ChatBanEvent)
    assert global_ban.ban_type == "global"
    assert global_ban.user_id == 77
    assert global_ban.hide_username is True

    user_ban = parse_push_event("ChatUserBanEvent", [60000])
    assert isinstance(user_ban, ChatBanEvent)
    assert user_ban.ban_type == "user"
    assert user_ban.duration == 60000

    wait_ev = parse_push_event("ChatWaitEvent", [2, 2500])
    assert isinstance(wait_ev, ChatWaitEvent)
    assert wait_ev.channel_id == 2
    assert wait_ev.wait_ms == 2500

    game_res = parse_push_event("GameResultEvent", [100, True, {"id": 100, "state": 3}])
    assert isinstance(game_res, GameResultEvent)
    assert game_res.game_id == 100
    assert game_res.game == {"id": 100, "state": 3}

    ticket_ev = parse_push_event("GameNewTicketEvent", [{"x": 1, "y": 2, "type": 1}])
    assert isinstance(ticket_ev, GameStateAlertEvent)
    assert ticket_ev.game_id is None

    duel_ev = parse_push_event("DuelStartEvent", [100, 7])
    assert isinstance(duel_ev, DuelEvent)
    assert duel_ev.game_id == 100
    assert duel_ev.user_id == 7

    unknown_ev = parse_push_event("DefinitelyUnknownEvent", {"x": 1}, known=False)
    assert isinstance(unknown_ev, UnknownPushEvent)
    assert unknown_ev.known is False
    assert unknown_ev.domain == "unknown"


@pytest.mark.asyncio
async def test_ev3_role_connection_dispatches_lifecycle_packets() -> None:
    registry = _load_registry()
    dispatcher = EventDispatcher(registry)
    received: list[PushEvent] = []
    unknown_calls: list[tuple[str, Any]] = []
    dispatcher.subscribe_all(received.append)
    dispatcher.subscribe_unknown(lambda name, payload: unknown_calls.append((name, payload)))

    cfg = ClientConfig(base_url="http://127.0.0.1:1", protocol_root=ROOT, auth=AuthConfig(device_id="m33dev1"))
    http = HttpBootstrapClient(base_url=cfg.base_url, user_agent=cfg.user_agent, timeout=cfg.connect_timeout)
    auth = AuthorizationManager(http, cfg.auth)
    tracker = PendingRequestTracker()
    conn = RoleConnection(
        role="main",
        node="main1",
        config=cfg,
        auth_manager=auth,
        tracker=tracker,
        event_dispatcher=dispatcher,
    )

    # 1. CONNECT packet dispatches ConnectEvent
    await conn._handle_packet(SocketIOPacket(packet_type=SocketIOPacketType.CONNECT, data={"sid": "sio-1"}))
    assert isinstance(received[-1], ConnectEvent)
    assert received[-1].sid == "sio-1"
    assert received[-1].domain == "protocol"

    # 2. CONNECT_ERROR with malformed nested data still dispatches safely
    await conn._handle_packet(
        SocketIOPacket(packet_type=SocketIOPacketType.CONNECT_ERROR, data={"message": "oops", "data": None})
    )
    assert isinstance(received[-1], ConnectErrorEvent)
    assert received[-1].message == "oops"
    assert received[-1].code is None

    # 3. CONNECT_ERROR with SESSION_CLOSED fails pending RPCs with SessionExpiredError AND dispatches event
    conn.authorized = True
    fut_exp = tracker.register("main1", 1, "GetRanksTableWS")
    await conn._handle_packet(
        SocketIOPacket(
            packet_type=SocketIOPacketType.CONNECT_ERROR,
            data={"message": "expired", "data": {"code": "SESSION_CLOSED"}},
        )
    )
    assert conn.authorized is False
    with pytest.raises(SessionExpiredError, match="SESSION_CLOSED"):
        await asyncio.wait_for(fut_exp, timeout=0.5)
    assert isinstance(received[-1], ConnectErrorEvent)
    assert received[-1].code == "SESSION_CLOSED"

    # 4. DISCONNECT clears authorized, fails pending RPCs with ConnectionClosedError AND dispatches event
    conn.authorized = True
    fut_disc = tracker.register("main1", 2, "GetRanksTableWS")
    await conn._handle_packet(SocketIOPacket(packet_type=SocketIOPacketType.DISCONNECT, data="server stop"))
    assert conn.authorized is False
    with pytest.raises(ConnectionClosedError):
        await asyncio.wait_for(fut_disc, timeout=0.5)
    assert isinstance(received[-1], DisconnectEvent)
    assert received[-1].reason == "server stop"
    assert unknown_calls == []
