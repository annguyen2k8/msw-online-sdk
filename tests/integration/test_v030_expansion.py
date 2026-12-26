"""Mock-server tests for 0.3.0 Marketplace, paginated tables, Events, Equipment, and Shop APIs."""

import json
from pathlib import Path

import pytest
from aiohttp import WSMsgType, web

from minesweeper_sdk import (
    AuthConfig,
    ClientConfig,
    EstimatedPrice,
    MarketPrice,
    MinesweeperClient,
    ReconnectConfig,
    TablePage,
    ValidationError,
)

ROOT = Path(__file__).resolve().parents[2]


async def _start_v030_server():
    app = web.Application()

    async def authorize(request: web.Request) -> web.Response:
        return web.json_response({
            "session": "s",
            "sessionId": 1,
            "ticket": "t",
            "ticketExpiresAt": 9999999999000,
            "userId": 77,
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
                await ws.send_str('42["authorized",{"ticket":"t2","sessionId":1,"ticketExpiresAt":9999999999999}]')
            elif raw.startswith("41"):
                await ws.close()
                break
            elif raw.startswith("42"):
                ev = json.loads(raw[2:])
                if ev[0] == "request":
                    ctrl, _req_obj, rid, _ = ev[1]
                    payload_map = {
                        "GetMarketPriceWS": {"itemType": "1", "price": 300},
                        "GetEstPriceWS": {"itemType": "1", "price": 282, "coinClass": ""},
                        "FetchPlayersOnlineTableWS": {"url": "/players-online", "rows": [{"userId": 1, "username": "P1"}], "initData": {}},
                        "FetchQuestTableWS": {"url": "/quests", "rows": [], "initData": {"friendQuestData": {}}},
                        "FetchArenaTableWS": {"url": "/arenas", "rows": [{"id": 9}], "initData": {"userData": {}}},
                        "GetAllEventsWS": {"allEvents": [{"season": 24321, "stat": []}]},
                        "GetTalentPointsTableWS": {"expToTp": [[0, 0], [100000, 10]]},
                        "GetMercySystemWS": {"mercySystem": None},
                        "CheckSpecialOffersWS": None,
                    }
                    await ws.send_str("42" + json.dumps(["response", [rid, "ApiEvent", [payload_map.get(ctrl)]]]))
        return ws

    app.router.add_get("/authorize", authorize)
    app.router.add_get("/mine-websocket/", ws_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    return runner, site._server.sockets[0].getsockname()[1]


@pytest.mark.asyncio
async def test_v030_marketplace_tables_and_domain_expansions():
    runner, port = await _start_v030_server()
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            rate_limit_interval=0.005,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="v030001", auto_authorize=True),
        )
        async with MinesweeperClient(cfg) as client:
            mp = await client.marketplace.get_market_price("1")
            assert mp == MarketPrice(item_type="1", price=300)
            ep = await client.marketplace.get_estimated_price("1")
            assert ep == EstimatedPrice(item_type="1", price=282, coin_class="")
            with pytest.raises(ValidationError):
                await client.marketplace.get_market_price("  ")

            online_tbl = await client.leaderboards.fetch_players_online(limit=5, offset=0)
            assert isinstance(online_tbl, TablePage) and len(online_tbl.rows) == 1
            with pytest.raises(ValidationError):
                await client.leaderboards.fetch_players_online(limit=0)

            q_tbl = await client.quests.fetch_quest_table()
            assert isinstance(q_tbl, TablePage) and q_tbl.rows == []

            a_tbl = await client.arena.fetch_arena_table()
            assert isinstance(a_tbl, TablePage) and a_tbl.rows == [{"id": 9}]

            evs = await client.events_api.get_all_events()
            assert len(evs) == 1 and evs[0]["season"] == 24321

            tp = await client.equipment.get_talent_points_table()
            assert tp == {"expToTp": [[0, 0], [100000, 10]]}
            ms = await client.equipment.get_mercy_system()
            assert ms == {"mercySystem": None}

            offers = await client.shop.check_special_offers()
            assert offers is None
    finally:
        await runner.cleanup()
