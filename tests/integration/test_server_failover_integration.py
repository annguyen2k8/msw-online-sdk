import asyncio
import json

import pytest
from aiohttp import WSMsgType, web

from minesweeper_sdk import (
    AuthConfig,
    ClientConfig,
    MinesweeperClient,
    MinesweeperSDKError,
    ReconnectConfig,
    ServerSelectionConfig,
)


async def _start_mock_node(*, node_id="chat1", drop_after_connect=None, drop_on_event=None, requests_out=None, delay_event=None, delay_seconds=0.0):
    app = web.Application()
    state = {"ws_connections": 0, "requests": requests_out if requests_out is not None else []}

    async def authorize(request):
        return web.json_response({
            "ticket": "t1",
            "session": "s1",
            "sessionId": 1,
            "ticketExpiresAt": 9999999999999,
            "userId": 12,
            "isNewUser": False,
        })

    async def ping(request):
        return web.Response(text="OK")

    async def ws_handler(request: web.Request):
        state["ws_connections"] += 1
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_str('0{"sid":"s","upgrades":[],"pingInterval":250,"pingTimeout":250,"maxPayload":1000000}')
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            raw = msg.data
            if raw == "2":
                await ws.send_str("3")
            elif raw.startswith("40"):
                await ws.send_str('40{"sid":"sio"}')
                await ws.send_str('42["authorized",{"ticket":"t2","sessionId":1,"ticketExpiresAt":9999999999999}]')
                if drop_after_connect is not None and state["ws_connections"] >= drop_after_connect:
                    await ws.close()
                    return ws
            elif raw.startswith("42"):
                ev = json.loads(raw[2:])
                if ev[0] == "request":
                    ctrl, payload, rid, _ver = ev[1]
                    state["requests"].append((node_id, ctrl, payload))
                    if drop_on_event == ctrl:
                        await ws.close()
                        return ws
                    if delay_event == ctrl and delay_seconds > 0:
                        await asyncio.sleep(delay_seconds)
                    await ws.send_str("42" + json.dumps(["response", [rid, "ApiEvent", [{"ok": True, "node": node_id, "ctrl": ctrl}]]]))
            elif raw.startswith("41"):
                await ws.close()
                break
        return ws

    app.router.add_get("/authorize", authorize)
    app.router.add_get("/ping", ping)
    app.router.add_get("/mine-websocket/", ws_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    return runner, port, state


@pytest.mark.asyncio
async def test_auto_failover_disabled_emits_event(monkeypatch):
    runner, port, _ = await _start_mock_node(drop_after_connect=1)
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            request_timeout=0.3,
            connect_timeout=0.5,
            reconnect=ReconnectConfig(enabled=True, initial_delay=0.01, max_delay=0.02, max_attempts=1),
            server_selection=ServerSelectionConfig(mode="auto"),
            auth=AuthConfig(device_id="test123", auto_authorize=True),
        )
        events = []
        async with MinesweeperClient(cfg) as client:
            client.on_event("server_selection_failover", lambda _n, p: events.append(p))
            await client.connect_role("main")
            await asyncio.sleep(0.5)
        assert any(e.get("switched") is False and "disabled" in e.get("reason", "") for e in events)
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_default_server_selection_config_values():
    cfg = ClientConfig()
    assert cfg.server_selection.mode == "auto"
    client = MinesweeperClient(cfg)
    client.auth.state.user_id = 12
    assert client.roles.resolve_node_for_role("main") == "main3"
    await client.close()


@pytest.mark.asyncio
async def test_failover_role_returns_disabled_result():
    cfg = ClientConfig()
    async with MinesweeperClient(cfg) as client:
        client.auth.state.user_id = 12
        res = await client.failover_role("chat")
        assert res.switched is False
        assert "disabled" in res.reason


@pytest.mark.asyncio
async def test_set_game_server_rejects_non_selectable():
    cfg = ClientConfig()
    async with MinesweeperClient(cfg) as client:
        with pytest.raises(MinesweeperSDKError):
            await client.set_game_server("fran3")  # extra instance, not selectable
        with pytest.raises(MinesweeperSDKError):
            await client.set_game_server("chat1")
