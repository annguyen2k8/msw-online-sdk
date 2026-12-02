"""Deterministic tests for SignInWS/auth RPC correlation and response routing."""

from __future__ import annotations

import asyncio
import logging

import pytest

from minesweeper_sdk import ClientConfig, MinesweeperClient, RPCTimeoutError
from minesweeper_sdk.transport.socketio import SocketIOPacket, SocketIOPacketType


class _DummyTransport:
    def __init__(self) -> None:
        self.connected = True
        self.sent: list[tuple[str, object]] = []

    async def send_event(self, event_name: str, data=None, *, ack_id: int | None = None) -> None:
        self.sent.append((event_name, data))

    async def close(self) -> None:
        self.connected = False


class _DummyConn:
    def __init__(self, node: str = "main1", role: str = "main") -> None:
        self.node = node
        self.role = role
        self.transport = _DummyTransport()
        self.authorized = True

    async def close(self) -> None:
        await self.transport.close()
        self.authorized = False


@pytest.mark.asyncio
async def test_signin_response_resolves_immediately_after_send() -> None:
    client = MinesweeperClient(ClientConfig(request_timeout=1.0))
    client.auth.state._ticket = "t"
    client.auth.state._session_token = "s"
    client.auth.state.session_id = 1
    conn = _DummyConn()
    client.roles._connections["main"] = conn  # type: ignore[attr-defined]

    async def send_and_respond(event: str, data=None, *, ack_id: int | None = None) -> None:
        conn.transport.sent.append((event, data))
        req_id = data[2]
        # Simulate server response arriving on same connection
        from minesweeper_sdk.roles.connection import RoleConnection

        rc = RoleConnection(
            role="main", node="main1", config=client.config,
            auth_manager=client.auth, tracker=client.rpc.tracker, event_dispatcher=client.events,
        )
        pkt = SocketIOPacket(SocketIOPacketType.EVENT, data=["response", [req_id, "ApiEvent", [{"credentials": {"session": "x", "sessionId": 1, "ticket": "y"}}]]])
        await rc._handle_packet(pkt)  # type: ignore[attr-defined]

    conn.transport.send_event = send_and_respond  # type: ignore[method-assign]
    payload = await client._send_main_auth_rpc("SignInWS", {"usernameOrEmail": "u", "password": "p"}, timeout=1.0)
    assert payload["credentials"]["session"] == "x"
    assert client.rpc.tracker.pending_count_for_node("main1") == 0
    await client.close()


@pytest.mark.asyncio
async def test_signin_response_wrong_req_id_does_not_resolve() -> None:
    client = MinesweeperClient(ClientConfig(request_timeout=0.05))
    client.auth.state._ticket = "t"
    client.auth.state._session_token = "s"
    client.auth.state.session_id = 1
    conn = _DummyConn()
    client.roles._connections["main"] = conn  # type: ignore[attr-defined]

    async def send_and_respond_wrong(event: str, data=None, *, ack_id: int | None = None) -> None:
        conn.transport.sent.append((event, data))
        req_id = data[2]
        from minesweeper_sdk.roles.connection import RoleConnection
        rc = RoleConnection(
            role="main", node="main1", config=client.config,
            auth_manager=client.auth, tracker=client.rpc.tracker, event_dispatcher=client.events,
        )
        pkt = SocketIOPacket(SocketIOPacketType.EVENT, data=["response", [req_id + 1, "ApiEvent", [{"ok": True}]]])
        await rc._handle_packet(pkt)  # type: ignore[attr-defined]

    conn.transport.send_event = send_and_respond_wrong  # type: ignore[method-assign]
    with pytest.raises(RPCTimeoutError):
        await client._send_main_auth_rpc("SignInWS", {"usernameOrEmail": "u", "password": "p"}, timeout=0.05)
    assert client.rpc.tracker.pending_count_for_node("main1") == 0
    await client.close()


@pytest.mark.asyncio
async def test_signin_response_wrong_node_does_not_resolve() -> None:
    client = MinesweeperClient(ClientConfig(request_timeout=0.05))
    client.auth.state._ticket = "t"
    client.auth.state._session_token = "s"
    client.auth.state.session_id = 1
    conn = _DummyConn(node="main1")
    client.roles._connections["main"] = conn  # type: ignore[attr-defined]

    async def send_and_respond_wrong_node(event: str, data=None, *, ack_id: int | None = None) -> None:
        conn.transport.sent.append((event, data))
        req_id = data[2]
        from minesweeper_sdk.roles.connection import RoleConnection
        rc = RoleConnection(
            role="main", node="main2", config=client.config,
            auth_manager=client.auth, tracker=client.rpc.tracker, event_dispatcher=client.events,
        )
        pkt = SocketIOPacket(SocketIOPacketType.EVENT, data=["response", [req_id, "ApiEvent", [{"ok": True}]]])
        await rc._handle_packet(pkt)  # type: ignore[attr-defined]

    conn.transport.send_event = send_and_respond_wrong_node  # type: ignore[method-assign]
    with pytest.raises(RPCTimeoutError):
        await client._send_main_auth_rpc("SignInWS", {"usernameOrEmail": "u", "password": "p"}, timeout=0.05)
    assert client.rpc.tracker.pending_count_for_node("main1") == 0
    await client.close()


