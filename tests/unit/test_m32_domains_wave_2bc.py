"""Unit tests for M32 Wave 2B/2C read-only domain methods and bool exclusion fixes."""

from __future__ import annotations

from typing import Any

import pytest

from minesweeper_sdk import MinesweeperClient, RPCResponse, TablePage
from minesweeper_sdk.exceptions import ValidationError


def _stub(
    client: MinesweeperClient,
    responses: dict[str, tuple[str, Any] | None],
) -> list[tuple[str, Any, dict[str, Any]]]:
    calls: list[tuple[str, Any, dict[str, Any]]] = []

    async def fake_call_rpc(controller: str, params: Any = None, **kwargs: Any) -> RPCResponse | None:
        calls.append((controller, params, kwargs))
        if controller not in responses:
            raise AssertionError(f"unexpected controller {controller}: {params}")
        entry = responses[controller]
        if entry is None:
            return None
        ev, payload = entry
        return RPCResponse(controller=controller, req_id=1, event_name=ev, payload=payload)

    client.call_rpc = fake_call_rpc  # type: ignore[method-assign]
    return calls


def _table_payload(url: str) -> dict[str, Any]:
    return {
        "url": url,
        "rows": [{"id": 1}],
        "initData": {"ok": True},
        "count": 1,
        "position": 0,
    }


@pytest.mark.asyncio
async def test_equipment_wave_2bc_happy_and_none() -> None:
    client = MinesweeperClient()
    calls = _stub(
        client,
        {
            "GetBurnDataWS": ("ApiEvent", {"rates": {"common": 1}}),
            "GetInitiationDataWS": ("ApiEvent", {"available": True}),
        },
    )

    burn = await client.equipment.get_burn_data("helmet", timeout=5.0)
    init = await client.equipment.get_initiation_data(timeout=6.0)

    assert burn == {"rates": {"common": 1}}
    assert init == {"available": True}
    assert calls == [
        ("GetBurnDataWS", {"itemType": "helmet"}, {"timeout": 5.0}),
        ("GetInitiationDataWS", None, {"timeout": 6.0}),
    ]

    _stub(client, {"GetBurnDataWS": None, "GetInitiationDataWS": ("ApiEvent", ["not-a-dict"])})
    assert await client.equipment.get_burn_data("ring") is None
    assert await client.equipment.get_initiation_data() is None


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_item_type", ["", "   ", "\t\n"])
async def test_equipment_get_burn_data_validation(bad_item_type: str) -> None:
    client = MinesweeperClient()
    calls = _stub(client, {})
    with pytest.raises(ValidationError):
        await client.equipment.get_burn_data(bad_item_type)
    assert calls == []


@pytest.mark.asyncio
async def test_leaderboards_bool_exclusion_on_count_and_maintenance_time() -> None:
    client = MinesweeperClient()
    _stub(
        client,
        {
            "GetPlayersOnlineMapWS": ("ApiEvent", {"count": True, "countries": {"VN": 3}}),
            "CheckMaintenanceWS": ("ApiEvent", {"maintenanceTime": False}),
        },
    )

    online_map = await client.leaderboards.get_players_online_map()
    maint = await client.leaderboards.check_maintenance()

    assert online_map is not None
    assert online_map.count is None
    assert online_map.countries == {"VN": 3}
    assert maint is not None
    assert maint.maintenance_time is None

    _stub(
        client,
        {
            "GetPlayersOnlineMapWS": ("ApiEvent", {"count": 42.0, "countries": {}}),
            "CheckMaintenanceWS": ("ApiEvent", {"maintenanceTime": 1700000000}),
        },
    )
    online_map_ok = await client.leaderboards.get_players_online_map()
    maint_ok = await client.leaderboards.check_maintenance()
    assert online_map_ok is not None and online_map_ok.count == 42
    assert maint_ok is not None and maint_ok.maintenance_time == 1700000000


