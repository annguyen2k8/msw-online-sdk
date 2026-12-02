"""Deterministic mock-based tests for MinesweeperClient.search_players."""

import json
from pathlib import Path

import pytest
from aiohttp import WSMsgType, web

from minesweeper_sdk import (
    AuthConfig,
    ClientConfig,
    MinesweeperClient,
    PlayerSearchResult,
    RPCTimeoutError,
    ValidationError,
)

ROOT = Path(__file__).resolve().parents[2]


async def _start_search_server():
    app = web.Application()
    state = {"queries": []}

    async def authorize(request: web.Request) -> web.Response:
        return web.json_response({
            "session": "mock_sess",
            "sessionId": 100,
            "ticket": "mock_tkt",
            "ticketExpiresAt": 9999999999000,
            "userId": 21,
            "isNewUser": False,
        })

    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_str('0{"sid":"s","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}')

        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            raw = msg.data
            if raw.startswith("40"):
                await ws.send_str('40{"sid":"sio"}')
                await ws.send_str('42["authorized",{"ticket":"t2","sessionId":100,"ticketExpiresAt":9999999999999}]')
            elif raw.startswith("41"):
                await ws.close()
                break
            elif raw.startswith("42"):
                ev = json.loads(raw[2:])
                if ev[0] == "request":
                    ctrl, req_obj, rid, _ = ev[1]
                    if ctrl == "SearchUserWS":
                        state["queries"].append(req_obj)
                        q = req_obj["query"].lower()
                        if q == "timeout":
                            continue
                        if q == "empty":
                            payload = {"result": [], "userId": None, "isActive": False}
                        elif q == "dup":
                            payload = {
                                "result": [
                                    {"id": 1, "username": "Alex", "country": "US"},
                                    {"id": 2, "username": "Alex", "country": "UA"},
                                    {"id": 3, "username": None, "country": "DE"},
                                ],
                                "userId": 1 if req_obj["isFinal"] else None,
                                "isActive": bool(req_obj["isFinal"]),
                            }
                        else:
                            payload = {
                                "result": [{"id": 5071, "username": "alex", "country": "UA"}],
                                "userId": 5071 if req_obj["isFinal"] else None,
                                "isActive": True,
                            }
                        await ws.send_str("42" + json.dumps(["response", [rid, "ApiEvent", [payload]]]))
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
async def test_search_players_success_limit_duplicates_and_empty():
    runner, port, state = await _start_search_server()
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            rate_limit_interval=0.01,
            request_timeout=0.3,
            auth=AuthConfig(device_id="srch001", auto_authorize=True),
        )
        async with MinesweeperClient(cfg) as client:
            res = await client.search_players("  alex  ")
            assert res == [PlayerSearchResult(id=5071, username="alex", country="UA")]

            dups = await client.search_players("dup", limit=2)
            assert len(dups) == 2
            assert dups[0].id == 1 and dups[1].id == 2 and dups[0].username == dups[1].username

            all_dups = await client.search_players("dup", exact=True)
            assert len(all_dups) == 3
            assert all_dups[2].username is None

            empty = await client.search_players("empty")
            assert empty == []

            with pytest.raises(ValidationError):
                await client.search_players("   ")
            with pytest.raises(ValidationError):
                await client.search_players("alex", limit=0)
            with pytest.raises(RPCTimeoutError):
                await client.search_players("timeout", timeout=0.1)

            assert state["queries"][0] == {"query": "alex", "isFinal": False}
            assert state["queries"][2] == {"query": "dup", "isFinal": True}
    finally:
        await runner.cleanup()
