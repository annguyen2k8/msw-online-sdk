"""M14 inventory/equipment schema discovery tests.

Provenance:
- Decoder vectors derived from local static bundle `assets/index-1064.js` (build 1064),
  functions i152/g286/P20/G23/P23/A29/T28 and callsite usage in GetEquipmentDataWS/GetUserItemsWS.
- No live network/login/RPC. No runtime API fixtures for these endpoints exist in repo evidence.
- Assertions labeled by evidence source; unknown IDs must remain unresolved.
"""

import pytest

from minesweeper_sdk import (
    classify_inventory_item_id,
    decode_equipment_item_type,
    is_probably_encoded_equipment_item_type,
    load_profile_metadata_catalog,
    resolve_equipment_item_type,
)


def test_decode_legacy_equipment_item_type_observed_vector() -> None:
    # Static-code-derived vector from i152:
    # type=2, props=[1,2,3,4,5], gem=3 (1-based), upgrade=1 => quality 16, rarity 0.
    raw = 2 + 1 * 5 + 2 * 105 + 3 * 2205 + 4 * 46305 + 5 * 972405 + (3 - 1) * 20420505 + 1 * 306307575
    d = decode_equipment_item_type(raw)
    assert d.raw_item_type == str(raw)
    assert d.item_type_int == raw
    assert d.is_encoded_equipment is True
    assert d.encoding_variant == "legacy_props"
    assert d.type_id == 2
    assert d.gem_id == 3
    assert d.upgrade == 1
    assert d.quality == 16
    assert d.rarity_id == 0
    assert d.perfect_level == 0
    assert d.props == {0: 1, 1: 2, 2: 3, 3: 4, 4: 5}
    assert d.gems == ()
    assert d.evidence_level == "observed"


def test_decode_custom_perfect_item_type_observed_vector() -> None:
    # P20 base + type=4 + gem-bitmask bits 0 and 14 set.
    p20 = 2205 * 21 * 21 * 21 * 15 * 11
    raw = p20 + 4 + ((1 << 0) | (1 << 14)) * 5
    d = decode_equipment_item_type(raw)
    assert d.is_encoded_equipment is True
    assert d.encoding_variant == "custom_perfect"
    assert d.type_id == 4
    assert d.gem_id is None
    assert d.quality == 120
    assert d.rarity_id == 5
    assert d.perfect_level == 4
    assert d.gems == (1, 15)
    assert d.props == {0: 20, 1: 20, 2: 20, 3: 20, 4: 20}


def test_resolve_uses_m13_catalog_without_fabrication() -> None:
    catalog = load_profile_metadata_catalog()  # en-1064
    # Synthetic but formula-valid legacy equipment itemType (>=550 => unambiguous by i178 range):
    # type=0 (Engine), props all 1, gem=1 (Topaz), upgrade=0
    raw = 0 + 1*5 + 1*105 + 1*2205 + 1*46305 + 1*972405 + (1-1)*20420505 + 0
    d = decode_equipment_item_type(raw)
    r = resolve_equipment_item_type(raw, catalog=catalog)
    assert raw == 1021025
    assert d.type_id == 0
    assert d.is_encoded_equipment is True
    assert r.type_name == "Engine"
    assert r.rarity_name == "Common"  # quality 5 => rarity 0
    assert r.gem_name == "Topaz"
    assert r.rarity_type_name == "Common Engine"
    assert r.catalog_build == "1064"
    assert r.catalog_locale == "en"
    assert r.unresolved_reason is None

    # unknown/unmapped synthetic: type id outside catalog range after decode? force rarity outside.
    # Use a value that decodes to type 0 but rarity 6 is "Ascended" (present) so pick impossible by crafting.
    # Instead verify unknown gem/name path via direct resolver behavior: gem None means no gem_name required.
    p20 = 2205 * 21 * 21 * 21 * 15 * 11
    raw = p20 + 0  # custom base, no gems, quality 100, rarity 4 by formula => Perfect Engine exists
    r2 = resolve_equipment_item_type(raw, catalog=catalog)
    assert r2.decoded.gem_id is None
    assert r2.gem_name is None
    assert r2.type_name == "Engine"
    assert r2.rarity_type_name == "Perfect Engine"


def test_unknown_or_non_equipment_ids_are_not_fabricated() -> None:
    catalog = load_profile_metadata_catalog()
    # gem/part ids must not be decoded as equipment names.
    assert is_probably_encoded_equipment_item_type("1") is False
    assert is_probably_encoded_equipment_item_type("20") is False
    assert is_probably_encoded_equipment_item_type("52") is False

    res = resolve_equipment_item_type("1", catalog=catalog)
    assert res.decoded.is_encoded_equipment is False
    assert res.type_name is None
    assert res.rarity_type_name is None
    assert res.unresolved_reason == "not_classified_as_encoded_equipment_item_type"

    bad = decode_equipment_item_type("not-a-number")
    assert bad.item_type_int is None
    assert bad.is_encoded_equipment is False
    assert bad.encoding_variant == "unknown"


def test_classify_inventory_item_id_observed_categories() -> None:
    assert classify_inventory_item_id("3")["category"] == "gem"
    assert classify_inventory_item_id("20")["category"] == "equipment_part"
    assert classify_inventory_item_id("42")["category"] == "arena_coin"
    assert classify_inventory_item_id("51")["category"] == "token"
    assert classify_inventory_item_id("4000000123")["category"] == "custom_talent_instance"
    assert classify_inventory_item_id("352202662")["category"] == "encoded_equipment_item_type_candidate"
    assert classify_inventory_item_id("abc")["category"] == "unknown"


def test_decoder_preserves_raw_value_and_has_provenance() -> None:
    d = decode_equipment_item_type("00123")
    assert d.raw_item_type == "00123"
    assert d.item_type_int == 123
    payload = d.to_dict()
    assert payload["evidence_source"].startswith("assets/index-1064.js")
    assert payload["evidence_level"] == "observed"
