"""Mock-server tests for all 13 ecosystem domain services on MinesweeperClient."""

import json
from pathlib import Path

import pytest
from aiohttp import WSMsgType, web

from minesweeper_sdk import (
    AuthConfig,
    ClientConfig,
    MinesweeperClient,
    ReconnectConfig,
    ValidationError,
)

ROOT = Path(__file__).resolve().parents[2]


async def _start_ecosystem_server():
    app = web.Application()

    async def authorize(request: web.Request) -> web.Response:
        return web.json_response({
            "session": "s",
            "sessionId": 1,
            "ticket": "t",
            "ticketExpiresAt": 9999999999000,
            "userId": 42,
            "isNewUser": True,
            "isPremium": False,
            "isPro": None,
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
                        "GetDifficultyWS": {"level": 4, "sizeX": 16, "sizeY": 16, "mines": 40, "isDuelNg": False, "avg3bv": 64.93, "min3bv": 30, "difficulty": 8, "winRate": 78.2, "ticketRate": 1},
                        "GetMinesLimitWS": {"width": 16, "height": 16, "mines": 40},
                        "GetPvpDataWS": {"activeDuelId": None, "activeLobbyCode": None, "activeServer": None, "mmr": 1200},
                        "GetActiveDuelWS": {"activeDuelId": None, "activeLobbyCode": None, "activeServer": None},
                        "GetRanksTableWS": {"ranksCount": {"count100": 100}},
                        "GetHofTableWS": {"hof": []},
                        "GetPlayersOnlineCountWS": {"count": 2000},
                        "GetQuestsWS": {"quests": []},
                        "CheckActiveArenaWS": {"activeArenaId": None, "activeArenaExpired": False},
                        "GetEquipmentDataWS": {"slots": [], "bonuses": {}},
                        "GetTalentsDataWS": {"talents": []},
                        "GetEventShopDataWS": {"resourceType": "545", "shopSlots": []},
                        "GetAllChampsWS": {"allChamps": [{"season": 24321, "stat": []}]},
                        "GetShopDataWS": {"slots": [], "epPurchaseLimit": 10},
                        "GetHelpPageWS": {"page": "gameplay", "html": "<h3>Rules</h3>"},
                        "GetGuidesWS": {"guides": []},
                        "GetContactsWS": None,
                        "SearchUserWS": {"result": [{"id": 5071, "username": "alex", "country": "UA"}], "userId": None, "isActive": False},
                    }
                    if ctrl == "GetContactsWS":
                        await ws.send_str("42" + json.dumps(["response", [None, "ContactsEvent", [[]]]]))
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
async def test_all_ecosystem_domain_services():
    runner, port = await _start_ecosystem_server()
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            rate_limit_interval=0.005,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="dom0001", auto_authorize=True),
        )
        async with MinesweeperClient(cfg) as client:
            diff = await client.gameplay.get_difficulty()
            assert diff is not None and diff.avg_3bv == pytest.approx(64.93)
            with pytest.raises(ValidationError):
                await client.gameplay.get_difficulty(size_x=0)
            lim = await client.gameplay.get_mines_limit()
            assert lim is not None and lim.width == 16

            pvp = await client.multiplayer.get_pvp_data()
            assert pvp is not None and pvp.mmr == 1200
            duel = await client.multiplayer.get_active_duel()
            assert duel is not None and duel.active_duel_id is None

            assert await client.leaderboards.get_ranks_table() == {"ranksCount": {"count100": 100}}
            assert await client.leaderboards.get_hof_table() == {"hof": []}
            assert await client.leaderboards.get_players_online_count() == 2000

            assert await client.quests.get_quests() == {"quests": []}
            arena = await client.arena.check_active_arena()
            assert arena is not None and arena.active_arena_expired is False

            assert await client.equipment.get_equipment_data() == {"slots": [], "bonuses": {}}
            assert await client.equipment.get_talents_data() == {"talents": []}
            assert await client.events_api.get_event_shop_data() == {"resourceType": "545", "shopSlots": []}

            champs = await client.championship.get_all_championships()
            assert len(champs) == 1 and champs[0]["season"] == 24321
            assert await client.shop.get_shop_data() == {"slots": [], "epPurchaseLimit": 10}

            hp = await client.help.get_help_page("gameplay", lang="en")
            assert hp is not None and "Rules" in hp.html
            assert await client.help.get_guides() == {"guides": []}
            with pytest.raises(ValidationError):
                await client.help.get_help_page("")

            assert await client.chat.get_contacts() is None

            ent = client.account.get_entitlements()
            assert ent.user_id == 42 and ent.main_node == "main3" and ent.is_premium is False

            found = await client.player.search("alex")
            assert len(found) == 1 and found[0].id == 5071
    finally:
        await runner.cleanup()
