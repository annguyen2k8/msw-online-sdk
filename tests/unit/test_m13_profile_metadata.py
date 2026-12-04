"""M13 profile metadata catalog tests.

Provenance: records are extracted from local bundled assets in this repository:
- assets/en-1064.js (window.messages, locale en, build 1064)
- assets/index-1064.js (key usage cross-reference, build 1064)
The catalog file is src/minesweeper_sdk/data/profile_metadata_catalog.en-1064.json.
No live network/login/RPC was used.
"""

from minesweeper_sdk import (
    MetadataCatalog,
    MetadataRecord,
    load_profile_metadata_catalog,
)
from minesweeper_sdk.profile_metadata import MetadataProvenance


def test_load_default_catalog_has_provenance() -> None:
    catalog = load_profile_metadata_catalog()
    assert isinstance(catalog, MetadataCatalog)
    assert catalog.schema_version == 1
    assert catalog.catalog_kind == "msw-profile-metadata"
    assert catalog.provenance.build == "1064"
    assert catalog.provenance.locale == "en"
    assert catalog.provenance.source_assets
    assert catalog.provenance.source_assets[0]["path"].startswith("assets/")
    assert "no live" in catalog.provenance.constraints.lower()
    assert catalog.stats["total_records"] == len(catalog.records)


def test_catalog_lookup_known_gem_and_part() -> None:
    catalog = load_profile_metadata_catalog()
    gem = catalog.lookup_gem(1)
    assert isinstance(gem, MetadataRecord)
    assert gem.entity_type == "gem"
    assert gem.entity_id == "1"
    assert gem.display_name == "Topaz"
    assert gem.localization_key == "gem_1"
    assert gem.evidence_level == "observed"
    assert gem.locale == "en"
    assert gem.source["build"] == "1064"

    part = catalog.lookup_equipment_part(20)
    assert part is not None
    assert part.display_name == "Perfect topaz parts"
    assert part.localization_key == "equipment_parts_20"


def test_catalog_lookup_unknown_id_returns_none() -> None:
    catalog = load_profile_metadata_catalog()
    assert catalog.lookup_gem(999999) is None
    assert catalog.lookup_equipment_part("not-a-real-id") is None
    assert catalog.lookup("unknown_type", "1") is None
    assert catalog.lookup_gem(None) is None
    # no fabricated name
    assert catalog.resolve_gem_name(999999) is None


def test_equipment_type_rarity_and_label_lookup() -> None:
    catalog = load_profile_metadata_catalog()
    assert catalog.resolve_equipment_type_name(0) == "Engine"
    assert catalog.resolve_equipment_rarity_name(0) == "Common"
    rec = catalog.lookup_equipment_item_name(0, 0)
    assert rec is not None
    assert rec.display_name == "Common Engine"
    assert rec.localization_key == "equipment_item_0_0"
    # unresolved combo
    assert catalog.lookup_equipment_item_name(99, 0) is None


def test_catalog_does_not_claim_inventory_itemtype_mapping() -> None:
    """Inventory itemType IDs are encoded values; catalog must not fake them."""
    catalog = load_profile_metadata_catalog()
    # sample encoded-like itemType values should not resolve as equipment types/parts
    assert catalog.lookup_equipment_type(2205000) is None
    assert catalog.lookup_equipment_part(2205000) is None
    assert catalog.lookup_gem(2205000) is None


def test_catalog_cache_returns_same_object_for_same_name() -> None:
    a = load_profile_metadata_catalog()
    b = load_profile_metadata_catalog("profile_metadata_catalog.en-1064.json")
    assert a is b


def test_catalog_to_dict_preserves_provenance() -> None:
    catalog = load_profile_metadata_catalog()
    data = catalog.to_dict()
    assert data["provenance"]["build"] == "1064"
    assert data["provenance"]["locale"] == "en"
    assert data["stats"]["by_entity_type"]["gem"] == 10
    assert any(r["localization_key"] == "gem_1" for r in data["records"])
    prov = MetadataProvenance.from_dict(data["provenance"])
    assert prov.build == "1064"


def test_unknown_catalog_file_raises() -> None:
    try:
        load_profile_metadata_catalog("missing.json")
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("expected FileNotFoundError")
