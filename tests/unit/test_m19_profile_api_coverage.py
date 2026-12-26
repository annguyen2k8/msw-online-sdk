"""M19 profile API coverage audit tests.

Evidence boundaries:
- Protocol metadata from local protocol/controllers/*.json (build 1064 evidence labels).
- Request/response field names only where protocol marks runtime-response-verified.
- Static-derived callsites/discovery used only as observed hints, not runtime proof.
- No network/login/RPC/session access.
"""

from __future__ import annotations

import pytest

from minesweeper_sdk import (
    CustomTalentDetail,
    CustomTalentsSnapshot,
    EquipmentQualityInfo,
    EquipmentSnapshot,
    MercySystemSnapshot,
    MinesweeperClient,
    PlayerProfile,
    RPCResponse,
    SkillPointsTable,
    TablePage,
    TalentPointsTableSnapshot,
    TalentsSnapshot,
    UserItemsInventory,
    UserProfileSummary,
)
from minesweeper_sdk.schemas.loader import SafetyClass, classify_controller_safety


def _stub(client: MinesweeperClient, responses: dict[str, tuple[str, object]]):
    calls: list[tuple[str, object]] = []

    async def fake_call_rpc(controller, params=None, **kwargs):
        calls.append((controller, params))
        if controller not in responses:
            raise AssertionError(f"unexpected controller {controller}: {params}")
        ev, payload = responses[controller]
        return RPCResponse(controller=controller, req_id=1, event_name=ev, payload=payload)

    client.call_rpc = fake_call_rpc  # type: ignore[method-assign]
    return calls


