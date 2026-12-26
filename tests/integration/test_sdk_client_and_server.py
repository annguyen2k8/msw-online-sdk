"""Integration tests against a local mock aiohttp Engine.IO/Socket.IO server."""

import asyncio
import json
from pathlib import Path

import pytest
from aiohttp import WSMsgType, web

from minesweeper_sdk import (
    AuthConfig,
    ClientConfig,
    MinesweeperClient,
    ReconnectConfig,
    RPCTimeoutError,
    ServerRPCError,
    UnsafeControllerError,
)

ROOT = Path(__file__).resolve().parents[2]


async def _start_mock_server():
    app = web.Application()
    state = {"pongs": 0, "ws_connections": 0, "drop_first": False}

    async def authorize(request: web.Request) -> web.Response:
        d = request.query.get("d", "")
        if len(d) != 7:
            return web.Response(status=400, text="bad device id")
        return web.json_response({
            "session": "mock_sess_tok",
            "sessionId": 100,
            "ticket": "mock_ticket_tok",
            "ticketExpiresAt": 9999999999000,
            "userId": 12,
            "isNewUser": True,
        })

    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        state["ws_connections"] += 1
        conn_num = state["ws_connections"]
        ws = web.WebSocketResponse()
        await ws.prepare(request)

        await ws.send_str('0{"sid":"mock_sid","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}')

        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            raw = msg.data
            if raw == "3":
                state["pongs"] += 1
            elif raw.startswith("40"):
                await ws.send_str('40{"sid":"mock_sio_sid"}')
                await ws.send_str('42["authorized",{"ticket":"mock_ticket_2","sessionId":100,"ticketExpiresAt":9999999999999}]')
                if state["drop_first"] and conn_num == 1:
                    await ws.close()
                    break
                # Send Engine.IO PING to verify PONG handling
                await ws.send_str("2")
            elif raw.startswith("41"):
                await ws.close()
                break
            elif raw.startswith("42"):
                ev = json.loads(raw[2:])
                if ev[0] == "request":
                    ctrl, _req_obj, rid, _ver = ev[1]
                    if ctrl == "GetRanksTableWS":
                        await ws.send_str("42" + json.dumps(["response", [rid, "ApiEvent", [{"ranksCount": {"count100": 1}}]]]))
                    elif ctrl == "GetContactsWS":
                        await ws.send_str("42" + json.dumps(["response", [None, "ContactsEvent", [[]]]]))
                        await ws.send_str("42" + json.dumps(["response", [rid, "ApiEvent", [None]]]))
                    elif ctrl == "GetGuidesWS":
                        await ws.send_str("42" + json.dumps(["response", [rid, "SkipEvent", []]]))
                    elif ctrl == "GetHofTableWS":
                        # Deliberately do not reply to test timeout
                        pass
                    elif ctrl == "GetArenaDataWS":
                        await ws.send_str("42" + json.dumps(["server_error", "mock error"]))
                    elif ctrl == "GetAllEventsWS":
                        await ws.send_str("42" + json.dumps(["response", [None, "UnmappedCustomEvent", {"x": 1}]]))
                        await ws.send_str("42" + json.dumps(["response", [rid, "ApiEvent", [{"ok": True}]]]))

        return ws

    app.router.add_get("/authorize", authorize)
    app.router.add_get("/mine-websocket/", ws_handler)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    return runner, port, state


@pytest.mark.asyncio
async def test_client_lifecycle_rpc_events_and_safety():
    runner, port, state = await _start_mock_server()
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            request_timeout=0.4,
            rate_limit_interval=0.01,
            auth=AuthConfig(device_id="test123", auto_authorize=True),
        )
        seen_contacts = []
        seen_unknown = []

        async with MinesweeperClient(cfg) as client:
            assert client.capabilities.live_session_active is True
            assert client.connection_status.authorized is True

            client.on_event("ContactsEvent", lambda name, payload: seen_contacts.append((name, payload)))
            client.events.subscribe_unknown(lambda name, payload: seen_unknown.append((name, payload)))

            # 1. Verified ApiEvent RPC
            res = await client.call_rpc("GetRanksTableWS", None)
            assert res is not None
            assert res.payload == {"ranksCount": {"count100": 1}}

            # 2. Server-push ContactsEvent + ApiEvent
            res2 = await client.call_rpc("GetContactsWS", None)
            assert res2 is not None
            assert len(seen_contacts) == 1

            # 3. SkipEvent handling
            res3 = await client.call_rpc("GetGuidesWS", None)
            assert res3 is not None and res3.event_name == "SkipEvent"

            # 4. Unknown event fallback
            res4 = await client.call_rpc("GetAllEventsWS", None)
            assert res4 is not None and res4.payload == {"ok": True}
            assert seen_unknown == [("UnmappedCustomEvent", {"x": 1})]

            # 5. Timeout handling
            with pytest.raises(RPCTimeoutError):
                await client.call_rpc("GetHofTableWS", None, timeout=0.15)

            # 6. Unsafe/admin controller blocked
            with pytest.raises(UnsafeControllerError):
                await client.call_rpc("AdminGetDataWS", None)

            # 7. Server error propagation
            with pytest.raises(ServerRPCError):
                await client.call_rpc("GetArenaDataWS", None)

            assert state["pongs"] >= 1
            assert client.connection_status.roles["main"].connected is True

        assert client.connection_status.authorized is False
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_reconnect_on_drop():
    runner, port, state = await _start_mock_server()
    state["drop_first"] = True
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            reconnect=ReconnectConfig(enabled=True, initial_delay=0.05, max_delay=0.1, max_attempts=3),
            auth=AuthConfig(device_id="test123", auto_authorize=True),
        )
        async with MinesweeperClient(cfg) as client:
            await client.connect_role("main")
            await asyncio.sleep(0.25)
            assert state["ws_connections"] >= 2
            assert client.connection_status.roles["main"].connected is True
    finally:
        await runner.cleanup()
