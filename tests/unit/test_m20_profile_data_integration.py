"""M20 profile data integration tests.

Covers pure-data integration/provenance/conflict handling only.
No network, no RPC, no auth/session access, no synthetic runtime verification claims.
"""

from __future__ import annotations

from minesweeper_sdk import (
    CustomTalentDetail,
    CustomTalentsSnapshot,
    EquipmentQualityInfo,
    EquipmentSnapshot,
    IntegratedProfile,
    InventoryMetadataResolution,
    MercySystemSnapshot,
    MetadataResolutionStatus,
    PlayerProfile,
    ProfileValueState,
    SkillPointsTable,
    TablePage,
    TalentPointsTableSnapshot,
    TalentsSnapshot,
    UserItemsInventory,
    UserProfileSummary,
    integrate_profile_data,
)


def _detail(**kw):
    base = dict(
        id=7,
        username="alice",
        country="VN",
        info="hello",
        online=True,
        from_mobile=False,
        elite_at=None,
        deleted_by=None,
        user_stat={"score": 1},
        season_user_stat={"season": 2},
        all_talent_points=3,
        tokens_used={"1": 2},
        time_results=[1],
        eff_results=[2],
        arena_results=None,
        no_user_stat_exp=False,
        custom_talent_data={"a": 1},
        popup_rand_id="abc",
        extra={"future": "x"},
        raw_payload={"user": {"id": 7, "username": "alice", "country": "VN"}},
    )
    base.update(kw)
    return PlayerProfile(**base)


def _info(**kw):
    base = dict(id=7, username="alice", country="VN", extra={}, raw_payload={"user": {"id": 7}})
    base.update(kw)
    return UserProfileSummary(**base)


def _items(**kw):
    base = dict(
        user_id=7,
        user_coins=100,
        items={"1": 2, "999999": 1},
        eq={"0": "352202662"},
        tokens_used={"51": 1},
        ct={},
        custom_talent_data={},
        extra={},
        raw_payload={"items": {"1": 2}},
    )
    base.update(kw)
    return UserItemsInventory(**base)


def _equipment(**kw):
    base = dict(
        user_stat={"score": 1},
        available_eq_items={"352202662": 1},
        slots={"0": {"itemType": "352202662"}, "1": None},
        refreshment={"canRefresh": True},
        actual_boosts={"352202662": 123456},
        bonuses={"xp": 1},
        elite_added=False,
        extra={},
        raw_payload={"slots": {"0": {"itemType": "352202662"}}},
    )
    base.update(kw)
    return EquipmentSnapshot(**base)


def test_integrate_partial_profile_preserves_sources_and_missing() -> None:
    detail = _detail()
    integrated = integrate_profile_data(detail=detail, resolve_metadata=False)

    assert isinstance(integrated, IntegratedProfile)
    assert integrated.source_detail is detail
    assert integrated.source_info is None
    assert [s.endpoint for s in integrated.sources] == ["GetUserDetailDataWS"]

    assert integrated.fields["user_id"].state == ProfileValueState.PRESENT
    assert integrated.fields["user_id"].value == 7
    assert integrated.fields["user_id"].candidates[0]["source"]["endpoint"] == "GetUserDetailDataWS"

    # missing because not provided
    assert "items.items" not in integrated.fields
    assert "equipment.slots" not in integrated.fields
    # no mutation
    assert detail.username == "alice"


def test_conflicting_values_are_preserved_not_resolved() -> None:
    detail = _detail(username="alice", country="VN")
    info = _info(username="bob", country=None)
    integrated = integrate_profile_data(detail=detail, info=info, resolve_metadata=False)

    username = integrated.fields["username"]
    assert username.state == ProfileValueState.CONFLICT
    assert username.value is None
    assert len(username.candidates) == 2
    assert {c["value"] for c in username.candidates} == {"alice", "bob"}
    assert integrated.conflicts
    assert any(c.field == "username" for c in integrated.conflicts)

    country = integrated.fields["country"]
    # value vs null => conflict (explicit)
    assert country.state == ProfileValueState.CONFLICT
    assert country.value is None
    assert {c["state"] for c in country.candidates} == {"present", "null"}


def test_equal_values_merge_with_provenance() -> None:
    integrated = integrate_profile_data(detail=_detail(id=7), info=_info(id=7), resolve_metadata=False)
    user_id = integrated.fields["user_id"]
    assert user_id.state == ProfileValueState.PRESENT
    assert user_id.value == 7
    assert len(user_id.candidates) == 2
    assert user_id.chosen_from is not None
    assert user_id.chosen_from.source.endpoint == "GetUserDetailDataWS"


