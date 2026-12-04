"""M12 profile API coverage tests.

Fixture provenance:
- GetUserDetailDataWS top-level/shape: protocol/controllers/GetUserDetailDataWS.json
  response_schema fields (runtime-response-verified) and discovery/ws_controller_callsites.json
  snippets showing popupRandId/user/userStat/seasonUserStat/tokensUsed/timeResults/effResults/
  noUserStatExp/arenaResults/allTalentPoints/customTalentData.
- GetUserInfoWS: protocol/controllers/GetUserInfoWS.json (runtime-response-verified user{id,username,country}).
- GetEquipmentDataWS: protocol/controllers/GetEquipmentDataWS.json (runtime-response-verified top-level
  userStat,availableEqItems,slots,refreshment,actualBoosts,bonuses,eliteAdded).
- GetUserItemsWS: discovery/ws_controller_callsites.json shows userId,userCoins,items,eq,tokensUsed,ct,customTalentData.
- GetTalentsDataWS: discovery/ws_controller_callsites.json shows observed keys (userExp,userItems,hpValue,userTalents,
  talentPoints,nextExp,resetPrice,isFreeResetAvailable,mercySystem) but protocol response schema has no field list;
  treated as observed/unverified structure with raw preservation.
- GetCustomTalentsDataWS/GetCustomTalentDetailDataWS: discovery callsites show observed keys; schema static-derived.

No live RPC, no credentials, no state-changing calls.
"""

from __future__ import annotations

import pytest

from minesweeper_sdk import (
    CustomTalentDetail,
    CustomTalentsSnapshot,
    EquipmentSnapshot,
    MinesweeperClient,
    RPCResponse,
    TalentsSnapshot,
    UserItemsInventory,
    UserProfileSummary,
)


def _stub(client: MinesweeperClient, responses: dict[str, tuple[str, object]]):
    async def fake_call_rpc(controller, params=None, **kwargs):
        if controller not in responses:
            raise AssertionError(f"unexpected controller {controller}")
        ev, payload = responses[controller]
        return RPCResponse(controller=controller, req_id=1, event_name=ev, payload=payload)

    client.call_rpc = fake_call_rpc  # type: ignore[method-assign]


@pytest.mark.asyncio
async def test_m12_player_profile_preserves_verified_and_unknown_fields() -> None:
    client = MinesweeperClient()
    payload = {
        "popupRandId": "abc123",
        "user": {
            "id": 5071,
            "username": "alex",
            "country": "UA",
            "info": "hi",
            "deletedBy": None,
            "eliteAt": "2025-01-01T00:00:00.000Z",
            "online": True,
            "fromMobile": False,
            "unknownUserField": "keep-me",
        },
        "userStat": {"score": 70},
        "seasonUserStat": {"season": 1},
        "tokensUsed": {"1": 2},
        "timeResults": [1],
        "effResults": [2],
        "noUserStatExp": False,
        "arenaResults": {"a": 1},
        "allTalentPoints": 5,
        "customTalentData": {"x": 1},
        "futureTopLevel": {"nested": True},
    }
    _stub(client, {"GetUserDetailDataWS": ("ApiEvent", payload)})

    profile = await client.get_player_profile(5071)
    assert profile is not None
    assert profile.id == 5071
    assert profile.popup_rand_id == "abc123"
    assert profile.user_stat == {"score": 70}
    assert profile.custom_talent_data == {"x": 1}
    # Unknown fields preserved, not dropped
    assert profile.extra["futureTopLevel"] == {"nested": True}
    assert profile.extra["user.unknownUserField"] == "keep-me"
    assert profile.raw_payload == payload
    d = profile.to_dict()
    assert d["id"] == 5071
    assert d["popup_rand_id"] == "abc123"
    assert d["raw_payload"]["user"]["id"] == 5071
    await client.close()


@pytest.mark.asyncio
async def test_m12_user_info_typed_summary_backward_compatible() -> None:
    client = MinesweeperClient()
    payload = {"user": {"id": 42, "username": "alice", "country": "VN", "extraPublic": 1}, "serverHint": "main2"}
    _stub(client, {"GetUserInfoWS": ("ApiEvent", payload)})

    info = await client.account.get_user_info(42)
    assert isinstance(info, UserProfileSummary)
    assert info.id == 42
    assert info.username == "alice"
    assert info["country"] == "VN"  # backward-compatible mapping access
    assert info.get("id") == 42
    assert info == {"id": 42, "username": "alice", "country": "VN"}  # old dict subset shape
    assert info.extra["extraPublic"] == 1
    assert info.extra["payload.serverHint"] == "main2"
    assert info.raw_payload == payload
    await client.close()


