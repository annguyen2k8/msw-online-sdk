"""Regression tests for H2 (response correlation) and H3 (reader lifecycle hardening)."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

import pytest
from aiohttp import WSMsgType, web

from minesweeper_sdk import (
    AuthConfig,
    ClientConfig,
    ConnectionClosedError,
    MinesweeperClient,
    ProtocolError,
    RPCResponseError,
    ReconnectConfig,
    ServerRPCError,
)
from minesweeper_sdk.roles.connection import RoleConnection
from minesweeper_sdk.transport.socketio import SocketIOPacket, SocketIOPacketType
from minesweeper_sdk.transport.websocket import SocketIOWebSocketTransport

ROOT = Path(__file__).resolve().parents[2]


class _FakeWSMsg:
    def __init__(self, msg_type: WSMsgType, data: Any = None) -> None:
        self.type = msg_type
        self.data = data


class _ScriptedWS:
    """Minimal scripted WebSocket mimicking aiohttp.ClientWebSocketResponse."""

    def __init__(self, actions: list[Any]) -> None:
        self._actions = list(actions)
        self.closed = False
        self.close_calls = 0
        self.sent: list[str] = []

    async def receive(self) -> Any:
        if not self._actions:
            await asyncio.sleep(0.01)
            return _FakeWSMsg(WSMsgType.CLOSED)
        act = self._actions.pop(0)
        if isinstance(act, BaseException):
            raise act
        if callable(act):
            return await act()
        return act

    async def send_str(self, data: str) -> None:
        self.sent.append(data)

    async def close(self) -> None:
        self.closed = True
        self.close_calls += 1


class _DummyHttpSession:
    closed = False


def _make_role_conn(
    client: MinesweeperClient,
    *,
    role: str = "main",
    node: str = "main1",
) -> RoleConnection:
    return RoleConnection(
        role=role,
        node=node,
        config=client.config,
        auth_manager=client.auth,
        tracker=client.rpc.tracker,
        event_dispatcher=client.events,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("stage_case", "ws_actions", "on_packet_exc", "expected_reason", "expected_stage", "expected_exc"),
    [
        (
            "receive_oserror",
            [OSError("socket read failed")],
            None,
            "remote_disconnect",
            "receive",
            ConnectionClosedError,
        ),
        (
            "heartbeat_timeout",
            [asyncio.TimeoutError()],
            None,
            "remote_disconnect",
            "heartbeat_timeout",
            ConnectionClosedError,
        ),
        (
            "eio_decode_bad_type",
            [_FakeWSMsg(WSMsgType.TEXT, "9invalid")],
            None,
            "protocol_error",
            "eio_decode",
            ProtocolError,
        ),
        (
            "sio_decode_bad_json",
            [_FakeWSMsg(WSMsgType.TEXT, "42{not-json")],
            None,
            "protocol_error",
            "sio_decode",
            ProtocolError,
        ),
        (
            "sio_decode_binary_packet",
            [_FakeWSMsg(WSMsgType.TEXT, '451-["response",[1000,"ApiEvent",[]]]')],
            None,
            "protocol_error",
            "sio_decode",
            ProtocolError,
        ),
        (
            "packet_dispatch_runtime_error",
            [_FakeWSMsg(WSMsgType.TEXT, '42["SomeEvent",{"k":1}]')],
            RuntimeError("handler exploded"),
            "unexpected_exception",
            "packet_dispatch",
            RuntimeError,
        ),
        (
            "ws_binary_frame_type",
            [_FakeWSMsg(WSMsgType.BINARY, b"\x00\x01")],
            None,
            "protocol_error",
            "ws_frame_type",
            ProtocolError,
        ),
        (
            "remote_eio_close",
            [_FakeWSMsg(WSMsgType.TEXT, "1")],
            None,
            "remote_disconnect",
            "eio_close",
            ConnectionClosedError,
        ),
        (
            "remote_ws_close",
            [_FakeWSMsg(WSMsgType.CLOSE)],
            None,
            "remote_disconnect",
            "ws_close",
            ConnectionClosedError,
        ),
    ],
)
async def test_h3_reader_exceptions_across_all_stages_cleanup_and_fail_pending(
    stage_case: str,
    ws_actions: list[Any],
    on_packet_exc: Exception | None,
    expected_reason: str,
    expected_stage: str,
    expected_exc: type[Exception],
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="minesweeper_sdk")
    client = MinesweeperClient(
        ClientConfig(protocol_root=ROOT, reconnect=ReconnectConfig(enabled=False))
    )
    conn = _make_role_conn(client, role="main", node="main3")
    conn.authorized = True

    disconnect_calls = 0
    error_calls: list[tuple[str, Exception]] = []

    orig_disconnect = conn._on_transport_disconnect
    orig_error = conn._on_transport_error

    def tracked_disconnect() -> None:
        nonlocal disconnect_calls
        disconnect_calls += 1
        orig_disconnect()

    def tracked_error(reason: str, exc: Exception) -> None:
        error_calls.append((reason, exc))
        orig_error(reason, exc)

    async def scripted_on_packet(pkt: SocketIOPacket) -> None:
        if on_packet_exc is not None:
            raise on_packet_exc
        await conn._handle_packet(pkt)

    transport = SocketIOWebSocketTransport(
        ws_url="ws://127.0.0.1:1/mine-websocket/?EIO=4&transport=websocket",
        origin="http://127.0.0.1:1",
        auth_provider=lambda: {"ticket": "secret_t", "session": "secret_s"},
        on_packet=scripted_on_packet,
        reconnect=ReconnectConfig(enabled=False),
        on_disconnect=tracked_disconnect,
        on_error=tracked_error,
    )
    conn.transport = transport
    ws = _ScriptedWS(ws_actions)
    transport._ws = ws  # type: ignore[assignment]
    transport._connected = True
    transport._disconnect_notified = False

    # Register multiple pending RPCs on same node
    rid1, fut1 = client.rpc.tracker.allocate_and_register(client.rpc._allocator, "main3", "SignInWS")
    rid2, fut2 = client.rpc.tracker.allocate_and_register(client.rpc._allocator, "main3", "GetUserInfoWS")
    assert rid1 != rid2
    assert client.rpc.tracker.pending_count_for_node("main3") == 2

    task = asyncio.create_task(transport._read_loop(_DummyHttpSession()))  # type: ignore[arg-type]
    transport._reader_task = task
    await task

    # State consistently cleared and callbacks invoked exactly once
    assert transport.connected is False
    assert conn.authorized is False
    assert disconnect_calls == 1
    assert len(error_calls) == 1
    assert error_calls[0][0] == expected_reason
    assert isinstance(error_calls[0][1], expected_exc)
    assert client.rpc.tracker.pending_count_for_node("main3") == 0
    assert fut1.done() and fut2.done()
    with pytest.raises(expected_exc):
        await fut1
    with pytest.raises(expected_exc):
        await fut2

    # Repeated close() must be idempotent and not duplicate callbacks
    await conn.close()
    await conn.close()
    assert disconnect_calls == 1
    assert len(error_calls) == 1

    # Structured diagnostics assertions (no secrets)
    term_recs = [
        r
        for r in caplog.records
        if r.getMessage().startswith("reader_terminated") and getattr(r, "reason", None) == expected_reason
    ]
    assert term_recs, f"Missing reader_terminated log for {stage_case}"
    rec = term_recs[-1]
    assert rec.stage == expected_stage
    assert rec.transport_connected is False
    assert rec.exception_type == expected_exc.__name__

    err_recs = [r for r in caplog.records if getattr(r, "stage", None) == "transport_error"]
    assert err_recs
    assert err_recs[-1].pending_rpc_count_before == 2
    assert err_recs[-1].pending_rpc_count_after == 0

    for record in caplog.records:
        msg = record.getMessage()
        assert "secret_t" not in msg
        assert "secret_s" not in msg

    await client.close()


@pytest.mark.asyncio
async def test_h3_normal_close_classification_and_idempotency(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="minesweeper_sdk")
    client = MinesweeperClient(ClientConfig(protocol_root=ROOT))
    conn = _make_role_conn(client, role="chat", node="chat1")
    conn.authorized = True

    disconnect_calls = 0
    orig_disconnect = conn._on_transport_disconnect

    def tracked_disconnect() -> None:
        nonlocal disconnect_calls
        disconnect_calls += 1
        orig_disconnect()

    async def slow_receive() -> Any:
        await asyncio.sleep(5.0)
        return _FakeWSMsg(WSMsgType.CLOSED)

    ws = _ScriptedWS([slow_receive])
    transport = SocketIOWebSocketTransport(
        ws_url="ws://127.0.0.1:1/mine-websocket/?EIO=4&transport=websocket",
        origin="http://127.0.0.1:1",
        auth_provider=lambda: {"ticket": "t", "session": "s"},
        on_packet=conn._handle_packet,
        reconnect=ReconnectConfig(enabled=False),
        on_disconnect=tracked_disconnect,
        on_error=conn._on_transport_error,
    )
    conn.transport = transport
    transport._ws = ws  # type: ignore[assignment]
    transport._connected = True
    transport._reader_task = asyncio.create_task(transport._read_loop(_DummyHttpSession()))  # type: ignore[arg-type]
    await asyncio.sleep(0)

    await conn.close()
    await conn.close()
    await transport.close()

    assert disconnect_calls == 1
    assert transport.connected is False
    assert conn.authorized is False
    assert ws.close_calls == 1
    assert any(getattr(r, "reason", None) == "normal_close" for r in caplog.records)
    await client.close()


@pytest.mark.asyncio
async def test_h2_valid_api_event_and_skip_event_still_resolve() -> None:
    client = MinesweeperClient(ClientConfig(protocol_root=ROOT))
    conn = _make_role_conn(client, role="main", node="main2")
    conn.authorized = True

    rid_api, fut_api = client.rpc.tracker.allocate_and_register(client.rpc._allocator, "main2", "GetUserInfoWS")
    rid_skip, fut_skip = client.rpc.tracker.allocate_and_register(client.rpc._allocator, "main2", "InitChatWS")

    await conn._handle_packet(
        SocketIOPacket(SocketIOPacketType.EVENT, data=["response", [rid_api, "ApiEvent", [{"id": 42}]]])
    )
    await conn._handle_packet(
        SocketIOPacket(SocketIOPacketType.EVENT, data=["response", [rid_skip, "SkipEvent", []]])
    )

    res_api = await fut_api
    res_skip = await fut_skip
    assert res_api.event_name == "ApiEvent"
    assert res_api.payload == {"id": 42}
    assert res_skip.event_name == "SkipEvent"
    assert res_skip.payload is None
    assert client.rpc.tracker.pending_count == 0
    await client.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error_handler",
    [
        "OldVersionEvent",
        "TooManyRequestsEvent",
        "NotFoundEvent",
        "GameDdosEvent",
        "GameMaintenanceEvent",
        "MarketDisabledEvent",
    ],
)
async def test_h2_protocol_error_response_rejects_only_matching_rpc_and_dispatches_event(
    error_handler: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="minesweeper_sdk")
    client = MinesweeperClient(ClientConfig(protocol_root=ROOT))
    conn = _make_role_conn(client, role="game", node="lon2")
    conn.authorized = True

    dispatched: list[tuple[str, Any]] = []
    client.on_event(error_handler, lambda name, payload: dispatched.append((name, payload)))

    rid_err, fut_err = client.rpc.tracker.allocate_and_register(client.rpc._allocator, "lon2", "NewGameWS")
    rid_ok, fut_ok = client.rpc.tracker.allocate_and_register(client.rpc._allocator, "lon2", "GetServerInfoWS")

    await conn._handle_packet(
        SocketIOPacket(SocketIOPacketType.EVENT, data=["response", [rid_err, error_handler, ["detail"]]])
    )

    assert fut_err.done()
    assert not fut_ok.done()
    with pytest.raises(RPCResponseError) as exc_info:
        await fut_err
    assert isinstance(exc_info.value, ServerRPCError)
    assert exc_info.value.controller == "NewGameWS"
    assert exc_info.value.handler_name == error_handler
    assert exc_info.value.req_id == rid_err
    assert dispatched == [(error_handler, ["detail"])]

    # Other pending RPC on same node still resolves normally
    await conn._handle_packet(
        SocketIOPacket(SocketIOPacketType.EVENT, data=["response", [rid_ok, "ApiEvent", [{"ok": True}]]])
    )
    ok_res = await fut_ok
    assert ok_res.payload == {"ok": True}
    assert client.rpc.tracker.pending_count_for_node("lon2") == 0

    recs = [r for r in caplog.records if getattr(r, "stage", None) == "rpc_protocol_error_response"]
    assert recs
    rec = recs[-1]
    assert rec.controller == "NewGameWS"
    assert rec.role == "game"
    assert rec.req_id == rid_err
    assert rec.handler_name == error_handler
    assert rec.pending_rpc_count_before == 2
    assert rec.pending_rpc_count_after == 1
    await client.close()


@pytest.mark.asyncio
async def test_h2_unhandled_response_handler_for_pending_rpc_does_not_hang(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="minesweeper_sdk")
    client = MinesweeperClient(ClientConfig(protocol_root=ROOT))
    conn = _make_role_conn(client, role="hint", node="hint2")
    conn.authorized = True

    dispatched: list[Any] = []
    client.on_event("CustomServerEvent", lambda _n, p: dispatched.append(p))
    rid, fut = client.rpc.tracker.allocate_and_register(client.rpc._allocator, "hint2", "SomeHintWS")

    await conn._handle_packet(
        SocketIOPacket(SocketIOPacketType.EVENT, data=["response", [rid, "CustomServerEvent", {"x": 1}]])
    )

    assert fut.done()
    with pytest.raises(RPCResponseError) as exc_info:
        await fut
    assert exc_info.value.handler_name == "CustomServerEvent"
    assert exc_info.value.controller == "SomeHintWS"
    assert dispatched == [{"x": 1}]
    assert any(getattr(r, "stage", None) == "rpc_unhandled_response_handler" for r in caplog.records)
    await client.close()


@pytest.mark.asyncio
async def test_h2_global_notifications_with_req_id_do_not_corrupt_pending_rpcs() -> None:
    client = MinesweeperClient(ClientConfig(protocol_root=ROOT))
    conn = _make_role_conn(client, role="chat", node="chat1")
    conn.authorized = True

    seen_global: list[tuple[str, Any]] = []
    client.on_event("TooManyRequestsEvent", lambda n, p: seen_global.append((n, p)))
    client.on_event("NewMessageEvent", lambda n, p: seen_global.append((n, p)))

    rid, fut = client.rpc.tracker.allocate_and_register(client.rpc._allocator, "chat1", "SendMessageWS")

    # 1. Top-level global notification containing a dict with matching req_id
    await conn._handle_packet(
        SocketIOPacket(SocketIOPacketType.EVENT, data=["TooManyRequestsEvent", {"req_id": rid}])
    )
    assert not fut.done()

    # 2. Unsolicited response frame with req_id=0 and non-pending req_id=9999
    await conn._handle_packet(
        SocketIOPacket(SocketIOPacketType.EVENT, data=["response", [0, "NewMessageEvent", {"req_id": rid}]])
    )
    await conn._handle_packet(
        SocketIOPacket(SocketIOPacketType.EVENT, data=["response", [9999, "TooManyRequestsEvent", [5]]])
    )
    # 3. Boolean req_id (in Python bool subclasses int) must never match req_id=1
    await conn._handle_packet(
        SocketIOPacket(SocketIOPacketType.EVENT, data=["response", [True, "TooManyRequestsEvent", []]])
    )
    assert not fut.done()
    assert len(seen_global) == 4

    # Original pending RPC still completes cleanly
    await conn._handle_packet(
        SocketIOPacket(SocketIOPacketType.EVENT, data=["response", [rid, "ApiEvent", [{"sent": True}]]])
    )
    res = await fut
    assert res.payload == {"sent": True}
    await client.close()


@pytest.mark.asyncio
async def test_h2_h3_live_mock_websocket_non_main_role_and_reader_crash() -> None:
    """End-to-end mock WS server on non-main role ('chat') testing H2 + H3."""
    app = web.Application()
    future_exp = 9999999999000

    async def authorize(_req: web.Request) -> web.Response:
        return web.json_response(
            {
                "session": "s_chat",
                "sessionId": 55,
                "ticket": "t_chat",
                "ticketExpiresAt": future_exp,
                "userId": 10,
                "user": {"id": 10, "username": "ChatTester"},
            }
        )

    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_str('0{"sid":"s","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}')
        call_num = 0
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            raw = msg.data
            if raw.startswith("40"):
                await ws.send_str('40{"sid":"sio"}')
                await ws.send_str(f'42["authorized",{{"ticket":"t2","sessionId":55,"ticketExpiresAt":{future_exp}}}]')
            elif raw.startswith("42"):
                ev = json.loads(raw[2:])
                if ev[0] == "request":
                    _ctrl, _params, rid, _ver = ev[1]
                    call_num += 1
                    if call_num == 1:
                        await ws.send_str("42" + json.dumps(["response", [rid, "TooManyRequestsEvent", [2]]]))
                    else:
                        # Corrupt Socket.IO JSON payload triggers H3 protocol_error
                        await ws.send_str("42{broken_json")
        return ws

    app.router.add_get("/authorize", authorize)
    app.router.add_get("/mine-websocket/", ws_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]

    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            rate_limit_interval=0.0,
            request_timeout=5.0,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="chat001", auto_authorize=True),
        )
        async with MinesweeperClient(cfg) as client:
            await client.connect_role("chat")
            with pytest.raises(RPCResponseError) as exc_info:
                await client.call_rpc("GetContactsWS", None)
            assert exc_info.value.handler_name == "TooManyRequestsEvent"
            assert exc_info.value.controller == "GetContactsWS"
            assert client.connection_status.roles["chat"].connected is True
            assert client.connection_status.roles["chat"].authorized is True

            # Now trigger H3 reader crash on chat role via malformed packet
            with pytest.raises(ProtocolError):
                await client.call_rpc("GetContactsWS", None)
            assert client.connection_status.roles["chat"].connected is False
            assert client.connection_status.roles["chat"].authorized is False
            assert client.rpc.tracker.pending_count == 0
    finally:
        await runner.cleanup()