@pytest.mark.asyncio
async def test_signin_timeout_boundary_response_before_cancel_is_resolved() -> None:
    """If response arrives before wait_for raises/cancels, future resolves (no timeout)."""
    client = MinesweeperClient(ClientConfig(request_timeout=1.0))
    client.auth.state._ticket = "t"
    client.auth.state._session_token = "s"
    client.auth.state.session_id = 1
    conn = _DummyConn()
    client.roles._connections["main"] = conn  # type: ignore[attr-defined]

    async def send_and_respond_fast(event: str, data=None, *, ack_id: int | None = None) -> None:
        conn.transport.sent.append((event, data))
        req_id = data[2]
        # resolve directly in tracker (same effect as packet handler)
        client.rpc.tracker.resolve("main1", req_id, "ApiEvent", {"credentials": {"session": "ok", "sessionId": 1, "ticket": "t"}})

    conn.transport.send_event = send_and_respond_fast  # type: ignore[method-assign]
    payload = await client._send_main_auth_rpc("SignInWS", {"usernameOrEmail": "u", "password": "p"}, timeout=1.0)
    assert payload["credentials"]["session"] == "ok"
    await client.close()


@pytest.mark.asyncio
async def test_signin_response_after_cancellation_is_ignored(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="minesweeper_sdk")
    client = MinesweeperClient(ClientConfig(request_timeout=0.01))
    client.auth.state._ticket = "t"
    client.auth.state._session_token = "s"
    client.auth.state.session_id = 1
    conn = _DummyConn()
    client.roles._connections["main"] = conn  # type: ignore[attr-defined]

    captured: dict[str, int] = {}

    async def capture_send(event: str, data=None, *, ack_id: int | None = None) -> None:
        conn.transport.sent.append((event, data))
        captured["req_id"] = data[2]

    conn.transport.send_event = capture_send  # type: ignore[method-assign]
    with pytest.raises(RPCTimeoutError):
        await client._send_main_auth_rpc("SignInWS", {"usernameOrEmail": "u", "password": "p"}, timeout=0.01)

    req_id = captured["req_id"]
    assert client.rpc.tracker.pending_count_for_node("main1") == 0

    from minesweeper_sdk.roles.connection import RoleConnection
    rc = RoleConnection(
        role="main", node="main1", config=client.config,
        auth_manager=client.auth, tracker=client.rpc.tracker, event_dispatcher=client.events,
    )
    pkt = SocketIOPacket(SocketIOPacketType.EVENT, data=["response", [req_id, "ApiEvent", [{"credentials": {"session": "late"}}]]])
    await rc._handle_packet(pkt)  # type: ignore[attr-defined]
    assert any(getattr(r, "stage", None) == "late_response_ignored" for r in caplog.records)
    await client.close()


@pytest.mark.asyncio
async def test_auth_rpc_timeout_pending_count_logged_after_cancel(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING, logger="minesweeper_sdk")
    client = MinesweeperClient(ClientConfig(request_timeout=0.01))
    client.auth.state._ticket = "t"
    client.auth.state._session_token = "s"
    client.auth.state.session_id = 1
    conn = _DummyConn()
    client.roles._connections["main"] = conn  # type: ignore[attr-defined]

    with pytest.raises(RPCTimeoutError):
        await client._send_main_auth_rpc("SignInWS", {"usernameOrEmail": "u", "password": "p"}, timeout=0.01)

    recs = [r for r in caplog.records if getattr(r, "stage", None) == "auth_rpc_response_timeout"]
    assert recs
    # after cancel, this request should be gone
    assert recs[-1].pending_rpc_count == 0
    await client.close()


@pytest.mark.asyncio
async def test_authorized_connection_with_signin_timeout_is_unconfirmed() -> None:
    """Authorized=True means transport/role authorized; does not imply SignInWS success."""
    client = MinesweeperClient(ClientConfig(request_timeout=0.01))
    client.auth.state._ticket = "t"
    client.auth.state._session_token = "s"
    client.auth.state.session_id = 1
    conn = _DummyConn()
    conn.authorized = True
    conn.transport.connected = True
    client.roles._connections["main"] = conn  # type: ignore[attr-defined]

    with pytest.raises(RPCTimeoutError):
        await client._send_main_auth_rpc("SignInWS", {"usernameOrEmail": "u", "password": "p"}, timeout=0.01)
    # auth state unchanged by RPC timeout in client layer (authorization manager handles ambiguity)
    assert conn.authorized is True
    await client.close()
