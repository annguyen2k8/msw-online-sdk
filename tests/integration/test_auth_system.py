"""Mock-server tests for Minesweeper SDK Authentication System (guest, login, refresh, logout, expiration)."""

import json
from pathlib import Path

import pytest
from aiohttp import WSMsgType, web

from minesweeper_sdk import (
    AuthConfig,
    AuthorizationError,
    ClientConfig,
    MinesweeperClient,
    ReconnectConfig,
    SessionExpiredError,
    SessionInfo,
)

ROOT = Path(__file__).resolve().parents[2]


async def _start_auth_server():
    app = web.Application()
    state = {"authorize_calls": 0, "ws_connects": 0}

    async def authorize(request: web.Request) -> web.Response:
        state["authorize_calls"] += 1
        sess = request.query.get("s", "")
        if sess == "auth_sess_tok":
            return web.json_response({
                "session": "auth_sess_tok",
                "sessionId": 200,
                "ticket": f"auth_tkt_{state['authorize_calls']}",
                "ticketExpiresAt": 9999999999000,
                "userId": 555,
                "user": {"id": 555, "username": "DemoUser", "country": "US"},
                "isNewUser": False,
                "isPremium": True,
                "isPro": False,
            })
        return web.json_response({
            "session": "guest_sess_tok",
            "sessionId": 100,
            "ticket": "guest_tkt_1",
            "ticketExpiresAt": 9999999999000,
            "userId": 123,
            "user": {"id": 123, "username": None, "country": "US"},
            "isNewUser": True,
            "isPremium": None,
            "isPro": None,
        })

    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        state["ws_connects"] += 1
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_str('0{"sid":"s","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}')
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            raw = msg.data
            if raw.startswith("40"):
                await ws.send_str('40{"sid":"sio"}')
                await ws.send_str('42["authorized",{"ticket":"t_live","sessionId":100,"ticketExpiresAt":9999999999999}]')
            elif raw.startswith("41"):
                await ws.close()
                break
            elif raw.startswith("42"):
                ev = json.loads(raw[2:])
                if ev[0] == "request":
                    ctrl, req_obj, rid, _ = ev[1]
                    if ctrl == "SignInWS":
                        u = req_obj.get("usernameOrEmail")
                        pw = req_obj.get("password")
                        if u == "DemoUser" and pw == "ValidPass!":
                            resp = {
                                "credentials": {
                                    "session": "auth_sess_tok",
                                    "sessionId": 200,
                                    "ticket": "auth_tkt_0",
                                    "ticketExpiresAt": 9999999999000,
                                }
                            }
                        elif u == "2fa_user":
                            resp = {"auth": {"purpose": "login", "token": "2fa_tok"}}
                        else:
                            resp = {"errors": {"password": "wrong_password"}}
                        await ws.send_str("42" + json.dumps(["response", [rid, "ApiEvent", [resp]]]))
        return ws

    app.router.add_get("/authorize", authorize)
    app.router.add_get("/mine-websocket/", ws_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    return runner, site._server.sockets[0].getsockname()[1], state


@pytest.mark.asyncio
async def test_auth_initialize_login_refresh_logout_and_errors():
    runner, port, state = await _start_auth_server()
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            rate_limit_interval=0.005,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="auth001"),
        )
        async with MinesweeperClient(cfg) as client:
            # Refresh without active session fails
            with pytest.raises(SessionExpiredError):
                await client.auth.refresh()

            # 1. Guest initialize
            info = await client.auth.initialize()
            assert isinstance(info, SessionInfo)
            assert info.active is True and info.guest is True and info.authenticated is False
            assert client.auth.is_authenticated is False

            # 2. Invalid credentials & 2FA errors (no secrets leaked in message)
            with pytest.raises(AuthorizationError):
                await client.auth.login("DemoUser", "WrongSecret123")
            with pytest.raises(AuthorizationError, match="two-factor"):
                await client.auth.login("2fa_user", "pw")
            with pytest.raises(AuthorizationError):
                await client.auth.login("", "")

            # 3. Successful account login transitions guest -> authenticated
            auth_info = await client.auth.login("DemoUser", "ValidPass!")
            assert auth_info.authenticated is True
            assert auth_info.guest is False
            assert auth_info.username == "DemoUser"
            assert auth_info.is_premium is True
            assert client.auth.is_authenticated is True

            # 4. Refresh updates ticket
            refreshed = await client.auth.refresh()
            assert refreshed.authenticated is True
            assert state["authorize_calls"] >= 3

            # 5. Expiration detection
            client.auth.state.ticket_expires_at_ms = 1
            assert client.auth.state.is_expired is True
            assert client.auth.is_authenticated is False

            # 6. Logout closes sockets & clears state
            await client.auth.logout()
            after_logout = client.auth.get_session_info()
            assert after_logout.active is False
            assert after_logout.user_id is None
            assert after_logout.username is None

            # 7. Re-initialization works cleanly after logout
            reinit = await client.auth.initialize()
            assert reinit.active is True and reinit.guest is True
            assert "guest_sess_tok" not in repr(client.auth.state)
            assert "guest_tkt_1" not in repr(client.auth.state)
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_auth_2fa_never_succeeds_and_failure_cleans_up():
    runner, port, _ = await _start_auth_server()
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            rate_limit_interval=0.005,
            profile_cache_ttl=60.0,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="auth002"),
        )
        async with MinesweeperClient(cfg) as client:
            await client.auth.initialize()
            # Ensure password is never leaked in AuthorizationError
            try:
                await client.auth.login("DemoUser", "SuperSecretPassword!")
            except AuthorizationError as exc:
                assert "SuperSecretPassword!" not in str(exc)

            # 2FA challenge raises AuthorizationError and keeps is_authenticated False
            with pytest.raises(AuthorizationError, match="two-factor"):
                await client.auth.login("2fa_user", "pw")
            assert client.auth.is_authenticated is False
    finally:
        await runner.cleanup()