def test_null_and_missing_are_distinct() -> None:
    detail = _detail(elite_at=None)
    integrated = integrate_profile_data(detail=detail, resolve_metadata=False)

    elite = integrated.fields["elite_at"]
    assert elite.state == ProfileValueState.NULL
    assert elite.candidates[0]["state"] == "null"
    assert elite.candidates[0]["present"] is True

    # field not present in provided snapshots => not included; missing represented via candidate on explicit check path
    # use direct field where source exists but path missing by integrating info without username? no, username exists.
    info = UserProfileSummary(id=7, username=None, country=None, extra={}, raw_payload={})
    merged = integrate_profile_data(info=info, resolve_metadata=False)
    # username is present but null
    assert merged.fields["username"].state == ProfileValueState.NULL
    # info has no elite_at attribute; so no elite_at field produced
    assert "elite_at" not in merged.fields


def test_unknown_opaque_structures_preserved_with_provenance() -> None:
    detail = _detail()
    items = _items()
    equipment = _equipment()
    integrated = integrate_profile_data(detail=detail, items=items, equipment=equipment, resolve_metadata=False)

    stat = integrated.fields["detail.user_stat"]
    assert stat.state == ProfileValueState.UNKNOWN
    assert stat.candidates[0]["value"] == {"score": 1}
    assert stat.candidates[0]["source"]["endpoint"] == "GetUserDetailDataWS"
    assert any(u["field"] == "detail.user_stat" for u in integrated.unknowns)

    # original raw payloads preserved untouched
    assert integrated.source_detail.raw_payload == {"user": {"id": 7, "username": "alice", "country": "VN"}}
    assert integrated.source_items.raw_payload == {"items": {"1": 2}}
    assert integrated.source_equipment.raw_payload == {"slots": {"0": {"itemType": "352202662"}}}


def test_inventory_and_equipment_metadata_resolution_is_additive() -> None:
    detail = _detail()
    items = _items(items={"1": 2, "999999": 1}, tokens_used={"51": 1})
    equipment = _equipment(
        slots={"0": {"itemType": "352202662"}},
        available_eq_items={"352202662": 1},
        actual_boosts={"352202662": 123456},
    )
    integrated = integrate_profile_data(detail=detail, items=items, equipment=equipment, resolve_metadata=True)

    # raw IDs preserved
    assert any(i.raw_id == "1" and i.count == 2 for i in integrated.inventory_items)
    unresolved_ids = {u["raw_id"] for u in integrated.unresolved}
    assert "999999" in unresolved_ids

    # equipment slot gets raw item and metadata attempt
    slot0 = next(s for s in integrated.equipment_slots if s.slot_key == "0" and s.source.endpoint == "GetEquipmentDataWS")
    assert slot0.raw_item == "352202662"
    assert slot0.metadata is not None
    assert isinstance(slot0.metadata, InventoryMetadataResolution)
    # metadata may resolve depending on catalog/codec; must not invent unrelated name
    if slot0.metadata.display_name is not None:
        assert slot0.metadata.resolution_status == MetadataResolutionStatus.RESOLVED
        assert slot0.metadata.evidence_level == "observed"

    # token id preserved (category not forced)
    token_entries = [i for i in integrated.inventory_items if i.path.startswith("items.tokens_used")]
    assert token_entries
    assert token_entries[0].raw_id == "51"

    # source raw structures unchanged
    assert items.items == {"1": 2, "999999": 1}
    assert equipment.slots["0"]["itemType"] == "352202662"


def test_build_locale_mismatch_blocks_resolution_without_guessing() -> None:
    items = _items(items={"1": 2})
    integrated = integrate_profile_data(items=items, resolve_metadata=True, build="9999", locale="fr")

    # items were still collected
    assert integrated.inventory_items
    meta = integrated.inventory_items[0].metadata
    assert meta is not None
    assert meta.resolution_status in {MetadataResolutionStatus.UNSUPPORTED_BUILD, MetadataResolutionStatus.LOCALE_UNAVAILABLE}
    assert meta.display_name is None
    assert integrated.unresolved