@pytest.mark.asyncio
async def test_m19_profile_endpoint_coverage_wrappers_and_raw_preservation() -> None:
    client = MinesweeperClient()
    user_detail_payload = {
        "popupRandId": "abc",
        "user": {"id": 7, "username": "u", "country": "VN", "info": "i", "deletedBy": None, "eliteAt": None, "online": True, "fromMobile": False, "newUserField": 1},
        "userStat": {"score": 1},
        "seasonUserStat": None,
        "tokensUsed": {"1": 2},
        "timeResults": [],
        "effResults": [],
        "noUserStatExp": False,
        "arenaResults": None,
        "allTalentPoints": 3,
        "customTalentData": {"x": 1},
        "futureTop": "keep",
    }
    user_items_payload = {"userId": 7, "userCoins": 9, "items": {"1": 2}, "eq": {"0": "352202662"}, "tokensUsed": {"51": 1}, "ct": {}, "customTalentData": {}, "unknown": True}
    eq_payload = {"userStat": {}, "availableEqItems": {"352202662": 1}, "slots": {"1": {"id": 1}}, "refreshment": None, "actualBoosts": {}, "bonuses": {}, "eliteAdded": False, "extraEq": 1}
    ct_payload = {"userItems": {}, "userCt": {}, "customTalentData": {"1": {"id": 1}}, "maxSlots": 2, "sales": [], "user": {"id": 7}, "estPrice": 0, "extra": "x"}
    ct_detail_payload = {"talent": {"id": 99}, "logs": [], "userData": {"id": 7}, "trade": None, "estPrice": 1, "inUse": True, "extra": "y"}
    eq_quality_payload = {"eqQuality": {"1": 100}, "extraQuality": 1}
    talents_payload = {"userExp": 1, "userTalents": {}, "unknownTalentsField": [1]}
    mercy_payload = {"mercySystem": {"step": 1}, "unknownMercy": 2}
    tp_payload = {"expToTp": [[0, 0], [1, 1]], "unknownTp": 3}
    sp_payload = {"type": "mastery", "result": {"1": 2}, "unknownSp": 4}
    calls = _stub(client, {
        "GetUserDetailDataWS": ("ApiEvent", user_detail_payload),
        "GetUserInfoWS": ("ApiEvent", {"user": {"id": 7, "username": "u", "country": "VN", "extraPublic": 1}, "serverHint": "m1"}),
        "GetUserItemsWS": ("ApiEvent", user_items_payload),
        "GetEquipmentDataWS": ("ApiEvent", eq_payload),
        "GetCustomTalentsDataWS": ("ApiEvent", ct_payload),
        "GetCustomTalentDetailDataWS": ("ApiEvent", ct_detail_payload),
        "GetEqQualityWS": ("ApiEvent", eq_quality_payload),
        "GetTalentsDataWS": ("ApiEvent", talents_payload),
        "GetMercySystemWS": ("ApiEvent", mercy_payload),
        "GetTalentPointsTableWS": ("ApiEvent", tp_payload),
        "GetSkillPointsTableWS": ("ApiEvent", sp_payload),
    })

    profile = await client.get_player_profile(7)
    assert isinstance(profile, PlayerProfile)
    assert profile.popup_rand_id == "abc"
    assert profile.extra["futureTop"] == "keep"
    assert profile.extra["user.newUserField"] == 1
    assert profile.raw_payload == user_detail_payload

    info = await client.account.get_user_info(7)
    assert isinstance(info, UserProfileSummary)
    assert info == {"id": 7, "username": "u", "country": "VN"}
    assert info["extraPublic"] == 1
    assert info.raw_payload["serverHint"] == "m1"

    inv = await client.equipment.get_user_items(7)
    assert isinstance(inv, UserItemsInventory)
    assert inv.items == {"1": 2}
    assert inv.extra["unknown"] is True
    assert inv.raw_payload == user_items_payload

    eq = await client.equipment.get_equipment_data()
    assert isinstance(eq, EquipmentSnapshot)
    assert eq["availableEqItems"] == {"352202662": 1}
    assert eq.extra["extraEq"] == 1
    assert eq.raw_payload == eq_payload

    ct = await client.equipment.get_custom_talents_data(7)
    assert isinstance(ct, CustomTalentsSnapshot)
    assert ct.max_slots == 2
    assert ct.extra["extra"] == "x"
    assert ct.raw_payload == ct_payload

    ctd = await client.equipment.get_custom_talent_detail(99)
    assert isinstance(ctd, CustomTalentDetail)
    assert ctd["talent"] == {"id": 99}
    assert ctd.extra["extra"] == "y"
    assert ctd.raw_payload == ct_detail_payload

    q = await client.equipment.get_equipment_quality()
    assert isinstance(q, EquipmentQualityInfo)
    assert q.eq_quality == {"1": 100}
    assert q.extra["extraQuality"] == 1
    assert q.raw_payload == eq_quality_payload

    talents = await client.equipment.get_talents_data()
    assert isinstance(talents, TalentsSnapshot)
    assert talents["unknownTalentsField"] == [1]
    assert talents.raw_payload == talents_payload

    mercy = await client.equipment.get_mercy_system()
    assert isinstance(mercy, MercySystemSnapshot)
    assert mercy["mercySystem"] == {"step": 1}
    assert mercy.extra["unknownMercy"] == 2
    assert mercy.raw_payload == mercy_payload

    tp = await client.equipment.get_talent_points_table()
    assert isinstance(tp, TalentPointsTableSnapshot)
    assert tp["expToTp"] == [[0, 0], [1, 1]]
    assert tp.extra["unknownTp"] == 3
    assert tp.raw_payload == tp_payload

    sp = await client.equipment.get_skill_points_table("mastery")
    assert isinstance(sp, SkillPointsTable)
    assert sp.skill_type == "mastery"
    assert sp.extra["unknownSp"] == 4
    assert sp.raw_payload == sp_payload

    assert [c[0] for c in calls] == [
        "GetUserDetailDataWS",
        "GetUserInfoWS",
        "GetUserItemsWS",
        "GetEquipmentDataWS",
        "GetCustomTalentsDataWS",
        "GetCustomTalentDetailDataWS",
        "GetEqQualityWS",
        "GetTalentsDataWS",
        "GetMercySystemWS",
        "GetTalentPointsTableWS",
        "GetSkillPointsTableWS",
    ]
    await client.close()