@pytest.mark.asyncio
async def test_leaderboards_wave_2bc_happy_and_none() -> None:
    client = MinesweeperClient()
    calls = _stub(
        client,
        {
            "FetchLevelStatTableWS": ("ApiEvent", _table_payload("/statistics")),
            "FetchChatMessageTableWS": ("ApiEvent", _table_payload("/chat")),
            "GetGameSeriesWS": ("ApiEvent", {"series": [1, 2, 3]}),
        },
    )

    level_page = await client.leaderboards.fetch_level_stat_table(
        params={"level": 1}, limit=20, offset=5, data_type=2, timeout=4.0
    )
    chat_page = await client.leaderboards.fetch_chat_message_table(
        params={"channelId": 7}, limit=15, offset=0, data_type=3, timeout=3.0
    )
    series = await client.leaderboards.get_game_series(123, "time", timeout=2.5)

    assert isinstance(level_page, TablePage)
    assert level_page.url == "/statistics"
    assert isinstance(chat_page, TablePage)
    assert chat_page.url == "/chat"
    assert series == {"series": [1, 2, 3]}
    assert calls == [
        (
            "FetchLevelStatTableWS",
            {"url": "/statistics", "dataType": 2, "params": {"level": 1}, "limit": 20, "offset": 5},
            {"timeout": 4.0},
        ),
        (
            "FetchChatMessageTableWS",
            {"url": "/chat", "dataType": 3, "params": {"channelId": 7}, "limit": 15, "offset": 0},
            {"timeout": 3.0},
        ),
        (
            "GetGameSeriesWS",
            {"gameId": 123, "category": "time"},
            {"timeout": 2.5},
        ),
    ]

    _stub(client, {"GetGameSeriesWS": None})
    assert await client.leaderboards.get_game_series(123, "eff") is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("game_id", "category"),
    [
        (0, "time"),
        (-1, "time"),
        (True, "time"),
        (10, ""),
        (10, "   "),
    ],
)
async def test_leaderboards_get_game_series_validation(game_id: Any, category: str) -> None:
    client = MinesweeperClient()
    calls = _stub(client, {})
    with pytest.raises(ValidationError):
        await client.leaderboards.get_game_series(game_id, category)
    assert calls == []


@pytest.mark.asyncio
async def test_championship_wave_2bc_happy_and_none() -> None:
    client = MinesweeperClient()
    calls = _stub(
        client,
        {
            "FetchChampBestResultTableWS": ("ApiEvent", _table_payload("/championship")),
            "GetChampLobbiesWS": ("ApiEvent", {"lobbies": [{"id": 1}]}),
            "GetHauntedBoardsWS": ("ApiEvent", {"boards": [{"id": 2}]}),
            "CheckChampRewardIssuedWS": ("ApiEvent", {"isIssued": 1}),
        },
    )

    page = await client.championship.fetch_champ_best_results(
        params={"champId": 9}, limit=12, offset=3, data_type=1, timeout=7.0
    )
    lobbies = await client.championship.get_champ_lobbies(9, timeout=5.0)
    haunted = await client.championship.get_haunted_boards(9, timeout=4.0)
    issued = await client.championship.check_champ_reward_issued(timeout=3.0)

    assert isinstance(page, TablePage)
    assert page.url == "/championship"
    assert lobbies == {"lobbies": [{"id": 1}]}
    assert haunted == {"boards": [{"id": 2}]}
    assert issued is True
    assert calls == [
        (
            "FetchChampBestResultTableWS",
            {"url": "/championship", "dataType": 1, "params": {"champId": 9}, "limit": 12, "offset": 3},
            {"timeout": 7.0},
        ),
        ("GetChampLobbiesWS", {"champId": 9}, {"timeout": 5.0}),
        ("GetHauntedBoardsWS", {"champId": 9}, {"timeout": 4.0}),
        ("CheckChampRewardIssuedWS", None, {"timeout": 3.0}),
    ]

    _stub(
        client,
        {
            "CheckChampRewardIssuedWS": ("ApiEvent", {"isIssued": False}),
            "GetChampLobbiesWS": None,
            "GetHauntedBoardsWS": ("ApiEvent", "invalid"),
        },
    )
    assert await client.championship.check_champ_reward_issued() is False
    assert await client.championship.get_champ_lobbies(9) is None
    assert await client.championship.get_haunted_boards(9) is None

    _stub(client, {"CheckChampRewardIssuedWS": ("ApiEvent", {"other": True})})
    assert await client.championship.check_champ_reward_issued() is None


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_id", [0, -5, True, False])
async def test_championship_validation(bad_id: Any) -> None:
    client = MinesweeperClient()
    calls = _stub(client, {})
    with pytest.raises(ValidationError):
        await client.championship.get_champ_lobbies(bad_id)
    with pytest.raises(ValidationError):
        await client.championship.get_haunted_boards(bad_id)
    assert calls == []