@pytest.mark.asyncio
async def test_m12_equipment_snapshot_preserves_top_level_and_unknown() -> None:
    client = MinesweeperClient()
    payload = {
        "userStat": {"score": 1},
        "availableEqItems": [{"itemId": 7, "qty": 2}],
        "slots": {"head": {"itemId": 9}},
        "refreshment": {"nextAt": None},
        "actualBoosts": [],
        "bonuses": {"xp": 1.1},
        "eliteAdded": True,
        "futureField": "preserve",
    }
    _stub(client, {"GetEquipmentDataWS": ("ApiEvent", payload)})

    eq = await client.equipment.get_equipment_data()
    assert isinstance(eq, EquipmentSnapshot)
    assert eq.available_eq_items == [{"itemId": 7, "qty": 2}]
    assert eq.slots == {"head": {"itemId": 9}}
    assert eq.extra["futureField"] == "preserve"
    assert eq.raw_payload == payload
    # backward-compatible dict-style access
    assert eq["availableEqItems"][0]["itemId"] == 7
    assert eq.get("unknown", "d") == "d"
    assert eq.to_dict() == payload
    await client.close()


@pytest.mark.asyncio
async def test_m12_user_items_inventory_preserves_raw_and_unknown() -> None:
    client = MinesweeperClient()
    payload = {
        "userId": 42,
        "userCoins": 120,
        "items": [{"id": 1, "count": 3}],
        "eq": [{"slot": 1, "itemId": 9}],
        "tokensUsed": 5,
        "ct": {"1": 2},
        "customTalentData": {"a": 1},
        "newServerField": [1, 2, 3],
    }
    _stub(client, {"GetUserItemsWS": ("ApiEvent", payload)})

    inv = await client.equipment.get_user_items(42)
    assert isinstance(inv, UserItemsInventory)
    assert inv.user_id == 42
    assert inv.items[0]["id"] == 1
    assert inv.extra["newServerField"] == [1, 2, 3]
    assert inv.raw_payload == payload
    # no fabricated item names: model exposes only observed IDs/raw structures
    assert "name" not in inv.items[0]
    assert inv.to_dict()["user_id"] == 42
    await client.close()


@pytest.mark.asyncio
async def test_m12_talents_and_custom_talents_snapshots_preserve_raw() -> None:
    client = MinesweeperClient()
    talents_payload = {
        "userExp": 100,
        "userItems": {"1": 2},
        "hpValue": 3,
        "userTalents": [{"id": 1}],
        "talentPoints": 4,
        "nextExp": 200,
        "resetPrice": 10,
        "isFreeResetAvailable": False,
        "mercySystem": [0, 1, 2],
        "unknown": "x",
    }
    custom_payload = {
        "userItems": {"1": 2},
        "userCt": [1],
        "customTalentData": {"ct": 1},
        "maxSlots": 3,
        "sales": [],
        "user": {"id": 42},
        "estPrice": 10,
        "extraObserved": True,
    }
    detail_payload = {
        "talent": {"id": 9, "type": 2},
        "logs": [],
        "userData": {"id": 42},
        "trade": None,
        "estPrice": 100,
        "inUse": False,
        "extraDetail": "ok",
    }
    _stub(
        client,
        {
            "GetTalentsDataWS": ("ApiEvent", talents_payload),
            "GetCustomTalentsDataWS": ("ApiEvent", custom_payload),
            "GetCustomTalentDetailDataWS": ("ApiEvent", detail_payload),
        },
    )

    talents = await client.equipment.get_talents_data()
    assert isinstance(talents, TalentsSnapshot)
    assert talents["userTalents"] == [{"id": 1}]
    assert talents.get("unknown") == "x"
    assert talents.raw_payload == talents_payload

    custom = await client.equipment.get_custom_talents_data(42)
    assert isinstance(custom, CustomTalentsSnapshot)
    assert custom.max_slots == 3
    assert custom.extra["extraObserved"] is True
    assert custom["customTalentData"] == {"ct": 1}
    assert custom.raw_payload == custom_payload

    detail = await client.equipment.get_custom_talent_detail(9)
    assert isinstance(detail, CustomTalentDetail)
    assert detail.talent["id"] == 9
    assert detail.extra["extraDetail"] == "ok"
    assert detail["inUse"] is False
    assert detail.raw_payload == detail_payload
    await client.close()
