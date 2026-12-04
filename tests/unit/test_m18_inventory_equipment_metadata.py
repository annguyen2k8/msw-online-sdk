"""M18 inventory/equipment metadata resolution tests.

Evidence/provenance notes:
- Catalog records come from local bundled assets (en-1064.js/index-1064.js), build 1064.
- Equipment decode vectors are static-code-observed (index-1064.js i152/g286/P20), not runtime-verified.
- No network/login/RPC/session access. No synthetic mappings are claimed as runtime evidence.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from minesweeper_sdk import (
    InventoryMetadataResolution,
    MetadataCatalog,
    MetadataRecord,
    MetadataResolutionStatus,
    classify_inventory_item_category,
    decode_equipment_item_type,
    load_profile_metadata_catalog,
    resolve_decoded_equipment_metadata,
    resolve_equipment_item_type,
    resolve_inventory_metadata,
    resolve_inventory_metadata_many,
)


def test_catalog_has_observed_numeric_resource_and_token_records() -> None:
    catalog = load_profile_metadata_catalog()
    token = catalog.lookup("token", "51")
    assert token is not None
    assert token.display_name == "Minetoken"
    assert token.evidence_level == "observed"
    assert token.source["build"] == "1064"

    essence = catalog.lookup("essence", "300")
    assert essence is not None
    assert essence.display_name == "Green essence"
    assert essence.localization_key == "essence_300"

    activity = catalog.lookup("resource", "15")
    assert activity is not None
    assert activity.display_name == "Activity"


def test_resolve_known_ids_with_provenance() -> None:
    catalog = load_profile_metadata_catalog()
    r = resolve_inventory_metadata("1", category="gem", catalog=catalog)
    assert isinstance(r, InventoryMetadataResolution)
    assert r.resolution_status == MetadataResolutionStatus.RESOLVED
    assert r.display_name == "Topaz"
    assert r.build == "1064"
    assert r.locale == "en"
    assert r.category == "gem"
    assert r.evidence_level == "observed"
    assert r.source["catalog_build"] == "1064"
    assert r.source["localization_key"] == "gem_1"
    assert r.record is not None

    token = resolve_inventory_metadata("51", catalog=catalog)
    assert token.resolution_status == MetadataResolutionStatus.RESOLVED
    assert token.category == "token"
    assert token.display_name == "Minetoken"


def test_resolve_unknown_id_and_unknown_category() -> None:
    catalog = load_profile_metadata_catalog()
    unknown_id = resolve_inventory_metadata("999999", category="gem", catalog=catalog)
    assert unknown_id.display_name is None
    # 999999 falls in heuristic encoded-equipment range; cannot safely resolve as gem.
    assert unknown_id.resolution_status == MetadataResolutionStatus.AMBIGUOUS_MAPPING
    assert unknown_id.record is None

    plain_unknown = resolve_inventory_metadata("100", category="gem", catalog=catalog)
    assert plain_unknown.display_name is None
    assert plain_unknown.resolution_status == MetadataResolutionStatus.UNRESOLVED

    unknown_cat = resolve_inventory_metadata("1", category="not_a_real_category", catalog=catalog)
    assert unknown_cat.display_name is None
    assert unknown_cat.resolution_status == MetadataResolutionStatus.UNKNOWN_CATEGORY


def test_unsupported_build_and_missing_locale() -> None:
    catalog = load_profile_metadata_catalog()
    bad_build = resolve_inventory_metadata("1", category="gem", catalog=catalog, build="9999")
    assert bad_build.resolution_status == MetadataResolutionStatus.UNSUPPORTED_BUILD
    assert bad_build.display_name is None
    assert "9999" in bad_build.notes

    bad_locale = resolve_inventory_metadata("1", category="gem", catalog=catalog, locale="fr")
    assert bad_locale.resolution_status == MetadataResolutionStatus.LOCALE_UNAVAILABLE
    assert bad_locale.display_name is None
    assert "fr" in bad_locale.notes


def test_conflicting_mappings_are_not_silently_resolved() -> None:
    catalog = load_profile_metadata_catalog()
    gem = catalog.lookup_gem("1")
    assert gem is not None
    conflict = replace(gem, display_name="Conflicting Topaz", localization_key="gem_1_conflict")
    bad_catalog = MetadataCatalog.from_dict({
        **catalog.to_dict(),
        "records": [*(catalog.to_dict()["records"]), conflict.to_dict()],
    })
    # direct catalog lookup returns first record but resolve_id must flag ambiguity
    res = bad_catalog.resolve_id("gem", "1")
    assert res.resolution_status == MetadataResolutionStatus.AMBIGUOUS_MAPPING
    assert res.display_name is None
    assert len(res.candidates) >= 2

    wrapped = resolve_inventory_metadata("1", category="gem", catalog=bad_catalog)
    assert wrapped.resolution_status == MetadataResolutionStatus.AMBIGUOUS_MAPPING
    assert wrapped.display_name is None


def test_duplicate_identical_records_are_stable() -> None:
    catalog = load_profile_metadata_catalog()
    gem = catalog.lookup_gem("1")
    assert gem is not None
    dup_catalog = MetadataCatalog.from_dict({
        **catalog.to_dict(),
        "records": [*(catalog.to_dict()["records"]), gem.to_dict()],
    })
    res = dup_catalog.resolve_id("gem", "1")
    assert res.resolution_status == MetadataResolutionStatus.RESOLVED
    assert res.display_name == "Topaz"


def test_ambiguous_numeric_id_category_conflict() -> None:
    # "1" is an observed gem ID. Requesting equipment_part is a category conflict.
    r = resolve_inventory_metadata("1", category="equipment_part")
    assert r.resolution_status == MetadataResolutionStatus.AMBIGUOUS_MAPPING
    assert r.display_name is None
    assert "conflicts" in r.notes.lower()


def test_non_equipment_inventory_ids_resolve_without_equipment_decode() -> None:
    r = resolve_inventory_metadata("17")
    assert r.category == "equipment_part"
    assert r.resolution_status == MetadataResolutionStatus.RESOLVED
    assert r.display_name == "Rare parts"

    coin = resolve_inventory_metadata("42")
    assert coin.category == "arena_coin"
    assert coin.display_name == "Copper arena coins"

    custom = resolve_inventory_metadata("4000000123")
    assert custom.category == "custom_talent_instance"
    assert custom.resolution_status == MetadataResolutionStatus.UNRESOLVED
    assert custom.display_name is None


def test_equipment_resolution_integration_legacy_custom_perfect() -> None:
    # legacy synthetic but formula-valid vector (build-1064 static formula)
    raw_legacy = 0 + 1*5 + 1*105 + 1*2205 + 1*46305 + 1*972405 + (1-1)*20420505 + 0
    d = decode_equipment_item_type(raw_legacy)
    assert d.encoding_variant == "legacy_props"
    r = resolve_inventory_metadata(raw_legacy)
    assert r.category == "equipment_item_type"
    assert r.resolution_status == MetadataResolutionStatus.RESOLVED
    assert r.display_name == "Common Engine"
    assert r.source["decoder"] == "equipment_codec.resolve_equipment_item_type"
    assert r.evidence_level == "observed"

    # custom/perfect vector (P20 base)
    p20 = 2205 * 21 * 21 * 21 * 15 * 11
    raw_custom = p20 + 0  # no gem bits => perfect base custom vector
    r2 = resolve_decoded_equipment_metadata(raw_custom)
    assert r2.resolution_status == MetadataResolutionStatus.RESOLVED
    assert r2.display_name == "Perfect Engine"
    assert "custom" in str(r2.source["decoded"]["encoding_variant"])

    # raw unresolved equipment-like value: cannot be named when not classifiable? use unknown small number
    bad = resolve_inventory_metadata("not-a-number", category="equipment_item_type")
    assert bad.resolution_status == MetadataResolutionStatus.UNRESOLVED
    assert bad.display_name is None


def test_resolve_decoded_equipment_metadata_accepts_decoded_object() -> None:
    raw_legacy = 0 + 1*5 + 1*105 + 1*2205 + 1*46305 + 1*972405
    decoded = decode_equipment_item_type(raw_legacy)
    r = resolve_decoded_equipment_metadata(decoded)
    assert r.resolution_status == MetadataResolutionStatus.RESOLVED
    assert r.display_name == "Common Engine"
    assert r.input_id == decoded.raw_item_type


def test_batch_resolution_preserves_order_and_status() -> None:
    ids = ["1", "100", "42", "not-a-number"]
    results = resolve_inventory_metadata_many(ids, category="gem")
    assert [r.input_id for r in results] == ids
    assert results[0].resolution_status == MetadataResolutionStatus.RESOLVED
    assert results[1].resolution_status == MetadataResolutionStatus.UNRESOLVED
    # 42 is an arena coin id; requested gem category conflicts
    assert results[2].resolution_status == MetadataResolutionStatus.AMBIGUOUS_MAPPING
    assert results[3].resolution_status == MetadataResolutionStatus.UNRESOLVED
    assert all(r.category == "gem" for r in results)


def test_build_locale_isolation() -> None:
    catalog = load_profile_metadata_catalog()
    assert catalog.query(entity_type="gem", build="1064", locale="en")
    assert catalog.query(entity_type="gem", build="9999", locale="en") == []
    assert catalog.query(entity_type="gem", build="1064", locale="fr") == []

    res = catalog.resolve_many("gem", ["1", "2"], build="1064", locale="en")
    assert [r.resolution_status for r in res] == [MetadataResolutionStatus.RESOLVED, MetadataResolutionStatus.RESOLVED]


def test_classifier_compat_and_extended_categories() -> None:
    cls = classify_inventory_item_category("51")
    assert cls["category"] == "token"
    assert cls["build"] == "1064"

    assert classify_inventory_item_category("300")["category"] == "essence"
    assert classify_inventory_item_category("15")["category"] == "resource"


def test_static_label_not_promoted_to_runtime_name() -> None:
    r = resolve_inventory_metadata("15")
    assert r.resolution_status == MetadataResolutionStatus.RESOLVED
    assert r.display_name == "Activity"
    # evidence is static-observed, not runtime-verified
    assert r.evidence_level == "observed"
    assert "not runtime-verified" in (r.record.notes.lower() if r.record else "")
    assert r.source["catalog_method"]