def test_static_metadata_not_promoted_to_runtime_fact() -> None:
    equipment = _equipment(slots={"0": {"itemType": "352202662"}})
    integrated = integrate_profile_data(equipment=equipment, resolve_metadata=True, source_build="1064", source_locale="en")
    slot0 = integrated.equipment_slots[0]
    assert slot0.metadata is not None
    # evidence is static-observed / observed, never runtime_verified
    assert slot0.metadata.evidence_level in {"observed", "unknown", "static_observed"}
    assert "runtime" not in slot0.metadata.evidence_level.lower() or slot0.metadata.evidence_level == "observed"


def test_conflict_with_different_source_timestamps_preserved() -> None:
    # timestamps are caller-provided provenance labels; they must be preserved, not compared as canonical.
    detail = _detail(username="alice")
    info = _info(username="bob")
    a = integrate_profile_data(detail=detail, source_captured_at="2026-01-01T00:00:00Z", resolve_metadata=False)
    b = integrate_profile_data(info=info, source_captured_at="2026-01-02T00:00:00Z", resolve_metadata=False)
    # combine by passing both snapshots; provenance labels come from call-level, so use separate calls to show timestamps preserved
    assert a.sources[0].captured_at == "2026-01-01T00:00:00Z"
    assert b.sources[0].captured_at == "2026-01-02T00:00:00Z"
    # merged call keeps both candidates
    merged = integrate_profile_data(detail=detail, info=info, resolve_metadata=False)
    username = merged.fields["username"]
    assert username.state == ProfileValueState.CONFLICT
    assert [c["value"] for c in username.candidates] == ["alice", "bob"]


def test_deterministic_output() -> None:
    detail = _detail()
    info = _info()
    items = _items()
    eq = _equipment()
    a = integrate_profile_data(detail=detail, info=info, items=items, equipment=eq, resolve_metadata=True, source_build="1064", source_locale="en")
    b = integrate_profile_data(detail=detail, info=info, items=items, equipment=eq, resolve_metadata=True, source_build="1064", source_locale="en")
    assert a.to_dict() == b.to_dict()


def test_no_mutation_of_source_objects() -> None:
    detail = _detail()
    info = _info()
    items = _items()
    equipment = _equipment()
    before_detail = detail.to_dict()
    before_info = info.to_dict()
    before_items = items.to_dict()
    before_eq = equipment.to_dict()

    integrate_profile_data(detail=detail, info=info, items=items, equipment=equipment, resolve_metadata=True)

    assert detail.to_dict() == before_detail
    assert info.to_dict() == before_info
    assert items.to_dict() == before_items
    assert equipment.to_dict() == before_eq


def test_includes_other_profile_sources_without_network() -> None:
    integrated = integrate_profile_data(
        talents=TalentsSnapshot(data={"x": 1}, raw_payload={"x": 1}),
        custom_talents=CustomTalentsSnapshot(max_slots=5, est_price=10, raw_payload={"maxSlots": 5}),
        custom_talent_detail=CustomTalentDetail(in_use=True, raw_payload={"inUse": True}),
        mercy=MercySystemSnapshot(mercy_system={"v": 1}, raw_payload={"mercySystem": {"v": 1}}),
        talent_points=TalentPointsTableSnapshot(exp_to_tp=[1, 2], raw_payload={"expToTp": [1, 2]}),
        skill_points=SkillPointsTable(skill_type="mastery", result={"a": 1}, extra={}, raw_payload={"type": "mastery"}),
        equipment_quality=EquipmentQualityInfo(eq_quality={"1": 2}, extra={}, raw_payload={"eqQuality": {"1": 2}}),
        user_worth=TablePage(url="/w", rows=[{"id": 1}], init_data={}, count=1, position=0),
        user_result_my=TablePage(url="/m", rows=[], init_data={}, count=0, position=0),
        user_result_news=TablePage(url="/n", rows=[], init_data={}, count=0, position=0),
        resolve_metadata=False,
    )
    endpoints = {s.endpoint for s in integrated.sources}
    assert "GetTalentsDataWS" in endpoints
    assert "GetCustomTalentsDataWS" in endpoints
    assert "GetCustomTalentDetailDataWS" in endpoints
    assert "GetMercySystemWS" in endpoints
    assert "GetTalentPointsTableWS" in endpoints
    assert "GetSkillPointsTableWS" in endpoints
    assert "GetEqQualityWS" in endpoints
    assert "FetchUserWorthTableWS" in endpoints
    assert "FetchUserResultMyTableWS" in endpoints
    assert "FetchUserResultNewsTableWS" in endpoints
    assert integrated.fields["custom_talents.max_slots"].value == 5
    assert integrated.fields["talent_points.exp_to_tp"].candidates[0]["value"] == [1, 2]