@pytest.mark.asyncio
async def test_quests_wave_2bc_happy_and_friend_id_minus_one() -> None:
    client = MinesweeperClient()
    calls = _stub(
        client,
        {
            "GetGlobalQuestPositionsWS": ("ApiEvent", {"positions": [1, 2]}),
            "GetSendFriendQuestDataWS": ("ApiEvent", {"quests": []}),
        },
    )

    pos = await client.quests.get_global_quest_positions(55, is_limit=True, timeout=4.5)
    friend_general = await client.quests.get_send_friend_quest_data(-1, timeout=3.5)
    friend_specific = await client.quests.get_send_friend_quest_data(42)

    assert pos == {"positions": [1, 2]}
    assert friend_general == {"quests": []}
    assert friend_specific == {"quests": []}
    assert calls == [
        ("GetGlobalQuestPositionsWS", {"globalQuestId": 55, "isLimit": True}, {"timeout": 4.5}),
        ("GetSendFriendQuestDataWS", {"friendId": -1}, {"timeout": 3.5}),
        ("GetSendFriendQuestDataWS", {"friendId": 42}, {"timeout": None}),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_id", [0, -1, True, False])
async def test_quests_global_positions_validation(bad_id: Any) -> None:
    client = MinesweeperClient()
    calls = _stub(client, {})
    with pytest.raises(ValidationError):
        await client.quests.get_global_quest_positions(bad_id)
    assert calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_friend_id", [0, -2, True, False, 1.5, "1"])
async def test_quests_send_friend_quest_validation(bad_friend_id: Any) -> None:
    client = MinesweeperClient()
    calls = _stub(client, {})
    with pytest.raises(ValidationError):
        await client.quests.get_send_friend_quest_data(bad_friend_id)
    assert calls == []


@pytest.mark.asyncio
async def test_events_get_wheel_data() -> None:
    client = MinesweeperClient()
    calls = _stub(client, {"GetWheelDataWS": ("ApiEvent", {"spins": 2})})

    data_default = await client.events_api.get_wheel_data()
    data_custom = await client.events_api.get_wheel_data(init_render=False, timeout=2.0)

    assert data_default == {"spins": 2}
    assert data_custom == {"spins": 2}
    assert calls == [
        ("GetWheelDataWS", {"initRender": True}, {"timeout": None}),
        ("GetWheelDataWS", {"initRender": False}, {"timeout": 2.0}),
    ]

    _stub(client, {"GetWheelDataWS": None})
    assert await client.events_api.get_wheel_data() is None


@pytest.mark.asyncio
async def test_gameplay_request_watchers_fire_and_forget() -> None:
    client = MinesweeperClient()
    calls = _stub(client, {"GetWatchersWS": None})

    result = await client.gameplay.request_watchers(999, node="main2", timeout=1.5)

    assert result is None
    assert calls == [
        ("GetWatchersWS", {"g": 999}, {"node": "main2", "expect_response": False, "timeout": 1.5}),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_game_id", [0, -3, True, False])
async def test_gameplay_request_watchers_validation(bad_game_id: Any) -> None:
    client = MinesweeperClient()
    calls = _stub(client, {})
    with pytest.raises(ValidationError):
        await client.gameplay.request_watchers(bad_game_id)
    assert calls == []


@pytest.mark.asyncio
async def test_chat_load_more_messages_fire_and_forget() -> None:
    client = MinesweeperClient()
    calls = _stub(client, {"LoadMoreWS": None})

    result = await client.chat.load_more_messages(12, 3456, timeout=2.0)

    assert result is None
    assert calls == [
        ("LoadMoreWS", {"channelId": 12, "fromMessageId": 3456}, {"expect_response": False, "timeout": 2.0}),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("channel_id", "from_message_id"),
    [
        (0, 10),
        (-1, 10),
        (True, 10),
        (1, 0),
        (1, -2),
        (1, False),
    ],
)
async def test_chat_load_more_messages_validation(channel_id: Any, from_message_id: Any) -> None:
    client = MinesweeperClient()
    calls = _stub(client, {})
    with pytest.raises(ValidationError):
        await client.chat.load_more_messages(channel_id, from_message_id)
    assert calls == []
