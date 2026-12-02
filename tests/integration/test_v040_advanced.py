"""Mock-server tests for 0.4.0 Marketplace tables, Leaderboards tables, and Arena APIs."""

import json
from pathlib import Path

import pytest
from aiohttp import WSMsgType, web

from minesweeper_sdk import (
    AuthConfig,
    ClientConfig,
    MinesweeperClient,
    ReconnectConfig,
    TablePage,
    ValidationError,
)

ROOT = Path(__file__).resolve().parents[2]


async def _start_v040_server():
    app = web.Application()

    async def authorize(request: web.Request) -> web.Response:
        return web.json_response({
            "session": "s",
            "sessionId": 1,
            "ticket": "t",
            "ticketExpiresAt": 9999999999000,
            "userId": 88,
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
                    ctrl, req_obj, rid, _ = ev[1]
                    payload_map = {
                        "FetchTradeTableWS": {"url": "/marketplace", "rows": [{"itemType": "2", "prices": [{"itemPrice": 339, "amount": 4}]}], "initData": {}},
                        "FetchExchangeTableWS": {"url": "/exchanges", "rows": [], "initData": {}},
                        "GetItemsPriceWS": {"userId": 88, "price": 282, "isEssencePrice": False},
                        "CheckExchangesExistWS": {"exchangesExist": False},
                        "CheckSuccessExchangesWS": {"count": 0},
                        "CheckSuccessTradesWS": {"count": 2},
                        "FetchUserStatTableWS": {"url": "/best-players", "count": 12505808} if (req_obj or {}).get("dataType") == 1 else {"url": "/best-players", "rows": [{"userId": 8773586, "score": 1200}], "initData": {}},
                        "FetchBestResultTableWS": {"url": "/ranking", "rows": [{"gameId": 5798816056, "duration": 132}], "initData": {}},
                        "GetScoresTableWS": {"scores": {"expScore": {"1": 500}}},
                        "GetArenaDataWS": {"tickets": {}, "score": 0, "arenaDisabled": False},
                        "FetchArenaBestResultTableWS": {"url": "/best-players/arena", "rows": [{"arenaId": 6742753, "points": 80}], "initData": {}},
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
async def test_v040_marketplace_leaderboards_and_arena():
    runner, port = await _start_v040_server()
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            rate_limit_interval=0.005,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="v040001", auto_authorize=True),
        )
        async with MinesweeperClient(cfg) as client:
            trades = await client.marketplace.fetch_trades(limit=5)
            assert isinstance(trades, TablePage) and trades.rows[0]["itemType"] == "2"

            ex = await client.marketplace.fetch_exchanges()
            assert isinstance(ex, TablePage) and ex.rows == []
            assert await client.marketplace.get_items_price({"1": 1}) == {"userId": 88, "price": 282, "isEssencePrice": False}
            assert await client.marketplace.check_exchanges_exist() is False
            assert await client.marketplace.check_success_exchanges() == 0
            assert await client.marketplace.check_success_trades() == 2

            bp = await client.leaderboards.fetch_best_players(limit=5)
            assert isinstance(bp, TablePage) and bp.rows[0]["score"] == 1200
            bp_cnt = await client.leaderboards.fetch_best_players(data_type=1, limit=1)
            assert bp_cnt is not None and bp_cnt.count == 12505808

            br = await client.leaderboards.fetch_best_results()
            assert isinstance(br, TablePage) and br.rows[0]["duration"] == 132
            assert await client.leaderboards.get_scores_table() == {"scores": {"expScore": {"1": 500}}}

            ad = await client.arena.get_arena_data()
            assert ad is not None and ad["arenaDisabled"] is False
            ab = await client.arena.fetch_arena_best_results()
            assert isinstance(ab, TablePage) and ab.rows[0]["points"] == 80

            with pytest.raises(ValidationError):
                await client.marketplace.fetch_trades(data_type=9)
            with pytest.raises(ValidationError):
                await client.leaderboards.fetch_best_players(limit=0)
    finally:
        await runner.cleanup()
