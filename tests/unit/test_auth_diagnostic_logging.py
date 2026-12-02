"""Regression tests for auth diagnostic logging visibility and safety."""

from __future__ import annotations

import asyncio
import logging

import pytest

from minesweeper_sdk import ClientConfig, ConnectionClosedError, MinesweeperClient, RPCTimeoutError
from minesweeper_sdk.models import RPCResponse
from minesweeper_sdk.transport.socketio import SocketIOPacket, SocketIOPacketType


class _DummyTransport:
    def __init__(self) -> None:
        self.connected = True
        self.sent = []

    async def send_event(self, event_name, data=None, *, ack_id=None):
        self.sent.append((event_name, data))

    async def close(self):
        self.connected = False


class _DummyConn:
    def __init__(self, node="main1"):
        self.node = node
        self.transport = _DummyTransport()
        self.authorized = True

    async def close(self):
        await self.transport.close()
        self.authorized = False


@pytest.mark.asyncio
async def test_auth_rpc_timeout_default_formatter_includes_fields(caplog: pytest.LogCaptureFixture) -> None:
    # Simulate default formatter behavior: %(message)s only
    caplog.set_level(logging.WARNING, logger="minesweeper_sdk")
    caplog.handler.setFormatter(logging.Formatter("%(message)s"))

    client = MinesweeperClient(ClientConfig(request_timeout=0.01))
    client.auth.state._ticket = "t"
    client.auth.state._session_token = "s"
    client.auth.state.session_id = 1
    conn = _DummyConn()
    client.roles._connections["main"] = conn  # type: ignore[attr-defined]

    with pytest.raises(RPCTimeoutError):
        await client._send_main_auth_rpc("SignInWS", {"usernameOrEmail": "u", "password": "pw"}, timeout=0.01)

    msgs = [r.getMessage() for r in caplog.records if "auth_rpc_stage" in r.getMessage()]
    assert msgs
    msg = msgs[-1]
    assert "stage=auth_rpc_response_timeout" in msg
    assert "controller=SignInWS" in msg
    assert "req_id=" in msg
    assert "request_sent=True" in msg
    assert "timeout_s=0.01" in msg
    assert "exception_type=TimeoutError" in msg
    for secret in ["pw", "secret_session", "secret_ticket"]:
        assert secret not in msg
    await client.close()


@pytest.mark.asyncio
async def test_auth_rpc_timeout_user_formatter_has_extra_fields(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING, logger="minesweeper_sdk")
    caplog.handler.setFormatter(logging.Formatter("%(levelname)s %(name)s %(message)s %(stage)s %(controller)s"))

    client = MinesweeperClient(ClientConfig(request_timeout=0.01))
    client.auth.state._ticket = "t"
    client.auth.state._session_token = "s"
    client.auth.state.session_id = 1
    conn = _DummyConn()
    client.roles._connections["main"] = conn  # type: ignore[attr-defined]

    with pytest.raises(RPCTimeoutError):
        await client._send_main_auth_rpc("SignInWS", {"usernameOrEmail": "u", "password": "pw"}, timeout=0.01)

    recs = [r for r in caplog.records if getattr(r, "stage", None) == "auth_rpc_response_timeout"]
    assert recs
    r = recs[-1]
    assert r.controller == "SignInWS"
    assert r.request_sent is True
    assert isinstance(r.req_id, int)
    # formatted output should include extra fields too
    formatted = caplog.handler.format(r)
    assert "auth_rpc_response_timeout" in formatted
    assert "SignInWS" in formatted
    await client.close()


@pytest.mark.asyncio
async def test_late_response_log_includes_fields_with_default_formatter(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="minesweeper_sdk")
    caplog.handler.setFormatter(logging.Formatter("%(message)s"))
    client = MinesweeperClient(ClientConfig())
    from minesweeper_sdk.roles.connection import RoleConnection

    conn = RoleConnection(
        role="main",
        node="main1",
        config=client.config,
        auth_manager=client.auth,
        tracker=client.rpc.tracker,
        event_dispatcher=client.events,
    )
    req_id, fut = client.rpc.tracker.allocate_and_register(client.rpc._allocator, "main1", "SignInWS")
    client.rpc.tracker.cancel("main1", req_id)
    pkt = SocketIOPacket(packet_type=SocketIOPacketType.EVENT, data=["response", [req_id, "ApiEvent", [{"ok": True}]]])
    await conn._handle_packet(pkt)  # type: ignore[attr-defined]
    msgs = [r.getMessage() for r in caplog.records if "late_response_ignored" in r.getMessage()]
    assert msgs
    assert f"req_id={req_id}" in msgs[-1]
    assert "stage=late_response_ignored" in msgs[-1]
    await client.close()