@pytest.mark.asyncio
async def test_m19_profile_related_table_wrappers_preserve_table_page() -> None:
    client = MinesweeperClient()
    calls = _stub(client, {
        "FetchUserWorthTableWS": ("ApiEvent", {"url": "/worth", "rows": [{"id": 1}], "initData": {"x": 1}, "count": 1, "position": 2}),
        "FetchUserResultMyTableWS": ("ApiEvent", {"url": "/my-results", "rows": [], "initData": {}, "count": 0, "position": 0}),
        "FetchUserResultNewsTableWS": ("ApiEvent", {"url": "/news", "rows": [{"n": 1}], "initData": {}, "count": 1, "position": 0}),
    })

    worth = await client.leaderboards.fetch_user_worth_table(params={"country": "VN"}, limit=5, offset=10)
    assert isinstance(worth, TablePage)
    assert worth.rows == [{"id": 1}]
    assert worth.count == 1
    assert worth.position == 2

    mine = await client.leaderboards.fetch_user_result_my_table()
    assert isinstance(mine, TablePage)
    assert mine.rows == []

    news = await client.leaderboards.fetch_user_result_news_table()
    assert isinstance(news, TablePage)
    assert news.rows == [{"n": 1}]

    assert calls[0][1]["controller"] if False else calls[0][0] == "FetchUserWorthTableWS"
    assert calls[0][1]["params"] == {"country": "VN"}
    assert calls[0][1]["limit"] == 5
    assert calls[0][1]["offset"] == 10
    await client.close()


def test_m19_target_endpoint_safety_classifications() -> None:
    # Safety gate must remain explicit; sensitive social/session-mutation endpoints are not exposed as safe reads.
    cases = {
        "GetUserDetailDataWS": SafetyClass.PUBLIC_READ_ONLY,
        "GetUserInfoWS": SafetyClass.PUBLIC_READ_ONLY,
        "GetUserItemsWS": SafetyClass.PUBLIC_READ_ONLY,
        "GetEquipmentDataWS": SafetyClass.SESSION_SCOPED,
        "GetCustomTalentsDataWS": SafetyClass.PUBLIC_READ_ONLY,
        "GetCustomTalentDetailDataWS": SafetyClass.PUBLIC_READ_ONLY,
        "GetEqQualityWS": SafetyClass.PUBLIC_READ_ONLY,
        "GetTalentsDataWS": SafetyClass.SESSION_SCOPED,
        "GetMercySystemWS": SafetyClass.PUBLIC_READ_ONLY,
        "GetTalentPointsTableWS": SafetyClass.PUBLIC_READ_ONLY,
        "GetSkillPointsTableWS": SafetyClass.PUBLIC_READ_ONLY,
        "GetSessionsWS": SafetyClass.PUBLIC_READ_ONLY,
        "GetWalletDataWS": SafetyClass.PUBLIC_READ_ONLY,
        "GetSocialAccountsWS": SafetyClass.SENSITIVE,
        "UpdateProfileWS": SafetyClass.SENSITIVE,  # sensitive by name heuristic (profile mutation)
        "TerminateSessionWS": SafetyClass.SENSITIVE,
    }
    from pathlib import Path

    from minesweeper_sdk.schemas.loader import SchemaLoader
    loader = SchemaLoader(Path(__file__).resolve().parents[2])
    ctrls = loader.load_controllers()
    for name, expected in cases.items():
        meta = ctrls[name]
        got = classify_controller_safety({
            "controller": name,
            "category": meta.category,
            "flags": {
                "sensitiveRequest": meta.sensitive_request,
                "closesSession": meta.closes_session,
            },
            "communication_class": meta.communication_class,
            "request_schema": {"kind": meta.request_kind},
        })
        assert got == expected, (name, got, expected)


def test_m19_exports_present() -> None:
    import minesweeper_sdk as sdk
    for name in [
        "MercySystemSnapshot", "TalentPointsTableSnapshot", "EquipmentSnapshot", "TalentsSnapshot",
        "CustomTalentsSnapshot", "CustomTalentDetail", "UserItemsInventory", "UserProfileSummary",
        "EquipmentQualityInfo", "SkillPointsTable",
    ]:
        assert hasattr(sdk, name)
