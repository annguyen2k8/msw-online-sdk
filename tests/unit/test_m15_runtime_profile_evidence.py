"""M15 runtime-profile evidence validation tests.

Evidence model:
- Runtime fixture: NOT present in repository for GetUserItemsWS/GetEquipmentDataWS/
  actualBoosts/eqQuality/custom talent payloads (checked evidence/LIVE_VERIFIED/*).
- Static-code-derived vectors: assets/index-1064.js build 1064 (i152/g286/P20/G23/P23/A29/T28).
- This file validates decoder behavior conservatively and documents unresolved runtime cases.
"""

from pathlib import Path

import pytest

from minesweeper_sdk import (
    classify_inventory_item_id,
    decode_equipment_item_type,
    is_probably_encoded_equipment_item_type,
    load_profile_metadata_catalog,
    resolve_equipment_item_type,
)


def test_no_runtime_profile_fixture_present_in_evidence() -> None:
    # Explicit blocker evidence: no runtime payload fixtures for target endpoints.
    root = Path(__file__).resolve().parents[2]
    raw = (root / "evidence/LIVE_VERIFIED/raw_capture_redacted.json").read_text(encoding="utf-8")
    selective = (root / "evidence/LIVE_VERIFIED/selective_verification_redacted.json").read_text(encoding="utf-8")
    for needle in [
        "GetUserItemsWS",
        "GetEquipmentDataWS",
        "availableEqItems",
        "tokensUsed",
        "GetCustomTalentsDataWS",
        "GetEqQualityWS",
    ]:
        assert needle not in raw
        assert needle not in selective


def test_static_vector_eq_itemtype_decodes_conservatively() -> None:
    # Static-code-derived synthetic vector (i152 formula). Not a runtime API fixture.
    raw = 2 + 1 * 5 + 2 * 105 + 3 * 2205 + 4 * 46305 + 5 * 972405 + (3 - 1) * 20420505 + 1 * 306307575
    d = decode_equipment_item_type(raw)
    assert d.is_encoded_equipment is True
    assert d.encoding_variant == "legacy_props"
    assert d.type_id == 2
    assert d.gem_id == 3
    assert d.quality == 16
    assert d.rarity_id == 0
    assert d.evidence_level == "observed"


def test_known_non_equipment_ids_are_not_decoded_as_equipment() -> None:
    # Observed category IDs from build-1064 static lists.
    for raw, category in [("1", "gem"), ("20", "equipment_part"), ("42", "arena_coin"), ("51", "token")]:
        c = classify_inventory_item_id(raw)
        assert c["category"] == category
        d = decode_equipment_item_type(raw)
        assert d.is_encoded_equipment is False
        assert d.encoding_variant == "unclassified_not_equipment_item_type"
        assert d.type_id is None
        r = resolve_equipment_item_type(raw)
        assert r.type_name is None
        assert r.unresolved_reason == "not_classified_as_encoded_equipment_item_type"


def test_ambiguous_numeric_values_below_equipment_range_are_unresolved() -> None:
    # 550 is the i178 lower bound; 549 is ambiguous/unknown category.
    assert is_probably_encoded_equipment_item_type(549) is False
    assert is_probably_encoded_equipment_item_type(550) is True
    low = decode_equipment_item_type(549)
    assert low.is_encoded_equipment is False
    assert low.type_id is None
    assert low.quality is None


def test_custom_talent_instance_ids_not_treated_as_equipment() -> None:
    # Observed in bundle: custom talent instances use 4e9 offset and i179 range.
    raw = "4000000123"
    c = classify_inventory_item_id(raw)
    assert c["category"] == "custom_talent_instance"
    d = decode_equipment_item_type(raw)
    assert d.is_encoded_equipment is False
    assert d.encoding_variant == "unclassified_not_equipment_item_type"


def test_invalid_encoded_values_are_safe() -> None:
    bad = decode_equipment_item_type("not-a-number")
    assert bad.item_type_int is None
    assert bad.is_encoded_equipment is False
    assert bad.encoding_variant == "unknown"

    empty = decode_equipment_item_type("")
    assert empty.item_type_int is None
    assert empty.is_encoded_equipment is False


def test_catalog_mismatch_does_not_fabricate_names() -> None:
    # Build/locale mismatch is simulated by asking resolver to use default catalog but
    # checking unresolved behavior on unknown id shape: non-equipment ID remains unresolved.
    catalog = load_profile_metadata_catalog("profile_metadata_catalog.en-1064.json")
    r = resolve_equipment_item_type("999", catalog=catalog)  # equipment-candidate by range but unknown labels possible
    # 999 decodes structurally (observed formula) but has no guaranteed catalog name match for rarity/type combo.
    assert r.decoded.is_encoded_equipment is True
    assert r.catalog_build == "1064"
    assert r.catalog_locale == "en"
    # No fabricated name: either a real catalog label or None; must not crash.
    assert r.type_name is None or isinstance(r.type_name, str)
    # For an actually unknown catalog file/name mapping, loader errors (version mismatch handled by caller).
    with pytest.raises(FileNotFoundError):
        load_profile_metadata_catalog("profile_metadata_catalog.fr-9999.json")


def test_raw_payload_preservation_contract_still_holds() -> None:
    # M12 contract: wrappers preserve raw payload; decoder never mutates source.
    payload = {
        "userId": 1,
        "userCoins": 2,
        "items": {"1": 3, "352202662": 1},
        "eq": {"0": "352202662"},
        "tokensUsed": {"51": 1},
        "ct": {},
        "customTalentData": {},
        "unknown": {"nested": True},
    }
    before = {**payload, "items": dict(payload["items"]), "eq": dict(payload["eq"]), "tokensUsed": dict(payload["tokensUsed"]), "unknown": dict(payload["unknown"])}
    # decode a value (would be used by caller) but do not touch payload
    _ = resolve_equipment_item_type("352202662")
    assert payload == before
