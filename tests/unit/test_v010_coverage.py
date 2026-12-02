"""Mock-server and validation tests for v0.10.0 SCHEMA_KNOWN read-only domain APIs."""

from typing import Any

import pytest

from minesweeper_sdk import MinesweeperClient, RPCResponse, ValidationError


def _stub_rpc(client: MinesweeperClient, responses: dict[str, tuple[str, Any]]) -> list[tuple[str, Any]]:
    calls: list[tuple[str, Any]] = []

    async def fake_call_rpc(
        controller: str,
        params: Any = None,
        *,
        node: str | None = None,
        expect_response: bool = True,
        timeout: float | None = None,
    ) -> RPCResponse | None:
        calls.append((controller, params))
        ev_name, payload = responses[controller]
        return RPCResponse(controller=controller, req_id=1, event_name=ev_name, payload=payload)

    client.call_rpc = fake_call_rpc  # type: ignore[method-assign]
    return calls


@pytest.mark.asyncio
async def test_v010_schema_known_domain_apis_and_validation() -> None:
    client = MinesweeperClient()
    calls = _stub_rpc(
        client,
        {
            "GetArenaDetailDataWS": ("ApiEvent", {"arena": {"id": 12}}),
            "GetTradeDetailDataWS": ("ApiEvent", {"trade": {"id": 34}}),
            "GetExchangeDetailDataWS": ("ApiEvent", {"exchange": {"id": 56}}),
            "CheckChampRewardWS": ("SkipEvent", None),
            "GetConvertLogWS": ("ApiEvent", {"log": []}),
            "GetCustomTalentDetailDataWS": ("ApiEvent", {"talent": {"id": 3}}),
            "GetDuelInfoWS": ("ApiEvent", {"duel": {"id": 78}}),
            "GetLobbyDataWS": ("ApiEvent", {"lobby": {"code": "XYZ"}}),
            "GetPvpGameDataWS": ("ApiEvent", {"game": {"id": 90}}),
        },
    )

    assert await client.arena.get_arena_detail(12) == {"arena": {"id": 12}}
    assert await client.marketplace.get_trade_detail(34, visit=True) == {"trade": {"id": 34}}
    assert await client.marketplace.get_exchange_detail(56) == {"exchange": {"id": 56}}
    assert await client.championship.check_champ_reward() is None
    assert await client.events_api.get_convert_log() == {"log": []}
    assert await client.equipment.get_custom_talent_detail(3) == {"talent": {"id": 3}}
    assert await client.multiplayer.get_duel_info(78) == {"duel": {"id": 78}}
    assert await client.multiplayer.get_lobby_data(" XYZ ") == {"lobby": {"code": "XYZ"}}
    assert await client.multiplayer.get_pvp_game_data(90) == {"game": {"id": 90}}
    assert len(calls) == 9
    assert calls[1] == ("GetTradeDetailDataWS", {"tradeId": 34, "tradeDetailVisit": True})
    assert calls[7] == ("GetLobbyDataWS", {"code": "XYZ"})

    # Input validation
    with pytest.raises(ValidationError):
        await client.arena.get_arena_detail(0)
    with pytest.raises(ValidationError):
        await client.marketplace.get_trade_detail(-1)
    with pytest.raises(ValidationError):
        await client.marketplace.get_exchange_detail(False)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        await client.equipment.get_custom_talent_detail(0)
    with pytest.raises(ValidationError):
        await client.multiplayer.get_duel_info(0)
    with pytest.raises(ValidationError):
        await client.multiplayer.get_lobby_data("   ")
    with pytest.raises(ValidationError):
        await client.multiplayer.get_pvp_game_data(0)
    await client.close()


@pytest.mark.asyncio
async def test_count_endpoints_handle_null_count_gracefully() -> None:
    client = MinesweeperClient()
    _stub_rpc(
        client,
        {
            "CheckSuccessExchangesWS": ("ApiEvent", {"count": None}),
            "CheckSuccessTradesWS": ("ApiEvent", {"count": None}),
            "GetPlayersOnlineCountWS": ("ApiEvent", {"count": None}),
        },
    )
    assert await client.marketplace.check_success_exchanges() is None
    assert await client.marketplace.check_success_trades() is None
    assert await client.leaderboards.get_players_online_count() is None
    await client.close()
