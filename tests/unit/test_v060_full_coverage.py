"""Unit tests for v0.6.0 domain APIs, typed models, auth guards, and event system."""

import asyncio
from typing import Any

import pytest

from minesweeper_sdk import (
    AuthorizationError,
    AuthorizedEvent,
    ChampArenaStatus,
    ContactsEvent,
    CustomTalentsSnapshot,
    EconomyOverview,
    EquipmentQualityInfo,
    MaintenanceStatus,
    MinesweeperClient,
    OnlinePlayersMap,
    PushEvent,
    RPCResponse,
    ServerStats,
    SessionRevokedEvent,
    UnknownPushEvent,
    UserItemsInventory,
    UserSessionRecord,
    WalletSummary,
)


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
async def test_v060_public_domain_apis_and_models() -> None:
    client = MinesweeperClient()
    calls = _stub_rpc(
        client,
        {
            "GetPlayersOnlineMapWS": ("ApiEvent", {"count": 2300, "countries": {"US": 200, "VN": 50}}),
            "GetServersStatsWS": ("ApiEvent", {"server": "main1", "stats": {"load": 0.25}}),
            "CheckMaintenanceWS": ("ApiEvent", {"maintenanceTime": None}),
            "GetStatAggregateWS": ("ApiEvent", {"aggregate": {"wins": 100}}),
            "GetRewardsTableWS": ("ApiEvent", {"rewards": [{"rank": 1, "coins": 500}]}),
            "CheckSeasonRewardWS": ("SkipEvent", None),
            "GetEconomyDataWS": (
                "ApiEvent",
                {
                    "itemValues": {"gem": 10},
                    "itemValuesYesterday": {"gem": 9},
                    "marketCap": 100000,
                    "marketCapYesterday": 99000,
                    "worthLastDay": 5000,
                },
            ),
            "GetEqQualityWS": ("ApiEvent", {"eqQuality": {"1": "Common"}}),
            "GetUserItemsWS": (
                "ApiEvent",
                {
                    "userId": 42,
                    "userCoins": 120,
                    "items": [{"id": 1}],
                    "eq": [],
                    "tokensUsed": 5,
                    "ct": {},
                    "customTalentData": {},
                },
            ),
            "GetCustomTalentsDataWS": ("ApiEvent", {"maxSlots": 3}),
            "GetChampArenaDataWS": (
                "ApiEvent",
                {"champType": 1, "level": 2, "isNoChamp": False, "activeArenaId": 99, "cooldown": 0},
            ),
            "GetUserInfoWS": ("ApiEvent", {"user": {"id": 42, "username": "alice"}}),
        },
    )

    online_map = await client.leaderboards.get_players_online_map()
    assert isinstance(online_map, OnlinePlayersMap)
    assert online_map.count == 2300
    assert online_map.countries["VN"] == 50

    srv = await client.leaderboards.get_servers_stats("main1")
    assert isinstance(srv, ServerStats)
    assert srv.server == "main1"

    maint = await client.leaderboards.check_maintenance()
    assert isinstance(maint, MaintenanceStatus)
    assert maint.maintenance_time is None

    agg = await client.leaderboards.get_stat_aggregate(42)
    assert agg == {"wins": 100}

    rewards = await client.leaderboards.get_rewards_table(season=0)
    assert rewards == [{"rank": 1, "coins": 500}]

    season_reward = await client.leaderboards.check_season_reward()
    assert season_reward is None

    econ = await client.marketplace.get_economy_data()
    assert isinstance(econ, EconomyOverview)
    assert econ.market_cap == 100000

    eq_q = await client.equipment.get_equipment_quality()
    assert isinstance(eq_q, EquipmentQualityInfo)
    assert eq_q.eq_quality == {"1": "Common"}

    inv = await client.equipment.get_user_items(42)
    assert isinstance(inv, UserItemsInventory)
    assert inv.user_id == 42
    assert inv.user_coins == 120

    ct = await client.equipment.get_custom_talents_data(42)
    assert ct == {"maxSlots": 3}
    assert ct == CustomTalentsSnapshot(max_slots=3, raw_payload={"maxSlots": 3})
    assert CustomTalentsSnapshot(raw_payload={}) == {}
    assert CustomTalentsSnapshot(raw_payload={}).to_dict() == {}

    champ_arena = await client.championship.get_champ_arena_data()
    assert isinstance(champ_arena, ChampArenaStatus)
    assert champ_arena.active_arena_id == 99

    user_info = await client.account.get_user_info(42)
    assert user_info == {"id": 42, "username": "alice"}
    assert len(calls) == 12
    await client.close()


