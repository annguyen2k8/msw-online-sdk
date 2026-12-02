"""Concurrency, cancellation, lock-release, cache-identity, and state-invariant tests for auth."""

import asyncio
import json
from pathlib import Path

import pytest
from aiohttp import WSMsgType, web

from minesweeper_sdk import (
    AuthConfig,
    AuthorizationError,
    ClientConfig,
    MinesweeperClient,
    PlayerProfile,
    ReconnectConfig,
    SessionExpiredError,
)

ROOT = Path(__file__).resolve().parents[2]


async def _start_reliability_server():
    app = web.Application()
    state = {"authorize_delay": 0.0, "fail_next_authorize": False, "ws_open": 0, "ws_closed": 0}

    async def authorize(request: web.Request) -> web.Response:
        if state["authorize_delay"] > 0:
            await asyncio.sleep(state["authorize_delay"])
        if state["fail_next_authorize"]:
            state["fail_next_authorize"] = False
            return web.Response(status=500, text="server error")
        sess = request.query.get("s", "")
        if sess == "acct_sess":
            return web.json_response({
                "session": "acct_sess",
                "sessionId": 202,
                "ticket": "acct_tkt",
                "ticketExpiresAt": 9999999999000,
                "userId": 777,
                "user": {"id": 777, "username": "AcctUser", "country": "US"},
            })
        return web.json_response({
            "session": "guest_sess",
            "sessionId": 101,
            "ticket": "guest_tkt",
            "ticketExpiresAt": 9999999999000,
            "userId": 111,
            "user": {"id": 111, "username": None, "country": "US"},
        })

    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        state["ws_open"] += 1
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_str('0{"sid":"s","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}')
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                raw = msg.data
                if raw.startswith("40"):
                    await ws.send_str('40{"sid":"sio"}')
                    await ws.send_str('42["authorized",{"ticket":"t_live","sessionId":101,"ticketExpiresAt":9999999999999}]')
                elif raw.startswith("41"):
                    await ws.close()
                    break
                elif raw.startswith("42"):
                    ev = json.loads(raw[2:])
                    if ev[0] == "request":
                        ctrl, _, rid, _ = ev[1]
                        if ctrl == "SignInWS":
                            resp = {"credentials": {"session": "acct_sess", "sessionId": 202, "ticket": "t0", "ticketExpiresAt": 9999999999000}}
                            await ws.send_str("42" + json.dumps(["response", [rid, "ApiEvent", [resp]]]))
        finally:
            state["ws_closed"] += 1
        return ws

    app.router.add_get("/authorize", authorize)
    app.router.add_get("/mine-websocket/", ws_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    return runner, site._server.sockets[0].getsockname()[1], state


@pytest.mark.asyncio
async def test_concurrent_auth_ops_and_repeated_logout():
    runner, port, state = await _start_reliability_server()
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            rate_limit_interval=0.005,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="rel0001"),
        )
        async with MinesweeperClient(cfg) as client:
            # Concurrent initialize + refresh calls serialize cleanly
            r1, r2 = await asyncio.gather(client.auth.initialize(), client.auth.initialize())
            assert r1.active and r2.active

            await client.connect_role("main")
            assert client.connection_status.roles["main"].connected is True

            # Repeated logout is idempotent and closes all sockets
            await asyncio.gather(client.auth.logout(), client.auth.logout())
            assert client.auth.get_session_info().active is False
            assert client.connection_status.roles["main"].connected is False
            assert not client.auth._auth_lock.locked()
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_login_cancellation_and_reauth_failure_cleanup():
    runner, port, state = await _start_reliability_server()
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            rate_limit_interval=0.005,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="rel0002"),
        )
        async with MinesweeperClient(cfg) as client:
            await client.auth.initialize()
            # Fail re-authorize after SignInWS returns credentials -> state must be cleared
            state["fail_next_authorize"] = True
            with pytest.raises(AuthorizationError):
                await client.auth.login("AcctUser", "pw")
            assert client.auth.is_authenticated is False
            assert client.auth.get_session_info().active is False
            assert not client.auth._auth_lock.locked()

            # Cancellation during slow refresh releases lock and preserves CancelledError
            await client.auth.initialize()
            state["authorize_delay"] = 0.2
            t = asyncio.create_task(client.auth.refresh())
            await asyncio.sleep(0.03)
            t.cancel()
            with pytest.raises(asyncio.CancelledError):
                await t
            assert not client.auth._auth_lock.locked()
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_cache_retained_on_refresh_and_cleared_on_identity_change():
    runner, port, _ = await _start_reliability_server()
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            profile_cache_ttl=60.0,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="rel0003"),
        )
        async with MinesweeperClient(cfg) as client:
            await client.auth.initialize()
            client._profile_cache[5071] = (9999999999.0, PlayerProfile(id=5071, username="alex"))

            # Refresh keeps same user_id (111) -> cache preserved
            await client.auth.refresh()
            assert 5071 in client._profile_cache

            # Login changes user_id (111 -> 777) -> cache invalidated
            await client.auth.login("AcctUser", "pw")
            assert 5071 not in client._profile_cache
            assert client.auth.is_authenticated is True
    finally:
        await runner.cleanup()
