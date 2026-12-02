"""Deterministic tests for auth/connection diagnostics and timeout stage classification."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import pytest

from minesweeper_sdk import (
    AuthConfig,
    AuthorizationError,
    AuthorizedWaitTimeoutError,
    ClientConfig,
    ConnectionClosedError,
    MinesweeperClient,
    RPCTimeoutError,
    TwoFactorRequiredError,
)
from minesweeper_sdk.models import RPCResponse
from minesweeper_sdk.transport.socketio import SocketIOPacket, SocketIOPacketType


class _DummyHttpSession:
    closed = False


def _make_auth_manager(
    *,
    authorize_responses: list[dict[str, Any]],
    sign_in_payload: dict[str, Any],
    user_2fa_handler: Any = None,
):
    cfg = ClientConfig(auth=AuthConfig(device_id="diag001"))
    client = MinesweeperClient(cfg)
    auth = client.auth
    auth_calls: list[str] = []

    async def fake_http_authorize(_http_session, *, session_token: str, device_id: str, fingerprint: str):
        auth_calls.append(session_token)
        resp = authorize_responses.pop(0)
        if isinstance(resp, Exception):
            raise resp
        return resp

    async def fake_sign_in(_username: str, _password: str, *, timeout: float | None = None) -> dict[str, Any]:
        return sign_in_payload

    auth._http.authorize = fake_http_authorize  # type: ignore[method-assign]
    auth.bind_client_hooks(
        http_session_getter=lambda: _DummyHttpSession(),  # type: ignore[arg-type,return-value]
        sign_in_sender=fake_sign_in,
        user_2fa_sender=user_2fa_handler,
        disconnect_all=client._disconnect_roles_and_cache,
        on_user_change=None,
    )
    return client, auth, auth_calls


class _DummyTransport:
    def __init__(self) -> None:
        self.connected = True
        self.reconnect_attempts = 0
        self.sent: list[tuple[str, Any]] = []
        self.closed = False

    async def send_event(self, event_name: str, data: Any = None, *, ack_id: int | None = None) -> None:
        self.sent.append((event_name, data))

    async def close(self) -> None:
        self.closed = True
        self.connected = False


class _DummyConn:
    def __init__(self, node: str = "main1") -> None:
        self.node = node
        self.transport = _DummyTransport()
        self.authorized = True

    async def close(self) -> None:
        await self.transport.close()
        self.authorized = False


def _capture_records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.name.startswith("minesweeper_sdk")]


def _assert_no_sensitive(record: logging.LogRecord, secrets: list[str]) -> None:
    rendered = record.getMessage()
    extra = getattr(record, "__dict__", {})
    # Only inspect structured diagnostic fields; message may contain short tokens like controller names.
    safe_keys = {
        "stage","controller","role","req_id","elapsed_ms","timeout_s",
        "request_sent","transport_connected","authorized","pending_rpc_count","exception_type",
    }
    blob = rendered + " " + " ".join(f"{k}={v!r}" for k, v in extra.items() if k in safe_keys)
    for secret in secrets:
        assert secret not in blob


@pytest.mark.asyncio
async def test_auth_rpc_response_timeout_logs_stage_and_cancels(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="minesweeper_sdk")
    cfg = ClientConfig(request_timeout=0.01)
    client = MinesweeperClient(cfg)
    client.auth.state._ticket = "t"
    client.auth.state._session_token = "s"
    client.auth.state.session_id = 1
    conn = _DummyConn()
    client.roles._connections["main"] = conn  # type: ignore[attr-defined]

    with pytest.raises(RPCTimeoutError) as exc_info:
        await client._send_main_auth_rpc("SignInWS", {"usernameOrEmail": "u", "password": "p"}, timeout=0.01)

    assert "SignInWS timed out after 0.01s" in str(exc_info.value)
    assert client.rpc.tracker.pending_count_for_node("main1") == 0
    assert conn.transport.sent and conn.transport.sent[0][0] == "request"

    records = _capture_records(caplog)
    timeout_records = [r for r in records if getattr(r, "stage", None) == "auth_rpc_response_timeout"]
    assert timeout_records
    r = timeout_records[-1]
    assert r.controller == "SignInWS"
    assert r.role == "main"
    assert r.request_sent is True
    assert isinstance(r.req_id, int)
    assert r.timeout_s == 0.01
    assert isinstance(r.elapsed_ms, int)
    assert r.pending_rpc_count == 0
    assert r.exception_type == "TimeoutError"
    _assert_no_sensitive(r, ["password", "secret_session", "secret_ticket"])
    await client.close()


@pytest.mark.asyncio
async def test_auth_rpc_connection_closed_during_pending_rpc_logs_stage() -> None:
    cfg = ClientConfig(request_timeout=1.0)
    client = MinesweeperClient(cfg)
    client.auth.state._ticket = "t"
    client.auth.state._session_token = "s"
    client.auth.state.session_id = 1
    conn = _DummyConn()
    client.roles._connections["main"] = conn  # type: ignore[attr-defined]

    async def send_and_close(_event: str, _data: Any = None, *, ack_id: int | None = None) -> None:
        conn.transport.sent.append((_event, _data))
        # simulate disconnect failing pending RPCs
        client.rpc.tracker.fail_node("main1", ConnectionClosedError("Connection to main1 closed before RPC completed"))

    conn.transport.send_event = send_and_close  # type: ignore[method-assign]

    with pytest.raises(ConnectionClosedError):
        await client._send_main_auth_rpc("SignInWS", {"usernameOrEmail": "u", "password": "p"}, timeout=1.0)
    assert client.rpc.tracker.pending_count_for_node("main1") == 0
    await client.close()


@pytest.mark.asyncio
async def test_authorized_wait_timeout_classification_and_cleanup(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="minesweeper_sdk")
    cfg = ClientConfig(connect_timeout=0.01)
    client = MinesweeperClient(cfg)
    client.auth.state._ticket = "t"
    client.auth.state._session_token = "s"
    client.auth.state.session_id = 1

    from minesweeper_sdk.roles.connection import RoleConnection

    conn = RoleConnection(
        role="main",
        node="main1",
        config=cfg,
        auth_manager=client.auth,
        tracker=client.rpc.tracker,
        event_dispatcher=client.events,
    )

    class _NoAuthTransport:
        connected = True
        reconnect_attempts = 0

        async def connect(self, _session: Any) -> None:
            return None

        async def close(self) -> None:
            self.connected = False

    conn.transport = _NoAuthTransport()  # type: ignore[assignment]
    # Put a pending RPC to ensure cleanup on timeout.
    _, fut = client.rpc.tracker.allocate_and_register(client.rpc._allocator, "main1", "SignInWS")

    with pytest.raises(AuthorizedWaitTimeoutError) as exc_info:
        await conn.connect(object(), wait_authorized=True)  # type: ignore[arg-type]

    assert isinstance(exc_info.value.__cause__, asyncio.TimeoutError)
    assert conn.authorized is False
    assert fut.done()
    with pytest.raises(ConnectionClosedError):
        await fut
    assert client.rpc.tracker.pending_count_for_node("main1") == 0

    records = [r for r in caplog.records if getattr(r, "stage", None) == "authorized_wait_timeout"]
    assert records
    r = records[-1]
    assert r.role == "main"
    assert r.timeout_s == 0.01
    assert r.exception_type == "TimeoutError"
    await client.close()


@pytest.mark.asyncio
async def test_late_response_after_tracker_cancel_is_ignored(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="minesweeper_sdk")
    cfg = ClientConfig()
    client = MinesweeperClient(cfg)
    from minesweeper_sdk.roles.connection import RoleConnection

    conn = RoleConnection(
        role="main",
        node="main1",
        config=cfg,
        auth_manager=client.auth,
        tracker=client.rpc.tracker,
        event_dispatcher=client.events,
    )
    req_id, fut = client.rpc.tracker.allocate_and_register(client.rpc._allocator, "main1", "SignInWS")
    client.rpc.tracker.cancel("main1", req_id)
    assert fut.cancelled()

    pkt = SocketIOPacket(
        packet_type=SocketIOPacketType.EVENT,
        data=["response", [req_id, "ApiEvent", [{"ok": True}]]],
    )
    await conn._handle_packet(pkt)  # type: ignore[attr-defined]

    records = [r for r in caplog.records if getattr(r, "stage", None) == "late_response_ignored"]
    assert records
    r = records[-1]
    assert r.role == "main"
    assert r.req_id == req_id
    assert r.exception_type == "LateResponse"
    await client.close()


@pytest.mark.asyncio
async def test_auth_timeout_does_not_override_connect_timeout() -> None:
    cfg = ClientConfig(request_timeout=10.0, connect_timeout=15.0)
    client = MinesweeperClient(cfg)
    client.auth.state._ticket = "t"
    client.auth.state._session_token = "s"
    client.auth.state.session_id = 1
    conn = _DummyConn()
    client.roles._connections["main"] = conn  # type: ignore[attr-defined]

    with pytest.raises(RPCTimeoutError):
        await client._send_main_auth_rpc("SignInWS", {"usernameOrEmail": "u", "password": "p"}, timeout=0.01)

    assert cfg.connect_timeout == 15.0
    assert cfg.request_timeout == 10.0
    await client.close()


def test_authorized_wait_timeout_is_not_rpc_timeout() -> None:
    assert not issubclass(AuthorizedWaitTimeoutError, RPCTimeoutError)
    assert issubclass(AuthorizedWaitTimeoutError, Exception)
