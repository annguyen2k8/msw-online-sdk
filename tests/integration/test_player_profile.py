"""Deterministic mock-based tests for MinesweeperClient.get_player_profile and search-to-profile workflow."""

import json
from pathlib import Path

import pytest
from aiohttp import WSMsgType, web

from minesweeper_sdk import (
    AuthConfig,
    ClientConfig,
    ConnectionClosedError,
    MinesweeperClient,
    PlayerProfile,
    RPCTimeoutError,
    ReconnectConfig,
    ValidationError,
)

ROOT = Path(__file__).resolve().parents[2]


async def _start_profile_server():
    app = web.Application()
    state = {"detail_calls": 0}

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
                        payload = {
                            "result": [{"id": 336987, "username": "Alex  Freest", "country": "UA"}],
                            "userId": None,
                            "isActive": False,
                        }
                        await ws.send_str("42" + json.dumps(["response", [rid, "ApiEvent", [payload]]]))
                    elif ctrl == "GetUserDetailDataWS":
                        state["detail_calls"] += 1
                        uid = req_obj["userId"]
                        if uid == 999001:
                            continue  # timeout
                        if uid == 999002:
                            await ws.close()
                            break
                        if uid == 999999:
                            payload = {"user": None}
                        elif uid == 5071:
                            payload = {
                                "popupRandId": None,
                                "user": {"id": 5071, "username": "alex", "country": "UA", "info": None, "deletedBy": None, "eliteAt": None, "online": False, "fromMobile": False},
                                "userStat": None,
                                "seasonUserStat": None,
                                "allTalentPoints": 0,
                                "tokensUsed": {},
                            }
                        else:
                            payload = {
                                "popupRandId": None,
                                "user": {"id": uid, "username": "Alex  Freest", "country": "UA", "info": "hi", "deletedBy": None, "eliteAt": None, "online": True, "fromMobile": False},
                                "userStat": {"score": 70, "exp": 3288},
                                "seasonUserStat": None,
                                "allTalentPoints": 5,
                                "tokensUsed": {},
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
async def test_search_to_profile_and_cache():
    runner, port, state = await _start_profile_server()
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            rate_limit_interval=0.01,
            request_timeout=0.3,
            profile_cache_ttl=30.0,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="prof001", auto_authorize=True),
        )
        async with MinesweeperClient(cfg) as client:
            players = await client.search_players("alex")
            assert len(players) == 1

            # 1. Search-to-profile workflow + cache hit
            p1 = await client.get_player_profile(players[0].id)
            assert isinstance(p1, PlayerProfile)
            assert p1.id == 336987
            assert p1.username == "Alex  Freest"
            assert p1.user_stat == {"score": 70, "exp": 3288}
            assert p1.online is True

            p1_cached = await client.get_player_profile(336987)
            assert p1_cached == p1
            assert state["detail_calls"] == 1

            client.clear_profile_cache()
            await client.get_player_profile(336987)
            assert state["detail_calls"] == 2

            # 2. Optional/null fields
            p2 = await client.get_player_profile(5071)
            assert p2 is not None and p2.user_stat is None and p2.info is None

            # 3. Missing player returns None and is NOT cached
            miss = await client.get_player_profile(999999)
            assert miss is None
            calls_before = state["detail_calls"]
            await client.get_player_profile(999999)
            assert state["detail_calls"] == calls_before + 1

            # 4. Invalid user_id
            for bad in (0, -1, True, "5071"):
                with pytest.raises(ValidationError):
                    await client.get_player_profile(bad)  # type: ignore[arg-type]

            # 5. Timeout
            with pytest.raises(RPCTimeoutError):
                await client.get_player_profile(999001, timeout=0.1)

            # 6. Disconnect during lookup
            with pytest.raises(ConnectionClosedError):
                await client.get_player_profile(999002)
    finally:
        await runner.cleanup()


@pytest.mark.asyncio
async def test_m12_player_profile_raw_and_unknown_preserved():
    runner, port, _state = await _start_profile_server()
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            rate_limit_interval=0.01,
            request_timeout=0.3,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="prof002", auto_authorize=True),
        )
        async with MinesweeperClient(cfg) as client:
            # 5071 payload has userStat None, allTalentPoints 0, tokensUsed {} in fixture server
            p = await client.get_player_profile(5071)
            assert p is not None
            assert p.raw_payload is not None
            assert p.raw_payload["user"]["id"] == 5071
            # no fabricated names/metadata
            assert "displayName" not in p.to_dict()
    finally:
        await runner.cleanup()
