"""Deterministic tests for PlayerStatistics, SeasonStatistics, compare_players, serialization, and get_player_profiles."""

import asyncio
import json
from pathlib import Path

import pytest
from aiohttp import WSMsgType, web

from minesweeper_sdk import (
    AuthConfig,
    ClientConfig,
    MinesweeperClient,
    PlayerProfile,
    RPCTimeoutError,
    ReconnectConfig,
    ValidationError,
    compare_players,
    parse_player_statistics,
    parse_season_statistics,
)

ROOT = Path(__file__).resolve().parents[2]


def _make_profile(
    uid: int,
    username: str | None = "Player",
    user_stat: dict | None = None,
    season_user_stat: dict | None = None,
    all_talent_points: int | None = None,
) -> PlayerProfile:
    return PlayerProfile(
        id=uid,
        username=username,
        country="VN",
        user_stat=user_stat,
        season_user_stat=season_user_stat,
        all_talent_points=all_talent_points,
    )


def test_parse_statistics_preserves_none_and_extra():
    assert parse_player_statistics(None) is None
    assert parse_season_statistics(None) is None

    st = parse_player_statistics({"score": 100, "expAll": None, "timeAll": 5000, "customX": 42})
    assert st is not None
    assert st.score == 100
    assert st.exp_all is None
    assert st.time_all_ms == 5000
    assert st.extra == {"customX": 42}


def test_compare_players_full_partial_zero_and_seasons():
    pa = _make_profile(
        1,
        "A",
        user_stat={"score": 150, "expAll": 200, "coins": 0, "games": 10, "winsAll": 5, "timeAll": 10000},
        season_user_stat={"season": 24260, "score": 50, "games": 4},
        all_talent_points=10,
    )
    pb = _make_profile(
        2,
        "B",
        user_stat={"score": 100, "expAll": 400, "coins": 0, "games": 0, "winsAll": 10, "timeAll": 20000},
        season_user_stat={"season": 24260, "score": 25, "games": 2},
        all_talent_points=5,
    )
    cmp_ab = compare_players(pa, pb)
    assert cmp_ab.all_time["score"].difference == 50
    assert cmp_ab.all_time["score"].percent_difference == pytest.approx(50.0)
    assert cmp_ab.all_time["exp_all"].difference == -200
    assert cmp_ab.all_time["exp_all"].percent_difference == pytest.approx(-50.0)
    # Zero denominator -> percent_difference is None
    assert cmp_ab.all_time["games"].difference == 10
    assert cmp_ab.all_time["games"].percent_difference is None
    assert cmp_ab.season["score"].difference == 25
    assert cmp_ab.season_mismatch is False

    # Identical profiles
    cmp_aa = compare_players(pa, pa)
    assert cmp_aa.all_time["score"].difference == 0
    assert cmp_aa.all_time["score"].percent_difference == 0.0

    # Different seasons -> season_mismatch=True and no cross-season diffs
    pc = _make_profile(3, "C", user_stat={"score": 100}, season_user_stat={"season": 24259, "score": 10})
    cmp_ac = compare_players(pa, pc)
    assert cmp_ac.season_mismatch is True
    assert cmp_ac.season == {}
    assert "all_time.exp_all" in cmp_ac.missing_fields

    # Serialization JSON round-trip preserves None and contains no secrets
    dumped = json.dumps(cmp_ab.to_dict())
    loaded = json.loads(dumped)
    assert loaded["all_time"]["games"]["percent_difference"] is None
    assert "ticket" not in dumped and "session" not in dumped


async def _start_batch_server():
    app = web.Application()
    state = {"calls": [], "active": 0, "max_active": 0}

    async def authorize(request: web.Request) -> web.Response:
        return web.json_response({
            "session": "s",
            "sessionId": 1,
            "ticket": "t",
            "ticketExpiresAt": 9999999999000,
            "userId": 10,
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
                    if ctrl == "GetUserDetailDataWS":
                        uid = req_obj["userId"]
                        state["calls"].append(uid)
                        state["active"] += 1
                        state["max_active"] = max(state["max_active"], state["active"])
                        await asyncio.sleep(0.02)
                        state["active"] -= 1
                        if uid == 999001:
                            continue  # timeout
                        if uid == 999999:
                            payload = {"user": None}
                        else:
                            payload = {"user": {"id": uid, "username": f"U{uid}", "country": "VN"}, "userStat": {"score": uid}}
                        await ws.send_str("42" + json.dumps(["response", [rid, "ApiEvent", [payload]]]))
        return ws

    app.router.add_get("/authorize", authorize)
    app.router.add_get("/mine-websocket/", ws_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    return runner, site._server.sockets[0].getsockname()[1], state


@pytest.mark.asyncio
async def test_batch_get_player_profiles_order_dedup_and_errors():
    runner, port, state = await _start_batch_server()
    try:
        cfg = ClientConfig(
            base_url=f"http://127.0.0.1:{port}",
            protocol_root=ROOT,
            rate_limit_interval=0.01,
            request_timeout=0.15,
            reconnect=ReconnectConfig(enabled=False),
            auth=AuthConfig(device_id="bat0001", auto_authorize=True),
        )
        async with MinesweeperClient(cfg) as client:
            assert await client.get_player_profiles([]) == []
            with pytest.raises(ValidationError):
                await client.get_player_profiles([0])
            with pytest.raises(ValidationError):
                await client.get_player_profiles([1], max_concurrency=0)

            # Preserves order, deduplicates 5071, isolates 999001 timeout & 999999 missing
            res = await client.get_player_profiles([5071, 999001, 336987, 5071, 999999], max_concurrency=2)
            assert len(res) == 5
            assert isinstance(res[0], PlayerProfile) and res[0].id == 5071
            assert res[1] is None  # timeout isolated
            assert isinstance(res[2], PlayerProfile) and res[2].id == 336987
            assert res[3] == res[0]
            assert res[4] is None
            assert state["calls"].count(5071) == 1
            assert state["max_active"] <= 2

            res_exc = await client.get_player_profiles([5071, 999001], return_exceptions=True)
            assert isinstance(res_exc[0], PlayerProfile)
            assert isinstance(res_exc[1], RPCTimeoutError)
    finally:
        await runner.cleanup()
