"""Deterministic mock tests verifying forensic hypotheses for SignInWS timeout."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

import pytest
from aiohttp import WSMsgType, web

from minesweeper_sdk import (
    AuthConfig,
    ClientConfig,
    MinesweeperClient,
    ProtocolError,
    RPCResponseError,
    RPCTimeoutError,
    ReconnectConfig,
    ServerRPCError,
    TwoFactorRequiredError,
)


async def _start_mock_server(ws_behavior: str):
    """Start a local aiohttp mock server for /authorize and /mine-websocket/."""
    app = web.Application()
    future_exp = int((time.time() + 300) * 1000)
    state: dict[str, Any] = {
        "authorize_calls": 0,
        "ws_connects": 0,
        "received_wires": [],
        "pings_sent": 0,
        "pongs_received": 0,
    }

    async def authorize(request: web.Request) -> web.Response:
        state["authorize_calls"] += 1
        sess = request.query.get("s", "")
        if sess == "auth_sess_ok":
            return web.json_response(
                {
                    "session": "auth_sess_ok",
                    "sessionId": 200,
                    "ticket": "auth_tkt_ok",
                    "ticketExpiresAt": future_exp,
                    "userId": 555,
                    "user": {"id": 555, "username": "ForensicUser", "country": "US"},
                    "isNewUser": False,
                }
            )
        return web.json_response(
            {
                "session": "guest_sess_ok",
                "sessionId": 100,
                "ticket": "guest_tkt_ok",
                "ticketExpiresAt": future_exp,
                "userId": 123,
                "user": {"id": 123, "username": None, "country": "US"},
                "isNewUser": True,
            }
        )

    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        state["ws_connects"] += 1
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_str('0{"sid":"s","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}')

        ping_task: asyncio.Task[None] | None = None

        async def send_pings() -> None:
            while not ws.closed:
                await asyncio.sleep(0.02)
                if ws.closed:
                    break
                state["pings_sent"] += 1
                await ws.send_str("2")

        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                raw = msg.data
                if raw == "3":
                    state["pongs_received"] += 1
                    continue
                if raw.startswith("40"):
                    await ws.send_str('40{"sid":"sio"}')
                    await ws.send_str(
                        f'42["authorized",{{"ticket":"t_ws","sessionId":100,"ticketExpiresAt":{future_exp}}}]'
                    )
                    if ws_behavior == "silent_drop_with_heartbeat":
                        ping_task = asyncio.create_task(send_pings())
                elif raw.startswith("41"):
                    await ws.close()
                    break
                elif raw.startswith("42"):
                    ev = json.loads(raw[2:])
                    if ev[0] == "request":
                        wire = ev[1]
                        state["received_wires"].append(wire)
                        ctrl, _payload, rid, _ver = wire
                        if ws_behavior == "happy_2fa":
                            if ctrl == "SignInWS":
                                resp = {
                                    "auth": {
                                        "purpose": "login",
                                        "token": "tok_2fa_1",
                                        "email": "f***@example.com",
                                        "stage": 1,
                                        "expiresAt": future_exp,
                                    }
                                }
                                await ws.send_str("42" + json.dumps(["response", [rid, "ApiEvent", [resp]]]))
                            elif ctrl == "User2faWS":
                                resp = {
                                    "credentials": {
                                        "session": "auth_sess_ok",
                                        "sessionId": 200,
                                        "ticket": "auth_tkt_ok",
                                        "ticketExpiresAt": future_exp,
                                    }
                                }
                                await ws.send_str("42" + json.dumps(["response", [rid, "ApiEvent", [resp]]]))
                        elif ws_behavior == "silent_drop_with_heartbeat":
                            # Intentionally send no response for SignInWS while heartbeat continues
                            pass
                        elif ws_behavior == "non_api_old_version":
                            await ws.send_str("42" + json.dumps(["response", [rid, "OldVersionEvent", []]]))
                        elif ws_behavior == "non_api_too_many_requests":
                            await ws.send_str("42" + json.dumps(["response", [rid, "TooManyRequestsEvent", [5]]]))
                        elif ws_behavior == "reader_crash_binary_packet":
                            # Socket.IO BINARY_EVENT ("5...") causes decode_socketio ProtocolError in _read_loop
                            await ws.send_str('451-["response",[1000,"ApiEvent",[{"_placeholder":true}]]]')
                        elif ws_behavior == "string_req_id":
                            await ws.send_str(
                                "42" + json.dumps(["response", [str(rid), "ApiEvent", [{"credentials": {}}]]])
                            )
        finally:
            if ping_task is not None:
                ping_task.cancel()
                try:
                    await ping_task
                except asyncio.CancelledError:
                    pass
        return ws

    app.router.add_get("/authorize", authorize)
    app.router.add_get("/mine-websocket/", ws_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    return runner, site._server.sockets[0].getsockname()[1], state


def _make_client(port: int, *, timeout: float = 0.08) -> MinesweeperClient:
    return MinesweeperClient(
        ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            request_timeout=timeout,
            rate_limit_interval=0.0,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="demo001"),
        )
    )


def _assert_timeout_diag(caplog: pytest.LogCaptureFixture) -> None:
    recs = [r for r in caplog.records if getattr(r, "stage", None) == "auth_rpc_response_timeout"]
    assert recs, "Expected auth_rpc_response_timeout diagnostic log"
    rec = recs[-1]
    assert rec.controller == "SignInWS"
    assert rec.role == "main"
    assert rec.req_id == 1000
    assert rec.request_sent is True
    assert rec.transport_connected is True
    assert rec.authorized is True
    assert rec.pending_rpc_count == 0


@pytest.mark.asyncio
async def test_forensic_happy_path_2fa_still_works_on_valid_server_responses() -> None:
    runner, port, state = await _start_mock_server("happy_2fa")
    try:
        async with _make_client(port, timeout=1.0) as client:
            with pytest.raises(TwoFactorRequiredError):
                await client.auth.login("ForensicUser", "pw", timeout=1.0)
            info = await client.auth.complete_2fa("123456", timeout=1.0)
            assert info.authenticated is True
            assert info.username == "ForensicUser"
            assert len(state["received_wires"]) == 2
            assert state["received_wires"][0][0] == "SignInWS"
            assert state["received_wires"][0][2] == 1000
            assert state["received_wires"][0][3] == 1069
            assert state["received_wires"][1][0] == "User2faWS"
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_forensic_h1_silent_server_drop_with_active_heartbeat_matches_symptom(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="minesweeper_sdk")
    runner, port, state = await _start_mock_server("silent_drop_with_heartbeat")
    try:
        async with _make_client(port, timeout=0.08) as client:
            with pytest.raises(RPCTimeoutError, match="SignInWS timed out"):
                await client.auth.login("ForensicUser", "pw", timeout=0.08)
            _assert_timeout_diag(caplog)
            # Single SignInWS attempt only (no automatic retry)
            assert len(state["received_wires"]) == 1
            assert state["pongs_received"] >= 1
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("behavior", "expected_handler"),
    [
        ("non_api_old_version", "OldVersionEvent"),
        ("non_api_too_many_requests", "TooManyRequestsEvent"),
    ],
)
async def test_forensic_h2_non_api_response_handler_rejects_pending_rpc_immediately(
    behavior: str,
    expected_handler: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="minesweeper_sdk")
    runner, port, state = await _start_mock_server(behavior)
    try:
        async with _make_client(port, timeout=5.0) as client:
            with pytest.raises(RPCResponseError) as exc_info:
                await client.auth.login("ForensicUser", "pw", timeout=5.0)
            assert isinstance(exc_info.value, ServerRPCError)
            assert exc_info.value.handler_name == expected_handler
            assert exc_info.value.controller == "SignInWS"
            assert exc_info.value.req_id == 1000
            assert client.rpc.tracker.pending_count == 0
            assert len(state["received_wires"]) == 1
            recs = [r for r in caplog.records if getattr(r, "stage", None) == "rpc_protocol_error_response"]
            assert recs
            assert recs[-1].handler_name == expected_handler
            assert recs[-1].req_id == 1000
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_forensic_h3_reader_loop_exception_fails_pending_rpc_and_updates_state(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="minesweeper_sdk")
    runner, port, _state = await _start_mock_server("reader_crash_binary_packet")
    try:
        async with _make_client(port, timeout=5.0) as client:
            with pytest.raises(ProtocolError):
                await client.auth.login("ForensicUser", "pw", timeout=5.0)
            conn = client.roles.get_connection("main")
            assert conn is not None
            assert conn.transport.connected is False
            assert conn.authorized is False
            assert client.rpc.tracker.pending_count == 0
            term = [r for r in caplog.records if getattr(r, "reason", None) == "protocol_error"]
            assert term
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_forensic_h4_string_req_id_ignored_as_late_response_and_times_out(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="minesweeper_sdk")
    runner, port, _state = await _start_mock_server("string_req_id")
    try:
        async with _make_client(port, timeout=0.06) as client:
            with pytest.raises(RPCTimeoutError, match="SignInWS timed out"):
                await client.auth.login("ForensicUser", "pw", timeout=0.06)
            _assert_timeout_diag(caplog)
            late = [r for r in caplog.records if getattr(r, "stage", None) == "late_response_ignored"]
            assert late
    finally:
        await runner.cleanup()
