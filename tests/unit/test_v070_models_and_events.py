"""Contract tests for v0.7.0 typed models, event lifecycle, exports, and backward compatibility."""

from typing import Any

import pytest

import minesweeper_sdk
from minesweeper_sdk import (
    EVENT_DOMAIN_MAP,
    ChampArenaStatus,
    EconomyOverview,
    EquipmentQualityInfo,
    MaintenanceStatus,
    MinesweeperClient,
    OnlinePlayersMap,
    PushEvent,
    RPCResponse,
    ServerStats,
    SessionInfo,
    SkillPointsTable,
    UnknownPushEvent,
    UserItemsInventory,
    UserSessionRecord,
    ValidationError,
    WalletSummary,
)


def test_v070_public_exports_and_backward_compatibility() -> None:
    expected_min_exports = {
        "MinesweeperClient",
        "ClientConfig",
        "AuthConfig",
        "SessionInfo",
        "TwoFactorChallenge",
        "TwoFactorRequiredError",
        "StoredSession",
        "save_session_file",
        "load_session_file",
        "PushEvent",
        "AuthorizedEvent",
        "SessionRevokedEvent",
        "ContactsEvent",
        "UnknownPushEvent",
        "EVENT_DOMAIN_MAP",
        "SkillPointsTable",
        "OnlinePlayersMap",
        "ServerStats",
        "MaintenanceStatus",
        "EconomyOverview",
        "EquipmentQualityInfo",
        "UserItemsInventory",
        "ChampArenaStatus",
        "UserSessionRecord",
        "WalletSummary",
    }
    exported = set(minesweeper_sdk.__all__)
    assert expected_min_exports.issubset(exported)
    for sym in exported:
        assert hasattr(minesweeper_sdk, sym)

    # Backward-compatible SessionInfo positional/keyword defaults
    info = SessionInfo(
        active=True,
        authenticated=False,
        guest=True,
        user_id=1,
        username=None,
        device_id="abc1234",
        ticket_expires_at_ms=None,
        expired=False,
        revoked=False,
        is_premium=None,
        is_pro=None,
        main_node="main2",
        hint_node="hint2",
    )
    assert info.session_id is None


def test_v070_model_contracts_to_dict_and_extra() -> None:
    sp = SkillPointsTable(skill_type="mastery", result=[{"lvl": 1}], extra={"season": 5})
    assert sp.to_dict()["extra"] == {"season": 5}

    om = OnlinePlayersMap(count=100, countries={"VN": 10})
    assert om.to_dict() == {"count": 100, "countries": {"VN": 10}}

    ss = ServerStats(server="main1", stats={"cpu": 10})
    assert ss.to_dict() == {"server": "main1", "stats": {"cpu": 10}}

    ms = MaintenanceStatus(maintenance_time=None)
    assert ms.to_dict() == {"maintenance_time": None}

    ec = EconomyOverview(
        item_values={"1": 2},
        item_values_yesterday={"1": 2},
        market_cap=10,
        market_cap_yesterday=9,
        worth_last_day=1,
    )
    assert ec.to_dict()["market_cap"] == 10

    eq = EquipmentQualityInfo(eq_quality={"1": "Common"})
    assert eq.to_dict() == {"eq_quality": {"1": "Common"}}

    inv = UserItemsInventory(
        user_id=1, user_coins=0, items=[], eq=[], tokens_used=0, ct={}, custom_talent_data={}
    )
    assert inv.to_dict()["user_id"] == 1

    ca = ChampArenaStatus(champ_type=1, level=2, is_no_champ=False, active_arena_id=None, cooldown=0)
    assert ca.to_dict()["is_no_champ"] is False

    sr = UserSessionRecord(session_id=9, device="Termux", extra={"v": 1})
    assert sr.to_dict()["extra"] == {"v": 1}

    ws = WalletSummary(balance=10, operations=[], active_withdrawal=None)
    assert ws.to_dict()["balance"] == 10


@pytest.mark.asyncio
async def test_v070_skill_points_table_live_schema_and_validation() -> None:
    client = MinesweeperClient()

    async def fake_call_rpc(controller: str, params: Any = None, **kwargs: Any) -> RPCResponse:
        assert controller == "GetSkillPointsTableWS"
        assert params == {"type": "mastery"}
        return RPCResponse(
            controller=controller,
            req_id=1,
            event_name="ApiEvent",
            payload={"type": "mastery", "result": [{"level": 1, "sp": 1}], "extraField": True},
        )

    client.call_rpc = fake_call_rpc  # type: ignore[method-assign]
    sp = await client.equipment.get_skill_points_table("mastery")
    assert sp is not None
    assert sp.skill_type == "mastery"
    assert sp.result == [{"level": 1, "sp": 1}]
    assert sp.extra == {"extraField": True}

    with pytest.raises(ValidationError):
        await client.equipment.get_skill_points_table("   ")
    await client.close()


@pytest.mark.asyncio
async def test_v070_event_lifecycle_multi_subscriber_dedup_and_leak_cleanup() -> None:
    client = MinesweeperClient()
    disp = client.events

    a_calls: list[PushEvent] = []
    b_calls: list[PushEvent] = []
    unsub_a = disp.subscribe_typed("QuestCompletedEvent", a_calls.append)
    unsub_b = disp.subscribe_typed("QuestCompletedEvent", b_calls.append)
    assert disp.subscriber_count == 2

    await disp.dispatch("QuestCompletedEvent", {"questId": 7})
    assert len(a_calls) == 1 and len(b_calls) == 1
    assert a_calls[0].domain == EVENT_DOMAIN_MAP["QuestCompletedEvent"] == "quests"

    unsub_a()
    assert disp.subscriber_count == 1
    unsub_b()
    assert disp.subscriber_count == 0
    assert disp._typed_handlers == {}

    # Consecutive duplicate suppression when enabled
    from minesweeper_sdk.events import EventDispatcher

    dedup_disp = EventDispatcher(client.events_registry, deduplicate_consecutive=True)
    seen: list[PushEvent] = []
    dedup_disp.subscribe_all(seen.append)
    await dedup_disp.dispatch("UnknownCustomEvent", {"x": 1})
    await dedup_disp.dispatch("UnknownCustomEvent", {"x": 1})
    await dedup_disp.dispatch("UnknownCustomEvent", {"x": 2})
    assert len(seen) == 2
    assert isinstance(seen[0], UnknownPushEvent)
    await client.close()