@pytest.mark.asyncio
async def test_v060_authenticated_account_apis_and_guards() -> None:
    client = MinesweeperClient()
    _stub_rpc(
        client,
        {
            "GetSessionsWS": (
                "ApiEvent",
                {"sessions": [{"id": 101, "device": "Termux", "isCurrent": True, "os": "Android"}]},
            ),
            "GetWalletDataWS": (
                "ApiEvent",
                {"balance": 50.5, "operations": [{"id": 1, "amount": 10}], "activeWithdrawal": None},
            ),
        },
    )

    # Guest/unauthenticated must be rejected
    with pytest.raises(AuthorizationError, match="authenticated"):
        await client.account.get_sessions()
    with pytest.raises(AuthorizationError, match="authenticated"):
        await client.account.get_wallet_data()

    # Simulate authenticated session
    client.auth.state.apply_credentials({"session": "s", "ticket": "t", "sessionId": 101})
    client.auth.state.username = "auth_user"
    client.auth.state.user_id = 42

    sessions = await client.account.get_sessions()
    assert len(sessions) == 1
    assert isinstance(sessions[0], UserSessionRecord)
    assert sessions[0].session_id == 101
    assert sessions[0].is_current is True
    assert sessions[0].extra == {"os": "Android"}

    wallet = await client.account.get_wallet_data()
    assert isinstance(wallet, WalletSummary)
    assert wallet.balance == 50.5
    assert wallet.operations == [{"id": 1, "amount": 10}]
    await client.close()


@pytest.mark.asyncio
async def test_v060_typed_event_dispatcher_redaction_and_cancellation() -> None:
    client = MinesweeperClient()
    disp = client.events

    assert disp.validate_event("authorized", {"sessionId": 1}) is True
    assert disp.validate_event("NonExistentEventXYZ", {}) is False

    seen_typed: list[PushEvent] = []
    seen_all: list[PushEvent] = []
    seen_unknown: list[tuple[str, Any]] = []

    unsub_auth = disp.subscribe_typed("authorized", lambda ev: seen_typed.append(ev))
    unsub_all = disp.subscribe_all(lambda ev: seen_all.append(ev))
    unsub_unk = disp.subscribe_unknown(lambda name, payload: seen_unknown.append((name, payload)))

    await disp.dispatch(
        "authorized",
        {"sessionId": 55, "ticket": "SECRET_TICKET_VAL", "ticketExpiresAt": 999999},
    )
    assert len(seen_typed) == 1
    auth_ev = seen_typed[0]
    assert isinstance(auth_ev, AuthorizedEvent)
    assert auth_ev.session_id == 55
    assert "SECRET_TICKET_VAL" not in repr(auth_ev)

    await disp.dispatch("session_revoked", {"sessionId": 55, "reason": 2})
    assert isinstance(seen_all[1], SessionRevokedEvent)
    assert seen_all[1].reason == 2

    await disp.dispatch("ContactsEvent", [{"id": 7, "name": "bob"}])
    assert isinstance(seen_all[2], ContactsEvent)
    assert len(seen_all[2].contacts) == 1

    await disp.dispatch("BrandNewServerEvent", {"foo": "bar"})
    assert seen_unknown == [("BrandNewServerEvent", {"foo": "bar"})]
    assert isinstance(seen_all[3], UnknownPushEvent)
    assert seen_all[3].known is False

    # Unsubscribe stops future deliveries
    unsub_auth()
    unsub_all()
    unsub_unk()
    await disp.dispatch("authorized", {"sessionId": 56})
    assert len(seen_typed) == 1

    # Cancellation safety
    async def cancelling_handler(_ev: PushEvent) -> None:
        raise asyncio.CancelledError()

    disp.subscribe_typed("QuestCompletedEvent", cancelling_handler)
    with pytest.raises(asyncio.CancelledError):
        await disp.dispatch("QuestCompletedEvent", {"id": 1})
    await client.close()
